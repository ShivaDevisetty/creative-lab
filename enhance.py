"""Optional enhancement after generation: Real-ESRGAN x4plus upscaling (ComfyUI), motion-compensated frame interpolation
(FFmpeg minterpolate, not RIFE: RIFE stays held because its weights have no published checksum), and a before/after
comparison. Nothing here is needed for basic creation.

Resource-aware: frames are upscaled one at a time (ComfyUI keeps the model loaded between them and its node halves the
tile size on a GPU out-of-memory), inputs and outputs are capped in size and length, and the GPU lease is shared with
the other local engines, so Ollama is released first and ComfyUI's models are freed afterwards."""
import json
import shutil
import tempfile
import time
from pathlib import Path

import comfy
import execution

IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
MODEL = "RealESRGAN_x4plus.pth"
MAX_INPUT_PIXELS = 1_100_000   # a 1024x1024 SDXL image or an 832x480 Wan clip; larger inputs gain little from 4x
MAX_OUTPUT_SIDE = 4096
MAX_FRAMES = 160               # 10 s of Wan output at 16 fps; measured 5.7 s per 832x480 frame at 2x on a 6 GB laptop GPU


def upscale_workflow(image, scale):
    w = {"1": {"class_type": "LoadImage", "inputs": {"image": image}},
         "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": MODEL}},
         "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}}}
    last = ["3", 0]
    if scale != 4:  # the model is 4x; a 2x result is the 4x result resized down, which keeps its detail
        w["4"] = {"class_type": "ImageScaleBy", "inputs": {"image": last, "upscale_method": "lanczos", "scale_by": scale / 4}}
        last = ["4", 0]
    w["9"] = {"class_type": "SaveImage", "inputs": {"images": last, "filename_prefix": "creative-lab/upscale"}}
    return w


