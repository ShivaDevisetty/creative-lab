import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import studio
import engine_manager

ADAPTERS = {
    "image-resize": "ffmpeg", "video-convert": "ffmpeg",
    "video-trim": "ffmpeg", "gif": "ffmpeg",
    "audio-extract": "ffmpeg", "svg-raster": "inkscape"
}
EXT = {"image-resize":{".png",".jpg",".jpeg",".webp"}, "video-convert":{".mp4"},
       "video-trim":{".mp4"}, "gif":{".gif"}, "audio-extract":{".wav"}, "svg-raster":{".png"}}

def digest(path):
    with path.open("rb") as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
        return h.hexdigest()

def filename(name):
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", name) or ".." in name
            or name.endswith(".")
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", name.split(".")[0], re.IGNORECASE)):
        raise ValueError("Invalid filename")
    return name

def local_file(folder,name):
    p=folder/filename(name)
    if p.is_symlink():
        raise ValueError("Symlink rejected")
    return p

def state(project):
    p=studio.existing(project)/"production"
    if p.is_symlink():
        raise ValueError("Symlink state rejected")
    p.mkdir(exist_ok=True)
    return p

def save(path,data):
    if path.is_symlink():
        raise ValueError("Symlink state rejected")
    temp=path.with_name(path.name+"."+uuid.uuid4().hex+".tmp")
    try:
        with temp.open("x",encoding="utf-8") as f:
            json.dump(data,f,indent=2)
        for pause in (.02, .04, .08, .16, .32, None):
            try:
                os.replace(temp,path)
                break
            except PermissionError as error:
                if pause is None or getattr(error,"winerror",None) not in (5,32,33):
                    raise
                time.sleep(pause)
    finally:
        temp.unlink(missing_ok=True)

def read(path,default):
    if path.is_symlink():
        raise ValueError("Symlink state rejected")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

def jobs(project):
    return read(state(project)/"jobs.json",[])

def asset(project,source,name):
    src=Path(source)
    if not src.is_file():
        raise ValueError("Input asset missing")
    dest=local_file(studio.directory(studio.existing(project),"source"),name)
    with src.open("rb") as i,dest.open("xb") as o:
        shutil.copyfileobj(i,o)
    return {"file":name,"sha256":digest(dest),"bytes":dest.stat().st_size}

def build(operation,src,out,width,height,start,seconds):
    if operation not in ADAPTERS or out.suffix.lower() not in EXT[operation]:
        raise ValueError("Invalid operation or output extension")
    if not (2<=width<=4096 and 2<=height<=4096 and width%2==height%2==0):
        raise ValueError("Use even dimensions between 2 and 4096")
    if not (0<=start<=86400 and 0<seconds<=3600):
        raise ValueError("Invalid clip duration")
    if operation=="svg-raster":
        if src.suffix.lower()!=".svg":
            raise ValueError("SVG input required")
        return ["inkscape",str(src),"--export-type=png","--export-filename="+str(out),"--export-width="+str(width)]
    vf=f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    args=["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-n","-protocol_whitelist","file,pipe"]
    if operation=="video-trim": args+=["-ss",str(start)]
    args+=["-i",str(src)]
    if operation=="image-resize": args+=["-vf",vf,"-frames:v","1"]
    elif operation=="video-convert": args+=["-vf",vf,"-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"]
    elif operation=="video-trim": args+=["-t",str(seconds),"-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"]
    elif operation=="gif": args+=["-t",str(seconds),"-vf","fps=12,scale=480:-2","-an"]
    elif operation=="audio-extract": args+=["-vn","-c:a","pcm_s16le"]
    return args+[str(out)]

def submit(project,operation,source,output,width=1080,height=1920,start=0,seconds=10):
    p=studio.existing(project)
    src=local_file(studio.directory(p,"source"),source)
    out=local_file(studio.directory(p,"exports"),output)
    if not src.is_file() or out.exists(): raise ValueError("Missing input or existing output")
    build(operation,src,out,width,height,start,seconds)
    items=jobs(project)
    if any(j["output"]==output and j["status"] in ("pending","running","done") for j in items):
        raise ValueError("Output already reserved")
    item={"id":uuid.uuid4().hex,"operation":operation,"source":source,"output":output,
          "width":width,"height":height,"start":start,"seconds":seconds,"input_hash":digest(src),
          "status":"pending","created":time.time()}
    items.append(item);save(state(project)/"jobs.json",items)
    return item

