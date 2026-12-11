"""Read-only Studio readiness and hardware inventory."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

import local_engines
import local_providers
import studio  # noqa: F401  refreshes a stale Windows PATH before tools are probed


def probe(command, *, timeout=4, lines=3):
    try:
        result = subprocess.run(command, timeout=timeout, capture_output=True, text=True, check=True)
        return "\n".join(result.stdout.splitlines()[:lines])
    except (OSError, subprocess.SubprocessError):
        return None


def browser():
    for name in ("chrome", "chromium", "msedge"):
        if shutil.which(name):
            return name
    for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(key)
        if base:
            for parts in (("Google", "Chrome", "Application", "chrome.exe"),
                          ("Microsoft", "Edge", "Application", "msedge.exe")):
                if Path(base).joinpath(*parts).is_file():
                    return parts[-1]
    return None


def doctor(*, providers=False):
    root = Path(__file__).resolve().parent
    paths = {name: shutil.which(name) for name in ("node", "ffmpeg", "ffprobe", "whisper-cli", "piper", "nvidia-smi", "blender")}
    versions = {name: probe([paths[name], flag], lines=1) if paths[name] else None
                for name, flag in (("node", "--version"), ("ffmpeg", "-version"), ("ffprobe", "-version"))}
    node_version = versions["node"]
    node_ok = False
    if node_version:
        try:
            node_ok = tuple(int(part) for part in node_version.removeprefix("v").split(".")[:2]) >= (22, 12)
        except ValueError:
            pass
    gpu = probe([paths["nvidia-smi"], "--query-gpu=name,memory.total,memory.free,driver_version",
                 "--format=csv,noheader,nounits"], lines=8) if paths["nvidia-smi"] else None
    memory = None
    if hasattr(os, "sysconf"):
        memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    elif os.name == "nt":
        value = probe(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                       "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"], timeout=8)
        memory = int(value) if value and value.isdecimal() else None
    assets = root / "studio-web" / "dist" / "index.html"
    required = {"python_3_11": sys.version_info >= (3, 11), "studio_build": assets.is_file(),
                "ffmpeg": bool(versions["ffmpeg"]), "ffprobe": bool(versions["ffprobe"])}
    if not required["studio_build"]:
        required["node_22_12_for_build"] = node_ok
    return {"platform": platform.platform(), "python": platform.python_version(), "cpu_threads": os.cpu_count(),
            "memory_bytes": memory, "disk_free_bytes": shutil.disk_usage(root).free,
            "required": required, "ready": all(required.values()), "tool_versions": versions,
            "acceleration": probe([paths["ffmpeg"], "-hide_banner", "-hwaccels"], lines=20) if paths["ffmpeg"] else None,
            "ffmpeg_license": probe([paths["ffmpeg"], "-L"], lines=28) if paths["ffmpeg"] else None,
            "h264_encoder": "libx264" in (probe([paths["ffmpeg"], "-hide_banner", "-encoders"], lines=500) or "") if paths["ffmpeg"] else False,
            "gpu": gpu, "browser": browser(),
            "optional": {"whisper_cpp": bool(paths["whisper-cli"]), "piper": bool(paths["piper"]),
                         "blender": bool(paths["blender"]), "node_build_ready": node_ok},
            "local_engines": local_engines.status(),
            "providers": [local_providers.status(name) for name in local_providers.PROVIDERS] if providers else [],
            "remediation": {"ffmpeg": "Install FFmpeg with ffprobe, H.264 and subtitles support and restart Studio.",
                            "studio_build": "Run npm ci --prefix studio-web and npm run build --prefix studio-web.",
                            "node_22_12_for_build": "Use Node.js 22.12 or newer to build the frontend."}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--providers", action="store_true", help="Check configured loopback endpoints")
    result = doctor(providers=parser.parse_args().providers)
    print(json.dumps(result, indent=2))
    return 0 if result["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
