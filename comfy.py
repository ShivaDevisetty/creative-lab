"""ComfyUI as Creative Lab's local image and video generation engine.

ComfyUI (GPL-3.0) runs as a separate loopback process from a pinned checkout in its own environment; Studio talks to it
over HTTP only. Models are pinned by repository revision and SHA-256, downloaded only by setup_manager.py, and used only
with a named reviewer's approval record. Generation holds the shared device lease (ollama_inference.device), so Ollama and
ComfyUI never load models on the 6 GB GPU at the same time, and ComfyUI's models are freed after every job.
"""
import hashlib
import json
import random
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import local_engines

ROOT = Path(__file__).resolve().parent
HOME = local_engines.ENGINES / "comfyui"
CODE = HOME / "ComfyUI"
MODELS = ROOT / ".local-runtime" / "models" / "comfyui"
WORK = ROOT / ".local-runtime" / "comfyui-work"
HOST, PORT = "127.0.0.1", 8188
# fp16 accumulation: 7-12 % faster SDXL and Wan on an RTX 4050 with equivalent output (SSIM 0.89-0.99 to the default
# at the same seed; docs/v11/workspace.md, Performance). Takes effect when ComfyUI next starts.
FLAGS = ["--fast", "fp16_accumulation"]
PIN = {"repo": "https://github.com/comfyanonymous/ComfyUI", "tag": "v0.48.0", "commit": "96489a738aa2b10cf8505d63348543d5d9e0595a",
       "license": "GPL-3.0", "torch": ["torch==2.11.0", "torchvision==0.26.0", "torchaudio==2.11.0"],
       "torch_index": "https://download.pytorch.org/whl/cu128"}
