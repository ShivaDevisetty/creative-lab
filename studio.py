import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.parsers import expat
from xml.sax.saxutils import escape

def registry_paths():
    """Windows machine and user PATH values as currently saved, not as inherited."""
    if os.name != "nt":
        return []
    import winreg
    values = []
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(hive, key) as handle:
                values.append(winreg.QueryValueEx(handle, "Path")[0])
        except OSError:
            continue
    return values


def refresh_path():
    """Append saved PATH entries a stale process lacks, e.g. tools installed after the shell started."""
    current = [entry for entry in os.environ.get("PATH", "").split(os.pathsep) if entry]
    known = {os.path.normcase(entry.rstrip("\\/")) for entry in current}
    added = []
    for value in registry_paths():
        for entry in os.path.expandvars(value).split(os.pathsep):
            key = os.path.normcase(entry.rstrip("\\/"))
            if entry and key not in known and os.path.isdir(entry):
                known.add(key)
                added.append(entry)
    if added:
        os.environ["PATH"] = os.pathsep.join(current + added)
    return added


refresh_path()

ROOT = Path(__file__).resolve().parent
PRESETS =json.loads((ROOT / "presets/platforms.json").read_text())
SKILLS = json.loads((ROOT / "registry.json").read_text())["skills"]

def workspace(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
        raise ValueError("Use a lowercase project slug (letters, numbers, hyphens)")
    base = ROOT / "projects"
    path = base / name
    if base.is_symlink() or path.is_symlink():
        raise ValueError("Symlink workspaces are not supported")
    return path

def existing(name):
    path = workspace(name)
    if not path.is_dir():
        raise ValueError("Create the project first with new")
    return path

def write_new(path, content):
    with path.open("x", encoding="utf-8") as f:
        f.write(content)

def new(name):
    p = workspace(name)
    p.mkdir(parents=True, exist_ok=False)
    for folder in ("source", "exports"):
        (p / folder).mkdir()
    for filename in ("brief.md", "storyboard.md", "brand.json"):
        shutil.copyfile(ROOT / "templates" / filename, p / filename)
    return p

def directory(p, name):
    target = p / name
    if target.is_symlink() or not target.is_dir():
        raise ValueError("Invalid workspace directory: " + name)
    return target

def doctor():
    return {tool: shutil.which(tool) for tool in ("python", "ffmpeg", "ffprobe", "node", "blender", "inkscape")}

def run(args):
    if not shutil.which(args[0]):
        raise RuntimeError("Missing executable: " + args[0])
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=300).stdout

def plan(name, skill, preset):
    p = existing(name)
    entry = next(s for s in SKILLS if s["id"] == skill)
    data = {"skill": entry, "preset": PRESETS[preset], "platform": preset, "status": "planned", "review": "pending"}
    write_new(p / "plan.json", json.dumps(data, indent=2))
    return data

def logo(name, label, *, output_name="logo-starter.svg"):
    if not 1 <= len(label) <= 40 or any(ord(c) < 32 for c in label):
        raise ValueError("Logo label must have 1-40 printable characters")
    p = existing(name)
    label = escape(label)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024"><rect width="1024" height="1024" rx="180" fill="#14213D"/><path d="M512 190 760 600 512 520 264 600Z" fill="#FCA311"/><circle cx="512" cy="430" r="62" fill="#FFFFFF"/><text x="512" y="760" fill="#FFFFFF" font-family="sans-serif" font-size="48" text-anchor="middle">{label}</text></svg>'
    target = directory(p,"exports") / output_name
    write_new(target, svg)
    return target

def render(name, preset, seconds=3, fmt="mp4"):
    if not 1 <= seconds <= 60:
        raise ValueError("Duration must be between 1 and 60 seconds")
    p = existing(name)
    cfg = PRESETS[preset]
    w,h,fps = (cfg[k] for k in ("width","height","fps"))
    # Preserve exact still-image targets; H.264 yuv420p requires even dimensions.
    if fmt == "mp4" and (w%2 or h%2):
        raise ValueError("This still-image preset has odd dimensions; choose an even-sized video preset")
    target = directory(p,"exports") / ("motion-demo-" + preset + "." + fmt)
    # Synthetic motion graphics: testsrc2 is a deterministic moving geometric pattern.
    # This is a smoke-test renderer, not a generative video model.
    args = ["ffmpeg","-hide_banner","-loglevel","error","-n","-f","lavfi","-i",f"testsrc2=size={w}x{h}:rate={fps}","-t",str(seconds)]
    if fmt == "mp4":
        args += ["-c:v","libx264","-preset","fast","-pix_fmt","yuv420p","-movflags","+faststart"]
    else:
        args += ["-vf","fps=12,scale=480:-2"]
    if target.exists() or target.is_symlink():
        raise ValueError("Output already exists; use a new project/version")
    run(args+[str(target)])
    return target

