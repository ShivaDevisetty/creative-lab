"""Explicit offline setup, model integrity and advisory GPU reservations."""
import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import venv
from pathlib import Path
import production
import execution
import studio
import engine_manager
import local_engines

ROOT=Path(__file__).resolve().parent
def verify(path,sha):
    if not re.fullmatch(r"[a-f0-9]{64}",sha) or production.digest(path)!=sha:raise ValueError("SHA256 mismatch")
def install_wheels(project,manifest):
    """Only reviewed local wheel files, exact hashes, no index/dependency downloads."""
    p=studio.existing(project)
    data=json.loads(Path(manifest).read_text(encoding="utf-8"))
    if data.get("approved") is not True or not data.get("reviewer"):raise ValueError("Approval required")
    wheels=[]
    for row in data["wheels"]:
        path=Path(row["path"]).resolve()
        if path.suffix!=".whl" or not row.get("license"):raise ValueError("Wheel and license required")
        verify(path,row["sha256"]);wheels.append(str(path))
    if not wheels:raise ValueError("No wheels")
    env=p/"local-env"
    if env.exists() or env.is_symlink():raise ValueError("Environment exists")
    venv.EnvBuilder(with_pip=True).create(env)
    python=env/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    execution.run([python,"-m","pip","--isolated","install","--no-index","--no-deps",*wheels],timeout=900)
    execution.run([python,"-m","pip","check"],timeout=60)
    return str(env)
def gpus():
    if not shutil.which("nvidia-smi"):return []
    raw=execution.run(["nvidia-smi","--query-gpu=index,uuid,memory.free,memory.total","--format=csv,noheader,nounits"],timeout=10).stdout
    result=[]
    for line in raw.splitlines():
        index,uuid,free,total=[x.strip() for x in line.split(",")]
        if re.fullmatch(r"GPU-[A-Za-z0-9-]+",uuid):result.append({"index":int(index),"uuid":uuid,"free_mb":int(free),"total_mb":int(total)})
    return result
@contextlib.contextmanager
def reserve(min_mb):
    """Cooperating local processes only; not a system-wide GPU scheduler."""
    if not isinstance(min_mb,int) or not 1<=min_mb<=1000000:raise ValueError("Invalid memory request")
    root=ROOT/".local-runtime"
    if root.is_symlink():raise ValueError("Symlink runtime rejected")
    root.mkdir(exist_ok=True)
    for gpu in sorted(gpus(),key=lambda g:g["free_mb"],reverse=True):
        if gpu["free_mb"]<min_mb:continue
        lock=root/(gpu["uuid"]+".lock")
        try:
            with lock.open("x") as f:f.write(str(os.getpid()))
        except FileExistsError:continue
        try:yield gpu
        finally:lock.unlink()
        return
    raise ValueError("No available cooperating NVIDIA GPU reservation")
def install_engine(name,cuda=False):
    """Explicit pinned install into .local-runtime/engines/<name>. Downloads only when run; wheels only, no build scripts."""
    target=local_engines.ENGINES/name
    if target.is_symlink():raise ValueError("Symlink engine folder rejected")
    if name in ("faster-whisper","yt-dlp"):
        env=target/"venv"
        if not env.exists():venv.EnvBuilder(with_pip=True).create(env)
        python=local_engines.venv_python(name)
        locks=[ROOT/"engines"/(name+"-requirements.txt")]+([ROOT/"engines"/"faster-whisper-cuda-requirements.txt"] if cuda else [])
        execution.run([python,"-m","pip","install","--disable-pip-version-check","--only-binary=:all:",*[x for lock in locks for x in ("-r",lock)]],timeout=3600)
        execution.run([python,"-m","pip","check"],timeout=120)
    elif name=="hyperframes":
        target.mkdir(parents=True,exist_ok=True)
        for file in ("package.json","package-lock.json"):shutil.copyfile(ROOT/"engines"/"hyperframes"/file,target/file)
        npm=shutil.which("npm")
        if not npm:raise ValueError("Install Node.js 22.19 or newer first")
        execution.run([npm,"ci","--ignore-scripts","--no-audit","--no-fund"],cwd=target,timeout=1800)
    elif name=="kokoro":
        env=target/"venv"
        if not env.exists():execution.run([kokoro_base_python(),"-m","venv",env],timeout=600)
        # --no-deps with a full hash-pinned lock keeps misaki's GPL [en] extras (phonemizer-fork, espeak-ng) out.
        execution.run([local_engines.venv_python(name),"-m","pip","install","--disable-pip-version-check","--only-binary=:all:","--no-deps",
                       "--require-hashes","--ignore-requires-python","-r",ROOT/"engines"/"kokoro-requirements.txt"],timeout=3600)
        execution.run([local_engines.venv_python(name),"-m","pip","check"],timeout=120)
    else:raise ValueError("Unknown engine")
    return local_engines.status()
