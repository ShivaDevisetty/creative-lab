"""Pinned local engines that run outside Studio's Python: Faster Whisper, yt-dlp and HyperFrames.

Each engine lives in its own ignored folder under .local-runtime/engines and is installed only by an
explicit setup_manager.py command. Nothing here downloads or installs anything by itself.
"""
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import execution
import production
import studio  # noqa: F401  refreshes a stale Windows PATH

ROOT = Path(__file__).resolve().parent
ENGINES = ROOT / ".local-runtime" / "engines"
PINS = {"faster-whisper": "1.2.1", "ctranslate2": "4.9.2", "yt-dlp": "2026.12.6", "hyperframes": "0.10.35",
        "whisper-model": "Systran/faster-whisper-small", "whisper-revision": "536b0662742c02347bc0e980a01041f333bce120",
        "face-model": "https://media.githubusercontent.com/media/opencv/opencv_zoo/f12e12798e8314f7c074a6656816c048dcc95b7a/"
                      "models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "face-sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"}
RIGHTS = {
    "own": "My own recording or upload",
    "licensed": "Licensed to me for this use",
    "creative-commons": "Creative Commons licence that permits this use",
    "public-domain": "Public domain",
    "permission": "Written permission from the rights holder",
}
SOCIAL = ("youtube.com", "youtu.be", "tiktok.com", "instagram.com", "facebook.com", "x.com", "twitter.com", "vimeo.com")


def venv_python(name):
    venv = ENGINES / name / "venv"
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def installed_version(name, package):
    """Read a pinned package version from its dist-info folder without starting Python."""
    site = venv_python(name).parent.parent / ("Lib/site-packages" if os.name == "nt" else "lib")
    pattern = re.compile(re.escape(package.replace("-", "_")) + r"-([^-]+)\.dist-info$", re.I)
    for folder in site.rglob("*.dist-info") if site.is_dir() else []:
        match = pattern.match(folder.name)
        if match:
            return match.group(1)
    return None


# ---------------------------------------------------------------- Faster Whisper

def whisper_python():
    configured = os.getenv("STUDIO_FASTER_WHISPER_PYTHON")
    return Path(configured) if configured else venv_python("faster-whisper")


def whisper_model():
    return Path(os.getenv("STUDIO_FASTER_WHISPER_MODEL") or ROOT / ".local-runtime" / "models" / "faster-whisper-small")


def whisper_status():
    """Cheap readiness check; the model hash is verified when a job runs."""
    python, model = whisper_python(), whisper_model()
    sidecar = model / "model.bin.approval.json"
    approval = production.read(sidecar, {}) if sidecar.is_file() else {}
    cuda = any((python.parent.parent / part / "nvidia" / "cudnn").is_dir() for part in ("Lib/site-packages", "lib/site-packages"))
    ready = python.is_file() and (model / "model.bin").is_file() and approval.get("approved") is True
    return {"id": "faster-whisper", "ready": ready, "python": python.is_file(), "model": model.name,
            "model_present": (model / "model.bin").is_file(), "approved": approval.get("approved") is True,
            "license": approval.get("license"), "version": approval.get("version"), "cuda_libraries": cuda,
            "package": installed_version("faster-whisper", "faster-whisper"),
            "remediation": None if ready else "Run python setup_manager.py install-faster-whisper, then approve the model (docs/auto-editor.md)."}


def face_model():
    return Path(os.getenv("STUDIO_FACE_MODEL") or ROOT / ".local-runtime" / "models" / "yunet" / "face_detection_yunet_2023mar.onnx")


def face_status():
    """YuNet face detection (MIT) runs with onnxruntime inside the Faster Whisper environment."""
    model = face_model()
    sidecar = Path(str(model) + ".approval.json")
    approval = production.read(sidecar, {}) if sidecar.is_file() else {}
    runtime = installed_version("faster-whisper", "onnxruntime")
    ready = bool(runtime) and model.is_file() and approval.get("approved") is True
    return {"id": "yunet", "ready": ready, "runtime": runtime, "model_present": model.is_file(),
            "approved": approval.get("approved") is True, "license": approval.get("license"), "version": approval.get("version"),
            "remediation": None if ready else "Run python setup_manager.py install-faster-whisper, then "
                                              "python setup_manager.py face-model --approve-as \"Your name\" (docs/auto-editor.md)."}


# ---------------------------------------------------------------- yt-dlp

def ytdlp_status():
    version = installed_version("yt-dlp", "yt-dlp")
    return {"id": "yt-dlp", "ready": bool(version) and venv_python("yt-dlp").is_file(), "version": version,
            "license": "Unlicense", "pinned": PINS["yt-dlp"],
            "remediation": None if version else "Run python setup_manager.py install-yt-dlp."}


def public_url(url):
    """HTTPS URL to a public host. Blocks loopback, private and link-local targets."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or len(url) > 2000:
        raise ValueError("Use a public https:// address without credentials")
    try:
        addresses = {row[4][0] for row in socket.getaddrinfo(parts.hostname, 443, proto=socket.IPPROTO_TCP)}
    except OSError as error:
        raise ValueError("The address could not be resolved") from error
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%")[0])
        if not ip.is_global:
            raise ValueError("Only public internet addresses can be fetched")
    return parts.hostname.lower()


def rights_check(url, rights, platform_terms):
    if rights not in RIGHTS:
        raise ValueError("Choose the basis on which you may use this video")
    if platform_terms is not True:
        raise ValueError("Confirm that the site's terms allow this download")
    host = public_url(url)
    return host, any(host == site or host.endswith("." + site) for site in SOCIAL)


def acquire(url, rights, note, out, *, record=None, progress=None):
    """Download one authorized reference with yt-dlp. No cookies, logins, playlists or bypass options."""
    status = ytdlp_status()
    if not status["ready"]:
        raise ValueError(status["remediation"])
    host, social = rights_check(url, rights, True)
    ffmpeg = shutil.which("ffmpeg")
    with tempfile.TemporaryDirectory() as folder:
        command = [venv_python("yt-dlp"), "-I", "-m", "yt_dlp", "--ignore-config", "--no-playlist", "--no-cookies",
                   "--no-mtime", "--no-write-comments", "--write-info-json", "--restrict-filenames",
                   "--max-filesize", "512M", "--match-filter", "duration <= 900", "--socket-timeout", "30",
                   "--retries", "3", "--format", "bv*[height<=1080]+ba/b[height<=1080]/b",
                   "--merge-output-format", "mp4", "--remux-video", "mp4", "-o", str(Path(folder) / "media.%(ext)s")]
        if ffmpeg:
            command += ["--ffmpeg-location", str(Path(ffmpeg).parent)]
        if progress:
            progress(None, None, "Downloading the authorized reference")
        execution.run(command + ["--", url], timeout=1800)
        media = next((p for p in Path(folder).iterdir() if p.suffix.lower() == ".mp4"), None)
        info = json.loads((Path(folder) / "media.info.json").read_text(encoding="utf-8"))
        if not media:
            raise ValueError("The download did not produce an MP4 video")
        probe = execution.probe(media)
        if not any(row.get("codec_type") == "video" for row in probe["streams"]):
            raise ValueError("The download has no video stream")
        execution.publish(media, out)
    data = {"url": url, "host": host, "webpage_url": info.get("webpage_url"), "extractor": info.get("extractor"),
              "title": info.get("title"), "uploader": info.get("uploader"), "reported_license": info.get("license"),
              "duration": info.get("duration"), "rights_basis": rights, "rights_label": RIGHTS[rights],
              "platform_terms_confirmed": True, "note": note, "social_platform": social,
              "sha256": production.digest(out), "tool": {"name": "yt-dlp", "version": status["version"]},
              "acquired": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    provenance = Path(record) if record else out.with_name(out.name + ".provenance.json")
    with provenance.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    return data


# ---------------------------------------------------------------- HyperFrames

def chrome():
    for name in ("chrome", "google-chrome", "chromium", "msedge"):
        if shutil.which(name):
            return shutil.which(name)
    for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        for parts in (("Google", "Chrome", "Application", "chrome.exe"), ("Microsoft", "Edge", "Application", "msedge.exe")):
            base = os.environ.get(key)
            if base and Path(base, *parts).is_file():
                return str(Path(base, *parts))
    return None


def hyperframes_cli():
    return ENGINES / "hyperframes" / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"


def hyperframes_status():
    package = ENGINES / "hyperframes" / "node_modules" / "hyperframes" / "package.json"
    version = production.read(package, {}).get("version") if package.is_file() else None
    node = shutil.which("node")
    node_version = None
    if node:
        try:
            node_version = execution.run([node, "--version"], timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    node_ok = bool(node_version) and tuple(int(x) for x in node_version.lstrip("v").split(".")[:2]) >= (22, 19)
    browser = chrome()
    ready = version == PINS["hyperframes"] and node_ok and bool(browser) and bool(shutil.which("ffmpeg"))
    return {"id": "hyperframes", "ready": ready, "version": version, "pinned": PINS["hyperframes"], "license": "Apache-2.0",
            "node": node_version, "browser": browser, "telemetry": "disabled by HYPERFRAMES_NO_TELEMETRY and DO_NOT_TRACK",
            "remediation": None if ready else "Run python setup_manager.py install-hyperframes; needs Node.js 22.19+, Chrome or Edge and FFmpeg."}


def hyperframes_env():
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_NO_UPDATE_CHECK": "1",
           "HYPERFRAMES_SKIP_SKILLS": "1", "HYPERFRAMES_BROWSER_PATH": chrome() or "",
           "HYPERFRAMES_FFMPEG_PATH": ffmpeg or "", "HYPERFRAMES_FFPROBE_PATH": ffprobe or "",
           "HYPERFRAMES_CONFIG_DIR": str(ENGINES / "hyperframes" / "config"),
           "HYPERFRAMES_CACHE_DIR": str(ENGINES / "hyperframes" / "cache")}
    return env


CSP = "default-src 'self' 'unsafe-inline' data: blob:"


def hyperframes_render(folder, out, *, fmt="mp4", fps=30, workers=2, timeout=1800, start=None, end=None):
    """Render a Studio-authored composition folder. Outside files are refused; external requests are blocked by CSP."""
    status = hyperframes_status()
    if not status["ready"]:
        raise ValueError(status["remediation"])
    html = (Path(folder) / "index.html").read_text(encoding="utf-8")
    if CSP not in html:
        raise ValueError("Compositions must carry the Studio content security policy")
    started = time.perf_counter()
    result = subprocess.run(["node", hyperframes_cli(), "render", str(folder), "-o", str(out), "--format", fmt,
                             "--fps", str(fps), "-w", str(workers), "--refuse-outside-files", "--strict", "--quiet",
                             *(["--start", str(start)] if start is not None else []), *(["--end", str(end)] if end is not None else [])],
                            env=hyperframes_env(), capture_output=True, text=True, timeout=timeout, cwd=folder)
    if result.returncode or not Path(out).is_file():
        raise ValueError("HyperFrames render failed: " + (result.stderr or result.stdout).strip()[-1500:])
    return {"seconds": round(time.perf_counter() - started, 2), "version": status["version"]}


def status():
    return {"faster_whisper": whisper_status(), "yt_dlp": ytdlp_status(), "hyperframes": hyperframes_status(),
            "face_tracking": face_status(), "kokoro": kokoro_status(), "segmentation": segmentation_status()}


def segmentation_status():
    import presenter
    return presenter.status()


def kokoro_status():
    import narration
    return narration.status()


if __name__ == "__main__":
    print(json.dumps(status(), indent=2))