def work(project):
    p=studio.existing(project); root=state(project); lock=root/"worker.lock"
    with lock.open("x") as f: f.write(str(os.getpid()))
    try:
        items=jobs(project)
        for j in items:
            if j["status"]!="pending": continue
            j["status"]="running";save(root/"jobs.json",items)
            tmp=None
            try:
                src=local_file(studio.directory(p,"source"),j["source"])
                out=local_file(studio.directory(p,"exports"),j["output"])
                if out.exists() or digest(src)!=j["input_hash"]: raise ValueError("Output exists or input changed")
                tmp=out.with_name("tmp-"+uuid.uuid4().hex+out.suffix)
                keys=("operation","input_hash","width","height","start","seconds")
                cached=next((a for a in items if a["status"]=="done" and all(a.get(k)==j.get(k) for k in keys) and Path(a["output"]).suffix==out.suffix),None)
                old=local_file(out.parent,cached["output"]) if cached else None
                if old and old.is_file() and digest(old)==cached.get("output_hash"):
                    shutil.copyfile(old,tmp)
                    j["cache_hit"]=True
                else:
                    cmd=build(j["operation"],src,tmp,j["width"],j["height"],j["start"],j["seconds"])
                    r=subprocess.run(cmd,capture_output=True,text=True,timeout=1800,check=True)
                    j["log"]=r.stderr[-4000:]
                if not tmp.is_file() or not tmp.stat().st_size: raise ValueError("Empty output")
                probe=subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(tmp)],capture_output=True,text=True,timeout=60,check=True)
                if not json.loads(probe.stdout).get("streams"): raise ValueError("No media streams")
                # Exclusive creation prevents overwriting existing exports.
                with tmp.open("rb") as i,out.open("xb") as o: shutil.copyfileobj(i,o)
                j["output_hash"]=digest(out);j["status"]="done";j["review"]="pending"
            except (OSError,ValueError,subprocess.SubprocessError) as e:
                j["status"]="failed";j["error"]=str(e)[-4000:]
            finally:
                if tmp and tmp.exists(): tmp.unlink()
                j["finished"]=time.time();save(root/"jobs.json",items)
        return items
    finally:
        lock.unlink()

def recover(project):
    root=state(project);items=jobs(project)
    for j in items:
        if j["status"]=="running": j["status"]="pending"
    save(root/"jobs.json",items)
    (root/"worker.lock").unlink(missing_ok=True)
    return items

def record(project,kind,path):
    data=json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data,dict) or not data.get("id"): raise ValueError("Record needs id")
    dest=state(project)/(kind+"-"+filename(data["id"])+".json")
    save(dest,data);return data

def preview():
    html=(studio.ROOT/"preview-studio/dashboard.html").read_bytes()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path=="/":
                body=html;typ="text/html; charset=utf-8"
            elif self.path=="/jobs":
                base=studio.ROOT/"projects"
                result={}
                for p in base.iterdir():
                    if p.is_dir() and not p.is_symlink():
                        try: result[p.name]=jobs(p.name)
                        except (ValueError,OSError): pass
                body=json.dumps(result).encode();typ="application/json"
            else:
                self.send_error(404);return
            self.send_response(200);self.send_header("Content-Type",typ)
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(body)
    print("Preview: http://127.0.0.1:8765",flush=True)
    ThreadingHTTPServer(("127.0.0.1",8765),Handler).serve_forever()

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest="cmd",required=True)
    for c in ("adapters","doctor"):s.add_parser(c)
    s.add_parser("preview").add_argument("--legacy",action="store_true",help="Use the V7 read-only dashboard")
    for c in ("jobs","work","recover","asset","submit","batch","model","approval"):
        a=s.add_parser(c);a.add_argument("project")
        if c=="recover":a.add_argument("--confirm-no-worker",required=True,choices=["yes"])
        if c=="asset":a.add_argument("source");a.add_argument("name")
        if c in ("batch","model","approval"):a.add_argument("manifest")
        if c=="submit":
            a.add_argument("operation",choices=ADAPTERS);a.add_argument("source");a.add_argument("output")
            for key,default in (("width",1080),("height",1920),("start",0),("seconds",10)):
                a.add_argument("--"+key,type=int,default=default)
    a=p.parse_args()
    try:
        if a.cmd=="adapters":r=ADAPTERS
        elif a.cmd=="doctor":r=engine_manager.doctor()
        elif a.cmd=="preview":
            if not a.legacy and (studio.ROOT/"studio-web/dist/index.html").is_file():
                from studio_api import serve
                return serve()
            return preview()
        elif a.cmd=="jobs":r=jobs(a.project)
        elif a.cmd=="work":r=work(a.project)
        elif a.cmd=="recover":r=recover(a.project)
        elif a.cmd=="asset":r=asset(a.project,a.source,a.name)
        elif a.cmd=="batch":r=[submit(a.project,**j) for j in json.loads(Path(a.manifest).read_text(encoding="utf-8"))]
        elif a.cmd in ("model","approval"):r=record(a.project,a.cmd,a.manifest)
        else:r=submit(a.project,a.operation,a.source,a.output,a.width,a.height,a.start,a.seconds)
        print(json.dumps(r,indent=2,default=str))
        return 0
    except (ValueError,OSError,ImportError,subprocess.SubprocessError) as e:
        print("ERROR:",e);return 1

if __name__=="__main__":
    raise SystemExit(main())