def kokoro_base_python():
    """Kokoro and spaCy publish wheels for Python 3.10-3.13; Studio itself may run on a newer Python."""
    names=[os.getenv("STUDIO_KOKORO_BASE_PYTHON"),sys.executable,shutil.which("python3.13"),shutil.which("python3.12"),
           *(os.environ.get("SYSTEMDRIVE","C:")+f"\\Python3{v}\\python.exe" for v in (13,12,11,10))]
    for name in filter(None,names):
        try:version=execution.run([name,"-I","-c","import sys;print('%d.%d'%sys.version_info[:2])"],timeout=30).stdout.strip()
        except (OSError,subprocess.SubprocessError):continue
        if version in ("3.10","3.11","3.12","3.13"):return name
    raise ValueError("Install Python 3.10-3.13 or set STUDIO_KOKORO_BASE_PYTHON to one")
def whisper_model(reviewer=None):
    """Download the pinned Whisper small revision. The approval sidecar is written only for a named human reviewer."""
    model=local_engines.whisper_model();python=local_engines.whisper_python()
    if not python.is_file():raise ValueError("Run install-faster-whisper first")
    code="import sys;from huggingface_hub import snapshot_download;snapshot_download(sys.argv[1],revision=sys.argv[2],local_dir=sys.argv[3])"
    execution.run([python,"-I","-c",code,local_engines.PINS["whisper-model"],local_engines.PINS["whisper-revision"],model],timeout=3600)
    weights=model/"model.bin"
    record={"approved":bool(reviewer),"license":"MIT","version":local_engines.PINS["whisper-model"]+"@"+local_engines.PINS["whisper-revision"],
            "reviewer":reviewer or "","sha256":production.digest(weights),"source":"https://huggingface.co/"+local_engines.PINS["whisper-model"],"bytes":weights.stat().st_size}
    if reviewer:Path(str(weights)+".approval.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
    return record
def face_model(reviewer=None):
    """Download the pinned YuNet face detector (MIT, 232 KB) and verify its hash before keeping it.
    The approval sidecar is written only for a named human reviewer."""
    import urllib.request
    model=local_engines.face_model();model.parent.mkdir(parents=True,exist_ok=True)
    temp=model.with_suffix(".part")
    with urllib.request.urlopen(local_engines.PINS["face-model"],timeout=120) as response:temp.write_bytes(response.read(2_000_000))
    if production.digest(temp)!=local_engines.PINS["face-sha256"]:
        temp.unlink();raise ValueError("The downloaded face model does not match the pinned SHA-256")
    temp.replace(model)
    record={"approved":bool(reviewer),"license":"MIT","version":"YuNet 2023mar (opencv_zoo f12e127)","reviewer":reviewer or "",
            "sha256":local_engines.PINS["face-sha256"],"source":local_engines.PINS["face-model"],"bytes":model.stat().st_size}
    if reviewer:Path(str(model)+".approval.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
    return record
def segment_model(reviewer=None):
    """Download the pinned PP-HumanSeg presenter segmentation model (Apache-2.0, 6.2 MB, OpenCV Zoo f12e127) and verify its
    hash before keeping it. The approval sidecar is written only for a named human reviewer."""
    import urllib.request
    import presenter
    model=presenter.model();model.parent.mkdir(parents=True,exist_ok=True)
    temp=model.with_suffix(".part")
    with urllib.request.urlopen(presenter.PIN["url"],timeout=120) as response:temp.write_bytes(response.read(presenter.PIN["bytes"]+1))
    if production.digest(temp)!=presenter.PIN["sha256"]:
        temp.unlink();raise ValueError("The downloaded segmentation model does not match the pinned SHA-256")
    temp.replace(model)
    record={"approved":bool(reviewer),"license":presenter.PIN["license"],"version":presenter.PIN["version"],"reviewer":reviewer or "",
            "sha256":presenter.PIN["sha256"],"source":presenter.PIN["url"],"bytes":model.stat().st_size,
            "scope":"Presenter segmentation for footage you have the rights to edit; no identity animation",
            "approved_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()) if reviewer else ""}
    if reviewer:Path(str(model)+".approval.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
    return record
def kokoro_model(reviewer=None):
    """Download the pinned Kokoro-82M revision (Apache-2.0, 327 MB weights plus English voices, about 340 MB) through the
    Kokoro environment, verify the weights' SHA-256 and record a named reviewer's approval."""
    import narration
    python=local_engines.venv_python("kokoro");model=narration.model_dir()
    if not python.is_file():raise ValueError("Run install-kokoro first")
    code=("import sys;from huggingface_hub import snapshot_download;snapshot_download(sys.argv[1],revision=sys.argv[2],local_dir=sys.argv[3],"
          "allow_patterns=['config.json','kokoro-v1_0.pth','README.md','VOICES.md','voices/af_*.pt','voices/am_*.pt','voices/bf_*.pt','voices/bm_*.pt'])")
    execution.run([python,"-I","-c",code,narration.PIN["repo"],narration.PIN["revision"],model],timeout=3600)
    weights=narration.weights()
    if production.digest(weights)!=narration.PIN["sha256"]:raise ValueError("The Kokoro weights do not match the pinned SHA-256")
    voices={p.name:production.digest(p) for p in sorted((model/"voices").glob("*.pt"))}
    record={"approved":bool(reviewer),"license":narration.PIN["license"],"version":narration.PIN["repo"]+"@"+narration.PIN["revision"],
            "reviewer":reviewer or "","sha256":narration.PIN["sha256"],"source":"https://huggingface.co/"+narration.PIN["repo"],
            "bytes":weights.stat().st_size,"voices":voices,"package":"kokoro "+narration.PIN["package"]+" (Apache-2.0), misaki 0.9.4 (Apache-2.0) without the GPL espeak extras",
            "scope":"Local narration with the bundled synthetic voices. No voice cloning.",
            "approved_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()) if reviewer else ""}
    if reviewer:Path(str(weights)+".approval.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
    return record
def embedding_model(reviewer=None):
    """Pull the reviewed nomic-embed-text v1.5 build through local Ollama, verify its digest and licence against the model
    registry, and record a named reviewer's approval. Apache-2.0, 137M parameters, 274 MB, about 0.6 GB of VRAM."""
    import local_providers,ollama_inference
    name=ollama_inference.DEFAULT_EMBEDDING;pin=ollama_inference.catalog()[name]
    installed=lambda:{m["name"]:m for m in local_providers.installed_models("ollama",local_providers.request("ollama","/api/tags"))}
    if name not in installed():local_providers.request("ollama","/api/pull",{"model":name,"stream":False},timeout=1800)
    row=installed().get(name)
    if not row or row.get("digest")!=pin["digest"]:raise ValueError("The installed model does not match the reviewed digest")
    details=local_providers.request("ollama","/api/show",{"model":name})
    if hashlib.sha256(str(details.get("license","")).encode("utf-8")).hexdigest()!=pin["license_sha256"]:raise ValueError("The model licence does not match the reviewed licence")
    if "embedding" not in details.get("capabilities",[]):raise ValueError("The model does not report embedding support")
    record={"approved":bool(reviewer),"model":name,"license":pin["license"],"license_url":pin["license_url"],"source":pin["source"],
            "digest":pin["digest"],"weights_sha256":pin["weights_sha256"],"license_sha256":pin["license_sha256"],"bytes":row.get("size") or row.get("bytes") or pin["bytes"],
            "reviewer":reviewer or "","approved_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()) if reviewer else ""}
    if reviewer:
        path=ollama_inference.approval_file(name);path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(record,indent=2),encoding="utf-8")
    return record
def comfyui():
    """ComfyUI v0.48.0 (GPL-3.0, a separate loopback process) at its pinned commit, in its own Python 3.10-3.13 venv with CUDA
    torch 2.11 and ComfyUI's requirements as binary wheels only (about 4 GB)."""
    import comfy
    return comfy.install(kokoro_base_python(),execution.run)
def comfy_models(pack,reviewer=None):
    """Download a pinned ComfyUI model pack (sdxl: 6.9 GB; wan-vace: 11.3 GB; esrgan: 67 MB), verify every file's SHA-256 and record a
    named reviewer's approval."""
    import comfy
    return comfy.download(pack,reviewer)
def siglip_model(reviewer=None):
    """Download the pinned SigLIP base revision (Apache-2.0, 0.8 GB) through the Kokoro environment, verify the weights'
    SHA-256 and record a named reviewer's approval."""
    import siglip
    execution.run([local_engines.venv_python("kokoro"),"-m","pip","install","--disable-pip-version-check","--only-binary=:all:","--no-deps",
                   "--require-hashes","-r",ROOT/"engines"/"siglip-requirements.txt"],timeout=1800)  # SentencePiece tokenizer
    return siglip.download(reviewer)
def install_vtracer():
    """VTracer (MIT OR Apache-2.0, about 1 MB, no dependencies) for logo vector export, hash-checked, into this environment."""
    execution.run([sys.executable,"-m","pip","install","--disable-pip-version-check","--only-binary=:all:","--no-deps",
                   "--require-hashes","-r",ROOT/"engines"/"vtracer-requirements.txt"],timeout=600)
    import importlib.metadata
    return {"vtracer":importlib.metadata.version("vtracer")}
def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest="cmd",required=True)
    s.add_parser("doctor");s.add_parser("gpus")
    a=s.add_parser("verify-model");a.add_argument("path")
    a=s.add_parser("install-wheels");a.add_argument("project");a.add_argument("manifest")
    a=s.add_parser("install-faster-whisper");a.add_argument("--cuda",action="store_true",help="Add pinned NVIDIA cuBLAS/cuDNN wheels (about 1 GB)")
    s.add_parser("install-yt-dlp");s.add_parser("install-vtracer");s.add_parser("install-hyperframes");s.add_parser("install-kokoro");s.add_parser("engines")
    a=s.add_parser("whisper-model");a.add_argument("--approve-as",metavar="REVIEWER",help="Record your approval of the MIT-licensed weights")
    a=s.add_parser("face-model");a.add_argument("--approve-as",metavar="REVIEWER",help="Record your approval of the MIT-licensed YuNet model")
    a=s.add_parser("segment-model");a.add_argument("--approve-as",metavar="REVIEWER",help="Record your approval of the Apache-2.0 PP-HumanSeg model")
    a=s.add_parser("kokoro-model");a.add_argument("--approve-as",metavar="REVIEWER",help="Record your approval of the Apache-2.0 Kokoro-82M weights")
    s.add_parser("install-comfyui")
    a=s.add_parser("comfy-models");a.add_argument("pack",choices=["sdxl","wan-vace","esrgan"]);a.add_argument("--approve-as",metavar="REVIEWER",help="Record your approval of the pack's licence and scope")
    a=s.add_parser("siglip-model");a.add_argument("--approve-as",metavar="REVIEWER",help="Record your approval of the Apache-2.0 SigLIP base weights")
    a=s.add_parser("embedding-model");a.add_argument("--approve-as",metavar="REVIEWER",help="Record your approval of the Apache-2.0 nomic-embed-text v1.5 model")
    a=p.parse_args()
    try:
        if a.cmd=="doctor":r=engine_manager.doctor()
        elif a.cmd=="gpus":r=gpus()
        elif a.cmd=="verify-model":r=execution.verify_model(Path(a.path).resolve())
        elif a.cmd=="install-faster-whisper":r=install_engine("faster-whisper",a.cuda)
        elif a.cmd=="install-vtracer":r=install_vtracer()
        elif a.cmd in ("install-yt-dlp","install-hyperframes","install-kokoro"):r=install_engine(a.cmd.removeprefix("install-"))
        elif a.cmd=="whisper-model":r=whisper_model(a.approve_as)
        elif a.cmd=="face-model":r=face_model(a.approve_as)
        elif a.cmd=="segment-model":r=segment_model(a.approve_as)
        elif a.cmd=="kokoro-model":r=kokoro_model(a.approve_as)
        elif a.cmd=="embedding-model":r=embedding_model(a.approve_as)
        elif a.cmd=="install-comfyui":r=comfyui()
        elif a.cmd=="comfy-models":r=comfy_models(a.pack,a.approve_as)
        elif a.cmd=="siglip-model":r=siglip_model(a.approve_as)
        elif a.cmd=="engines":r=local_engines.status()
        else:r=install_wheels(a.project,a.manifest)
        print(json.dumps(r,indent=2));return 0
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:
        print("ERROR:",e);return 1
if __name__=="__main__":raise SystemExit(main())