def plan(source, upscale, interpolate):
    """Check the request against the source and the resource limits; returns the probed facts."""
    info = execution.probe(source)
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if not video:
        raise ValueError("That file has no picture to enhance")
    width, height = int(video["width"]), int(video["height"])
    still = source.suffix.lower() in IMAGES
    num, den = (video.get("avg_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den) if float(den) else 0
    frames = 1 if still else round(float(info.get("format", {}).get("duration") or 0) * fps)
    if upscale == 1 and not interpolate:
        raise ValueError("Choose upscaling, frame interpolation or both")
    if interpolate and still:
        raise ValueError("Frame interpolation needs a video")
    if upscale > 1:
        if width * height > MAX_INPUT_PIXELS:
            raise ValueError(f"Upscaling takes pictures up to about 1 megapixel; this one is {width}x{height}")
        if max(width, height) * upscale > MAX_OUTPUT_SIDE:
            raise ValueError(f"{upscale}x would make {width * upscale}x{height * upscale}; the limit is {MAX_OUTPUT_SIDE} px on the long side")
        if frames > MAX_FRAMES:
            raise ValueError(f"Upscaling takes videos up to {MAX_FRAMES} frames; this one has {frames}")
        if not comfy.status()["installed"] or not comfy.pack_ready("esrgan"):
            raise ValueError("Upscaling needs ComfyUI and the approved Real-ESRGAN pack: python setup_manager.py comfy-models esrgan")
        if comfy.running() and MODEL not in comfy.choices("UpscaleModelLoader", "model_name"):
            raise ValueError("ComfyUI was started before the upscale model was installed and cannot see it yet. "
                             "Close ComfyUI (or restart the computer) and try again; the Studio starts it with the new model folder.")
    return {"width": width, "height": height, "fps": fps, "frames": frames, "still": still,
            "audio": any(s.get("codec_type") == "audio" for s in info.get("streams", []))}


def upscale_frames(frames, scale, progress):
    """Upscale PNG frames in place, one ComfyUI prompt each, under one GPU lease."""
    workflows = [upscale_workflow(comfy.upload(f), scale) for f in frames]
    results = comfy.generate_many("upscale", workflows, timeout=600, progress=progress)
    for frame, files in zip(frames, results):
        if not files:
            raise ValueError("ComfyUI finished without an upscaled frame")
        shutil.copyfile(files[0], frame)
        files[0].unlink(missing_ok=True)
    return frames


def compare(before, after, out, size, fps=None):
    """Side by side: the source resized to the result's size (lanczos) on the left, the result on the right."""
    width, height = size
    left = f"[0:v]scale={width}:{height}:flags=lanczos,setsar=1" + (f",fps={fps:.6f}" if fps else "") + "[a]"
    filters = f"{left};[1:v]setsar=1[b];[a][b]hstack=inputs=2"
    if fps is None:
        execution.ff([*execution.media_input(before), *execution.media_input(after), "-filter_complex", filters, "-frames:v", "1", out])
    else:
        execution.ff([*execution.media_input(before), *execution.media_input(after), "-filter_complex", filters, "-an",
                      "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-shortest", out])


def run(source, out, name, *, upscale=2, interpolate=False, progress=lambda f, p: None):
    """Enhance source into out (same kind of file). name: the final output name, for the companion files
    <name stem>-compare.(png|mp4) and <name>.json. Returns the report."""
    source, out = Path(source), Path(out)
    facts = plan(source, upscale, interpolate)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="enhance-") as scratch:
        scratch = Path(scratch)
        if facts["still"]:
            frame = scratch / "frame.png"
            execution.ff([*execution.media_input(source), "-frames:v", "1", frame])
            upscale_frames([frame], upscale, lambda f: progress(f, "Upscaling with Real-ESRGAN"))
            with frame.open("rb") as a, out.open("xb") as b:
                shutil.copyfileobj(a, b)
        else:
            current = source
            if upscale > 1:
                execution.ff([*execution.media_input(source), "-fps_mode", "passthrough", scratch / "f%05d.png"])
                frames = sorted(scratch.glob("f*.png"))
                upscale_frames(frames, upscale, lambda f: progress(f * (.8 if interpolate else 1), "Upscaling with Real-ESRGAN"))
                current = scratch / "upscaled.mkv"
                execution.ff(["-framerate", f"{facts['fps']:.6f}", "-i", scratch / "f%05d.png", *execution.media_input(source),
                              "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "16", "-preset", "slow", "-pix_fmt", "yuv420p",
                              "-c:a", "copy", current])
            if interpolate:
                progress(.85 if upscale > 1 else .1, "Interpolating frames (FFmpeg motion compensation)")
                target = facts["fps"] * 2
                execution.ff([*execution.media_input(current), "-map", "0:v", "-map", "0:a?",
                              "-vf", f"minterpolate=fps={target:.6f}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1",
                              "-c:v", "libx264", "-crf", "16", "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "copy",
                              scratch / "interpolated.mp4"])
                current = scratch / "interpolated.mp4"
            execution.ff([*execution.media_input(current), "-map", "0", "-c", "copy", "-movflags", "+faststart", out])
    result = next(s for s in execution.probe(out)["streams"] if s.get("codec_type") == "video")
    num, den = result.get("avg_frame_rate", "0/1").split("/")
    after_fps = round(float(num) / float(den), 3) if float(den) else 0
    comparison = out.with_name(Path(name).stem + "-compare" + (".png" if facts["still"] else ".mp4"))
    compare(source, out, comparison, (result["width"], result["height"]), None if facts["still"] else after_fps)
    report = {"source": source.name, "output": Path(name).name, "comparison": comparison.name,
              "before": {k: facts[k] for k in ("width", "height", "fps", "frames")},
              "after": {"width": result["width"], "height": result["height"], "fps": after_fps},
              "upscale": {"scale": upscale, "model": "Real-ESRGAN x4plus (BSD-3-Clause), ComfyUI"} if upscale > 1 else None,
              "interpolation": {"method": "FFmpeg minterpolate, motion-compensated (not RIFE)"} if interpolate else None,
              "seconds": round(time.monotonic() - started, 1)}
    out.with_name(Path(name).name + ".json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report