def validate_svg(path):
    if path.stat().st_size > 32 * 1024**2:
        raise ValueError("SVG exceeds the validation size limit")
    parser = expat.ParserCreate(namespace_separator="}")
    root = None

    def start(tag, attributes):
        nonlocal root
        if root is None:
            root = tag

    def reject_doctype(*args):
        raise ValueError("SVG document types and entities are not allowed")

    parser.StartElementHandler = start
    parser.StartDoctypeDeclHandler = reject_doctype
    try:
        with path.open("rb") as stream:
            while block := stream.read(64 * 1024):
                parser.Parse(block, False)
            parser.Parse(b"", True)
    except expat.ExpatError as exc:
        raise ValueError("Invalid SVG XML: " + path.name) from exc
    if root != "http://www.w3.org/2000/svg}svg":
        raise ValueError("Not an SVG: " + path.name)


def validate(name, *, files=None):
    p=existing(name)
    result=[]
    for f in sorted(directory(p,"exports").iterdir() if files is None else files):
        if f.is_symlink() or not f.is_file():
            raise ValueError("Unexpected export entry")
        if f.suffix.lower() in (".mp4",".mov",".webm",".gif",".png",".jpg",".jpeg",".webp",".wav",".mp3"):
            raw=run(["ffprobe","-v","error","-show_streams","-show_format","-of","json","-protocol_whitelist","file,pipe",str(f)])
            meta=json.loads(raw)
            if not meta.get("streams") or f.stat().st_size == 0:
                raise ValueError("Invalid media: "+f.name)
            result.append({"file":f.name,"technical_status":"probed","metadata":meta})
        elif f.suffix == ".svg":
            validate_svg(f)
            result.append({"file":f.name,"technical_status":"xml parsed; visual review required"})
        elif f.suffix.lower() == ".json" and f.stat().st_size <= 2 * 1024**2:
            json.loads(f.read_text(encoding="utf-8"))
            result.append({"file": f.name, "technical_status": "JSON parsed"})
        elif f.suffix.lower() in {".srt", ".vtt"} and f.stat().st_size <= 1024**2:
            from v9_media import parse_captions
            cues = parse_captions(f.read_text(encoding="utf-8-sig"))
            result.append({"file": f.name, "technical_status": "Subtitle cues parsed", "cues": len(cues)})
        elif f.suffix.lower() == ".zip":
            with zipfile.ZipFile(f) as bundle:
                count = len(bundle.infolist())
            result.append({"file": f.name, "technical_status": "ZIP directory parsed", "members": count})
        else:
            result.append({"file":f.name,"technical_status":"unsupported; manual review required"})
    if not result:
        raise ValueError("No exports to validate")
    return {"files":result,"visual_review":"pending","license_review":"pending"}

def package(name):
    p=existing(name)
    report=validate(name)
    target=p/"delivery.zip"
    paths=[f for f in p.rglob("*") if f != target]
    if any(f.is_symlink() for f in paths):
        raise ValueError("Symlinks cannot be packaged")
    with zipfile.ZipFile(target,"x",zipfile.ZIP_DEFLATED) as z:
        for f in sorted(paths):
            if f.is_file():
                z.write(f,f.relative_to(p))
        z.writestr("technical-validation.json",json.dumps(report,indent=2))
    return target

def main():
    parser=argparse.ArgumentParser(description="Creative Lab local production CLI")
    sub=parser.add_subparsers(dest="cmd",required=True)
    for cmd in ("doctor","skills"):
        sub.add_parser(cmd)
    for cmd in ("new","validate","package","plan","logo","render"):
        s=sub.add_parser(cmd)
        s.add_argument("project")
        if cmd=="plan":
            s.add_argument("skill",choices=[x["id"] for x in SKILLS])
            s.add_argument("preset",choices=PRESETS)
        elif cmd=="logo":
            s.add_argument("label")
        elif cmd=="render":
            s.add_argument("preset",choices=PRESETS)
            s.add_argument("--seconds",type=int,default=3)
            s.add_argument("--format",choices=["mp4","gif"],default="mp4")
    a=parser.parse_args()
    try:
        if a.cmd=="doctor": result=doctor()
        elif a.cmd=="skills": result=SKILLS
        elif a.cmd=="new": result=new(a.project)
        elif a.cmd=="plan": result=plan(a.project,a.skill,a.preset)
        elif a.cmd=="logo": result=logo(a.project,a.label)
        elif a.cmd=="render": result=render(a.project,a.preset,a.seconds,a.format)
        elif a.cmd=="validate": result=validate(a.project)
        else: result=package(a.project)
        print(json.dumps(result,indent=2,default=str))
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print("ERROR:",e,file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
