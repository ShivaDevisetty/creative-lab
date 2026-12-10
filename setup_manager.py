"""Explicit offline setup, model integrity and advisory GPU reservations."""
import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import venv
from pathlib import Path
import production
import execution
import studio
import engine_manager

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
def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest="cmd",required=True)
    s.add_parser("doctor");s.add_parser("gpus")
    a=s.add_parser("verify-model");a.add_argument("path")
    a=s.add_parser("install-wheels");a.add_argument("project");a.add_argument("manifest")
    a=p.parse_args()
    try:
        if a.cmd=="doctor":r=engine_manager.doctor()
        elif a.cmd=="gpus":r=gpus()
        elif a.cmd=="verify-model":r=execution.verify_model(Path(a.path).resolve())
        else:r=install_wheels(a.project,a.manifest)
        print(json.dumps(r,indent=2));return 0
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:
        print("ERROR:",e);return 1
if __name__=="__main__":raise SystemExit(main())
