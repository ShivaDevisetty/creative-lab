import argparse
import json
import platform
import shutil
import subprocess
import studio  # noqa: F401  refreshes a stale Windows PATH
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENTRIES = json.loads((ROOT / "engines/registry.json").read_text(encoding="utf-8"))["entries"]
ROUTES = json.loads((ROOT / "engines/routes.json").read_text(encoding="utf-8"))

def select(category=None):
    return [e for e in ENTRIES if category is None or e["category"] == category]

def route(skill):
    return [e for e in ENTRIES if e["category"] in ROUTES[skill]]

def doctor():
    gpu = None
    if shutil.which("nvidia-smi"):
        try:
            gpu = subprocess.run(["nvidia-smi","--query-gpu=name,memory.total","--format=csv,noheader"],capture_output=True,text=True,timeout=10,check=True).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return {"platform":platform.platform(),"nvidia_gpu":gpu,"note":"Null GPU means probe unavailable, not necessarily no GPU.","executables":{x:shutil.which(x) for x in ("python","ffmpeg","ffprobe","node","blender","inkscape","magick","godot")},"catalog_status":"Candidates only; runtime and license unverified"}

def main():
    p=argparse.ArgumentParser(description="Creative Lab engine discovery")
    s=p.add_subparsers(dest="command",required=True)
    l=s.add_parser("list")
    l.add_argument("--category",choices=sorted({e["category"] for e in ENTRIES}))
    r=s.add_parser("route")
    r.add_argument("skill",choices=sorted(ROUTES))
    i=s.add_parser("info")
    i.add_argument("engine",choices=[e["id"] for e in ENTRIES])
    s.add_parser("doctor")
    a=p.parse_args()
    if a.command=="list": result=select(a.category)
    elif a.command=="route": result=route(a.skill)
    elif a.command=="info": result=next(e for e in ENTRIES if e["id"]==a.engine)
    else: result=doctor()
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    main()
