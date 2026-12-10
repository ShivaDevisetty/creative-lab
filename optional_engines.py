"""Opt-in local renderer adapters and a loopback ComfyUI client."""
import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
import urllib.parse
from pathlib import Path
import tempfile
import execution
import production
import studio

ROOT=Path(__file__).resolve().parent
def approved(path,engine):
    p=Path(path).resolve()
    rec=json.loads(p.read_text(encoding="utf-8"))
    if rec.get("engine")!=engine or rec.get("approved") is not True or not rec.get("version") or not rec.get("reviewer") or not rec.get("license"):
        raise ValueError("Explicit version-specific local approval required")
    return rec
def node_render(project,engine,approval,output):
    """Run only a reviewed local installation with fixed CLI shapes.
    Review upstream CLI syntax for the pinned version before approving.
    """
    out=execution.dest(project,output)
    if out.suffix!=".mp4":raise ValueError("MP4 required")
    rec=approved(approval,engine)
    folder=Path(rec["project_dir"]).resolve()
    if not folder.is_dir():raise ValueError("Missing reviewed project directory")
    # Use local CLI executable or pinned JS entry point, never npx network installs.
    entry=Path(rec["cli_entry"]).resolve()
    if not entry.is_file() or entry.suffix not in (".js",".mjs",".cjs"):raise ValueError("Reviewed local JS entry required")
    if production.digest(entry)!=rec.get("cli_sha256"):raise ValueError("CLI hash mismatch")
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/"render.mp4"
        if engine=="hyperframes":
            args=["node",entry,"render","--output",tmp]
        elif engine=="remotion":
            source=production.filename(rec["source"])
            composition=production.filename(rec["composition"])
            args=["node",entry,"render",source,composition,tmp]
        else:raise ValueError("Unsupported node renderer")
        execution.run(args,cwd=folder,timeout=1800)
        info=execution.probe(tmp)
        if not any(s["codec_type"]=="video" for s in info["streams"]):raise ValueError("Video missing")
        execution.publish(tmp,out)
    return str(out)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("Redirect rejected")
def comfy_request(path,data=None):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    req=urllib.request.Request("http://127.0.0.1:8188"+path,data=json.dumps(data).encode() if data is not None else None,headers={"Content-Type":"application/json"})
    with opener.open(req,timeout=30) as r:
        content=r.read(128*1024*1024+1)
        if len(content)>128*1024*1024:raise ValueError("Response too large")
        return content
def comfy(project,workflow,approval,output):
    rec=approved(approval,"comfyui")
    path=Path(workflow).resolve()
    if production.digest(path)!=rec.get("workflow_sha256"):raise ValueError("Workflow hash mismatch")
    graph=json.loads(path.read_text(encoding="utf-8"))
    # Trusted local workflow only: custom nodes may execute arbitrary code.
    if not isinstance(graph,dict) or not graph:raise ValueError("API workflow object required")
    out=execution.dest(project,output)
    if out.suffix.lower() not in (".png",".jpg",".webp",".mp4",".webm"):raise ValueError("Unsupported output")
    job=json.loads(comfy_request("/prompt",{"prompt":graph}))["prompt_id"]
    if not re.fullmatch(r"[A-Za-z0-9-]{1,100}",job):raise ValueError("Invalid job ID")
    deadline=time.monotonic()+1800
    while time.monotonic()<deadline:
        history=json.loads(comfy_request("/history/"+job))
        if job in history:
            record=history[job]
            if record.get("status",{}).get("status_str")=="error":raise ValueError("ComfyUI job failed")
            candidates=[]
            for node in record.get("outputs",{}).values():
                for key in ("images","gifs","videos"):
                    candidates.extend(node.get(key,[]))
            for f in candidates:
                if f.get("type")!="output" or Path(f.get("filename","")).suffix.lower()!=out.suffix.lower():continue
                query=urllib.parse.urlencode({k:f.get(k,"") for k in ("filename","subfolder","type")})
                raw=comfy_request("/view?"+query)
                with tempfile.TemporaryDirectory() as td:
                    tmp=Path(td)/("output"+out.suffix);tmp.write_bytes(raw)
                    info=execution.probe(tmp)
                    if not any(s["codec_type"]=="video" for s in info["streams"]):raise ValueError("Media missing")
                    execution.publish(tmp,out)
                return {"job":job,"file":str(out),"review":"pending"}
            raise ValueError("No matching output in completed job")
        time.sleep(2)
    raise TimeoutError("ComfyUI job not completed; inspect local queue manually")

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest="engine",required=True)
    for name in ("hyperframes","remotion","comfyui"):
        a=s.add_parser(name);a.add_argument("project");a.add_argument("approval");a.add_argument("output")
        if name=="comfyui":a.add_argument("--workflow",required=True)
    a=p.parse_args()
    try:
        result=comfy(a.project,a.workflow,a.approval,a.output) if a.engine=="comfyui" else node_render(a.project,a.engine,a.approval,a.output)
        print(json.dumps(result,indent=2));return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
        print("ERROR:",e);return 1
if __name__=="__main__":raise SystemExit(main())