# name -> pinned files: target (under MODELS) -> (repository path, sha256, bytes)
PACKS = {
    "sdxl": {"repo": "stabilityai/stable-diffusion-xl-base-1.0", "revision": "462165984030d82259a11f4367a4eed129e94a7b",
             "license": "CreativeML Open RAIL++-M (commercial use allowed; use-based restrictions apply)",
             "scope": "Local text-to-image, image-to-image, region edits and variations. No likeness of real people without consent.",
             "files": {"checkpoints/sd_xl_base_1.0.safetensors": ("sd_xl_base_1.0.safetensors",
                       "31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b", 6938078334)}},
    "wan-vace": {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged", "revision": "d6258323e18f14c60d37899da97ca555f3118259",
                 "license": "Apache-2.0 (Wan 2.1 VACE 1.3B, umt5-xxl, Wan VAE)",
                 "scope": "Local text-to-video and reference-to-video. No likeness of real people without consent.",
                 "files": {"diffusion_models/wan2.1_vace_1.3B_fp16.safetensors": ("split_files/diffusion_models/wan2.1_vace_1.3B_fp16.safetensors",
                           "640ccc0577e6a5d4bb15cd91b11b699ef914fc55f126c5a1c544e152130784f2", 4310000000),
                           "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors": ("split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                           "c3355d30191f1f066b26d93fba017ae9809dce6c627dda5f6a66eaa651204f68", 6740000000),
                           "vae/wan_2.1_vae.safetensors": ("split_files/vae/wan_2.1_vae.safetensors",
                           "2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b", 254000000)}},
    # Upstream GitHub release; it publishes no checksum, so the SHA-256 is pinned from the identical file (same size) that
    # lllyasviel/Annotators@982e7ed keeps in Git LFS, and the download must match it.
    "esrgan": {"source": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/", "revision": "v0.1.0",
               "license": "BSD-3-Clause (weights trained on DF2K: DIV2K's terms say academic research; check before commercial use)",
               "scope": "Optional local 4x image and video-frame upscaling after generation. Not needed for basic creation.",
               "files": {"upscale_models/RealESRGAN_x4plus.pth": ("RealESRGAN_x4plus.pth",
                         "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1", 67040989)}},
}
UA = {"User-Agent": "creative-lab/11 (local model setup)"}


def python():
    return local_engines.venv_python("comfyui")


def approval(name):
    path = MODELS / f"{name}.approval.json"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if record.get("approved") is True and record.get("reviewer") else None


def pack_ready(name):
    return all((MODELS / target).is_file() for target in PACKS[name]["files"]) and approval(name) is not None


def status():
    marker = HOME / "installed.json"
    installed = json.loads(marker.read_text(encoding="utf-8")) if marker.is_file() else {}
    engine = installed.get("commit") == PIN["commit"] and python().is_file() and (CODE / "main.py").is_file()
    packs = {name: {"downloaded": all((MODELS / t).is_file() for t in pack["files"]), "approved": approval(name) is not None,
                    "license": pack["license"], "bytes": sum(f[2] for f in pack["files"].values())} for name, pack in PACKS.items()}
    return {"id": "comfyui", "installed": engine, "version": PIN["tag"], "license": PIN["license"], "torch": installed.get("torch"),
            "cuda": installed.get("cuda"), "image_ready": engine and pack_ready("sdxl"), "video_ready": engine and pack_ready("wan-vace"),
            "packs": packs, "remediation": "" if engine else "Run python setup_manager.py install-comfyui"}


# ---- setup (called by setup_manager.py only) -------------------------------------------------------------------------

def install(base_python, run):
    """Pinned checkout, own venv, CUDA torch and ComfyUI's requirements as binary wheels only."""
    HOME.mkdir(parents=True, exist_ok=True)
    if not CODE.exists():
        run(["git", "clone", "--depth", "1", "--branch", PIN["tag"], PIN["repo"], str(CODE)], timeout=900)
    head = run(["git", "-C", str(CODE), "rev-parse", "HEAD"], timeout=60).stdout.strip()
    if head != PIN["commit"]:
        raise ValueError(f"ComfyUI checkout is at {head}, not the pinned {PIN['tag']} commit")
    env = HOME / "venv"
    if not env.exists():
        run([base_python, "-m", "venv", str(env)], timeout=600)
    pip = [str(python()), "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:"]
    run(pip + ["--index-url", PIN["torch_index"], *PIN["torch"]], timeout=7200)
    run(pip + ["-r", str(CODE / "requirements.txt")], timeout=7200)
    run([str(python()), "-m", "pip", "check"], timeout=300)
    probe = run([str(python()), "-I", "-c", "import torch,json;print(json.dumps([torch.__version__,torch.cuda.is_available(),"
                 "torch.cuda.get_device_name(0) if torch.cuda.is_available() else None]))"], timeout=300).stdout.strip().splitlines()[-1]
    version, cuda, gpu = json.loads(probe)
    freeze = run([str(python()), "-m", "pip", "freeze"], timeout=300).stdout
    (HOME / "requirements-lock.txt").write_text(freeze, encoding="utf-8")
    (HOME / "installed.json").write_text(json.dumps({"commit": head, "tag": PIN["tag"], "torch": version, "cuda": cuda, "gpu": gpu,
                                                     "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=2), encoding="utf-8")
    return status()


def download(name, reviewer=None):
    """Download a pinned model pack, verifying each file's SHA-256 while it streams; keep nothing that does not match."""
    pack = PACKS[name]
    need = sum(size for target, (_, _, size) in pack["files"].items() if not (MODELS / target).is_file())
    free = shutil.disk_usage(MODELS.parent if MODELS.parent.exists() else ROOT).free
    if need and free < need + 5_000_000_000:
        raise ValueError(f"{name} needs {need / 1e9:.1f} GB plus 5 GB headroom; {free / 1e9:.1f} GB is free")
    for target, (path, sha, _) in pack["files"].items():
        dest = MODELS / target
        if dest.is_file():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        url = pack["source"] + path if "source" in pack else f"https://huggingface.co/{pack['repo']}/resolve/{pack['revision']}/{path}"
        digest = hashlib.sha256()
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as response, part.open("wb") as out:
            while chunk := response.read(8 << 20):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != sha:
            part.unlink()
            raise ValueError(f"{target} does not match the pinned SHA-256")
        part.replace(dest)
    record = {"approved": bool(reviewer), "reviewer": reviewer or "", "pack": name, "license": pack["license"], "scope": pack["scope"],
              "source": pack.get("source") or f"https://huggingface.co/{pack['repo']}", "revision": pack["revision"],
              "files": {t: {"sha256": s, "bytes": (MODELS / t).stat().st_size} for t, (_, s, _) in pack["files"].items()},
              "approved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) if reviewer else ""}
    if reviewer:
        (MODELS / f"{name}.approval.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


# ---- managed loopback server ------------------------------------------------------------------------------------------

_server = None


def _url(path):
    return f"http://{HOST}:{PORT}{path}"


def _get(path, timeout=10):
    with urllib.request.urlopen(_url(path), timeout=timeout) as r:
        return r.read()


def _post(path, body, timeout=60):
    data = json.dumps(body).encode("utf-8")
    try:
        with urllib.request.urlopen(urllib.request.Request(_url(path), data=data, headers={"Content-Type": "application/json"}), timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as error:  # a rejected workflow: say which input ComfyUI refused
        try:
            body = json.loads(error.read() or b"{}")
        except ValueError:
            body = {}
        details = [e.get("details") or e.get("message", "") for node in (body.get("node_errors") or {}).values() for e in node.get("errors", [])]
        raise ValueError("ComfyUI rejected the workflow: " + ("; ".join(filter(None, details)) or (body.get("error") or {}).get("message", "")
                                                              or f"HTTP {error.code}")[:400]) from None
    return json.loads(raw) if raw else {}


def running():
    try:
        return "system" in json.loads(_get("/system_stats", timeout=2))
    except (OSError, ValueError):
        return False


def start():
    """Start ComfyUI on loopback if it is not already running: no custom nodes, no paid API nodes, our model folders only."""
    global _server
    if running():
        return
    if not status()["installed"]:
        raise ValueError("ComfyUI is not installed. Run python setup_manager.py install-comfyui")
    for folder in ("input", "output", "temp", "user"):
        (WORK / folder).mkdir(parents=True, exist_ok=True)
    paths = WORK / "extra_model_paths.yaml"
    paths.write_text("creative_lab:\n  base_path: " + json.dumps(str(MODELS)) + "\n  is_default: true\n"
                     "  checkpoints: checkpoints\n  diffusion_models: diffusion_models\n  text_encoders: text_encoders\n  vae: vae\n  upscale_models: upscale_models\n",
                     encoding="utf-8")
    log = (WORK / "comfyui.log").open("ab")
    _server = subprocess.Popen([str(python()), "-E", "-s", "main.py", "--listen", HOST, "--port", str(PORT), "--disable-auto-launch",
                                "--disable-all-custom-nodes", "--disable-api-nodes", "--extra-model-paths-config", str(paths),
                                "--output-directory", str(WORK / "output"), "--input-directory", str(WORK / "input"),
                                "--temp-directory", str(WORK / "temp"), "--user-directory", str(WORK / "user"), *FLAGS],
                               cwd=CODE, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(240):
        if running():
            return
        if _server.poll() is not None:
            raise ValueError("ComfyUI exited while starting; see .local-runtime/comfyui-work/comfyui.log")
        time.sleep(1)
    raise ValueError("ComfyUI did not start within 4 minutes")


def stop():
    global _server
    if _server and _server.poll() is None:
        _server.terminate()
        try:
            _server.wait(30)
        except subprocess.TimeoutExpired:
            _server.kill()
    _server = None


def upload(path):
    """Copy an input image into ComfyUI's input folder (a plain file copy; ComfyUI reads it by name)."""
    folder = WORK / "input"
    folder.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16] + Path(path).suffix.lower()
    shutil.copyfile(path, folder / name)
    return name


def run(workflow, *, timeout=1800, progress=None, cancelled=None):
    """Queue an API-format workflow, wait for it and return the output files ComfyUI wrote, in node order."""
    prompt_id = _post("/prompt", {"prompt": workflow, "client_id": "creative-lab"})["prompt_id"]
    started = time.monotonic()
    while True:
        history = json.loads(_get(f"/history/{prompt_id}"))
        if prompt_id in history:
            entry = history[prompt_id]
            state = entry.get("status", {})
            if state.get("status_str") == "error":
                messages = [m[1].get("exception_message", "") for m in state.get("messages", []) if m and m[0] == "execution_error"]
                raise ValueError("ComfyUI failed: " + ("; ".join(filter(None, messages)) or "see its log")[:400])
            if state.get("completed"):
                files = []
                for node in sorted(entry.get("outputs", {}), key=lambda n: int(n) if n.isdigit() else 0):
                    for kind in ("images", "videos", "gifs", "animated"):
                        for row in entry["outputs"][node].get(kind) or []:
                            if isinstance(row, dict) and row.get("type") == "output":
                                path = (WORK / "output" / row.get("subfolder", "") / row["filename"]).resolve()
                                if (WORK / "output").resolve() in path.parents:
                                    files.append(path)
                return files
        if cancelled and cancelled():
            _post("/interrupt", {})
            raise ValueError("Cancelled")
        if time.monotonic() - started > timeout:
            _post("/interrupt", {})
            raise ValueError("ComfyUI did not finish in time")
        if progress:
            progress(min(.95, (time.monotonic() - started) / timeout * 4))
        time.sleep(1)


def choices(node, field):
    """The values a running ComfyUI offers for a node's list input (for example the model files it can see)."""
    info = json.loads(_get(f"/object_info/{node}", timeout=10)).get(node, {})
    spec = info.get("input", {}).get("required", {}).get(field) or [[]]
    return spec[1].get("options", []) if spec[0] == "COMBO" and len(spec) > 1 else spec[0] if isinstance(spec[0], list) else []


def free():
    try:
        _post("/free", {"unload_models": True, "free_memory": True}, timeout=30)
    except (OSError, ValueError):
        pass


# ---- workflows ---------------------------------------------------------------------------------------------------------

SIZES = {"1:1": (1024, 1024), "16:9": (1344, 768), "9:16": (768, 1344), "4:5": (896, 1152), "3:2": (1216, 832), "2:3": (832, 1216)}
NEGATIVE = "blurry, low quality, distorted, deformed, watermark, signature, text artifacts"
VIDEO_NEGATIVE = "static, blurry, low quality, distorted, watermark, text"


def image_workflow(prompt, *, aspect="1:1", seed=None, steps=28, cfg=6.5, negative=NEGATIVE, source=None, mask=None,
                   denoise=None, count=1):
    """SDXL text-to-image; with source, image-to-image (denoise < 1); with source and mask, a region edit: only the masked
    area (white or transparent in the mask) is regenerated."""
    width, height = SIZES[aspect]
    seed = random.randrange(2**32) if seed is None else seed
    w = {"1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "sd_xl_base_1.0.safetensors"}},
         "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
         "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["1", 1]}}}
    if source:
        w["10"] = {"class_type": "LoadImage", "inputs": {"image": source}}
        w["11"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["10", 0], "vae": ["1", 2]}}
        latent = ["11", 0]
        if mask:
            w["12"] = {"class_type": "LoadImageMask", "inputs": {"image": mask, "channel": "red"}}
            w["13"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": latent, "mask": ["12", 0]}}
            latent = ["13", 0]
        if count > 1:
            w["14"] = {"class_type": "RepeatLatentBatch", "inputs": {"samples": latent, "amount": count}}
            latent = ["14", 0]
    else:
        w["4"] = {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": count}}
        latent = ["4", 0]
    w["5"] = {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": latent,
              "seed": seed, "steps": steps, "cfg": cfg, "sampler_name": "dpmpp_2m", "scheduler": "karras",
              "denoise": denoise if denoise is not None else (0.6 if source and not mask else 1.0)}}
    w["6"] = {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}}
    w["7"] = {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": "creative-lab"}}
    return w, seed


VIDEO_SIZES = {"16:9": (832, 480), "9:16": (480, 832), "1:1": (624, 624)}


def video_workflow(prompt, *, aspect="16:9", seconds=3.0, fps=16, seed=None, steps=20, reference=None,
                   negative=None):
    """Wan 2.1 VACE 1.3B: text-to-video, or photo-to-video when a reference image is given (the photo is frame 0)."""
    negative = negative or VIDEO_NEGATIVE
    width, height = VIDEO_SIZES[aspect]
    length = max(5, min(81, int(seconds * fps) // 4 * 4 + 1))
    seed = random.randrange(2**32) if seed is None else seed
    w = {"1": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.1_vace_1.3B_fp16.safetensors", "weight_dtype": "default"}},
         "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan"}},
         "3": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
         "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
         "5": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["2", 0]}},
         "6": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
         "7": {"class_type": "WanVaceToVideo", "inputs": {"positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0], "width": width,
               "height": height, "length": length, "batch_size": 1, "strength": 1.0}}}
    if reference:
        # VACE first-frame control: the photo (cover-cropped) is frame 0 and is kept (mask 0); the following grey
        # frames are generated (mask 1). A reference_image input only borrows the subject loosely and changes the scene.
        w["20"] = {"class_type": "LoadImage", "inputs": {"image": reference}}
        w["21"] = {"class_type": "ImageScale", "inputs": {"image": ["20", 0], "upscale_method": "lanczos", "width": width,
                   "height": height, "crop": "center"}}
        w["22"] = {"class_type": "EmptyImage", "inputs": {"width": width, "height": height, "batch_size": length - 1, "color": 0x808080}}
        w["23"] = {"class_type": "ImageBatch", "inputs": {"image1": ["21", 0], "image2": ["22", 0]}}
        w["24"] = {"class_type": "EmptyImage", "inputs": {"width": width, "height": height, "batch_size": 1, "color": 0}}
        w["25"] = {"class_type": "EmptyImage", "inputs": {"width": width, "height": height, "batch_size": length - 1, "color": 0xFFFFFF}}
        w["26"] = {"class_type": "ImageBatch", "inputs": {"image1": ["24", 0], "image2": ["25", 0]}}
        w["27"] = {"class_type": "ImageToMask", "inputs": {"image": ["26", 0], "channel": "red"}}
        w["7"]["inputs"]["control_video"] = ["23", 0]
        w["7"]["inputs"]["control_masks"] = ["27", 0]
    w["8"] = {"class_type": "KSampler", "inputs": {"model": ["6", 0], "positive": ["7", 0], "negative": ["7", 1], "latent_image": ["7", 2],
              "seed": seed, "steps": steps, "cfg": 6.0, "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0}}
    w["9"] = {"class_type": "TrimVideoLatent", "inputs": {"samples": ["8", 0], "trim_amount": ["7", 3]}}
    w["10"] = {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["3", 0]}}
    w["11"] = {"class_type": "CreateVideo", "inputs": {"images": ["10", 0], "fps": fps}}
    w["12"] = {"class_type": "SaveVideo", "inputs": {"video": ["11", 0], "filename_prefix": "creative-lab/video", "format": "mp4", "codec": "h264"}}
    return w, seed, length


def generate(kind, workflow, *, timeout, progress=None, cancelled=None):
    """Run one workflow under the shared device lease: Ollama's Studio model is released first, ComfyUI's models after."""
    return generate_many(kind, [workflow], timeout=timeout, progress=progress, cancelled=cancelled)[0]


def generate_many(kind, workflows, *, timeout, progress=None, cancelled=None):
    """Several workflows under one lease, so the model loads once; returns each workflow's output files."""
    import ollama_inference
    needed = {"image": "image_ready", "video": "video_ready"}.get(kind)  # other kinds check their own pack first
    if needed and not status()[needed]:
        raise ValueError(f"Local {kind} generation needs ComfyUI and the approved {'SDXL' if kind == 'image' else 'Wan 2.1 VACE'} models")
    with ollama_inference.device() as db:
        try:
            ollama_inference.release_ollama(db, ollama_inference.active_models())
        except ValueError:
            pass  # Ollama not running: nothing to release
        db.execute("INSERT OR REPLACE INTO lease (id, model) VALUES (1, ?)", ("comfyui",))
        start()
        try:
            results = []
            for n, workflow in enumerate(workflows):
                step = (lambda f, n=n: progress((n + f) / len(workflows))) if progress else None
                results.append(run(workflow, timeout=timeout, progress=step, cancelled=cancelled))
            return results
        finally:
            free()
            db.execute("DELETE FROM lease WHERE id=1")
