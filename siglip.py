"""SigLIP base: direct image-text matching for B-roll (Apache-2.0, google/siglip-base-patch16-224, 0.8 GB).

Runs on the CPU in the existing Kokoro environment (torch 2.6 and transformers 4.48), through engines/siglip_runner.py.
Weights are pinned by revision and SHA-256 and used only with a named reviewer's approval record."""
import hashlib
import json
import time
from pathlib import Path

import execution
import local_engines
import production

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / ".local-runtime" / "models" / "siglip-base"
RUNNER = ROOT / "engines" / "siglip_runner.py"
PIN = {"repo": "google/siglip-base-patch16-224", "revision": "7fd15f0689c79d79e38b1c2e2e2370a7bf2761ed", "license": "Apache-2.0",
       "sha256": "2c63cb7d1f2e95ba501893cbb8faeb4ea9a3af295498d35097126228659c2af8",
       "files": ["config.json", "model.safetensors", "preprocessor_config.json", "special_tokens_map.json", "spiece.model",
                 "tokenizer_config.json", "README.md"]}
CACHE = "siglip-vectors.json"


def approval():
    try:
        record = json.loads((MODEL / "model.safetensors.approval.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if record.get("approved") is True and record.get("reviewer") else None


def status():
    python = local_engines.venv_python("kokoro")
    tokenizer = any(python.parent.parent.glob("Lib/site-packages/sentencepiece")) or any(python.parent.parent.glob("lib/python*/site-packages/sentencepiece"))
    ready = python.is_file() and tokenizer and (MODEL / "model.safetensors").is_file() and approval() is not None
    return {"id": "siglip", "ready": ready, "version": PIN["repo"] + "@" + PIN["revision"][:7], "license": PIN["license"],
            "remediation": "" if ready else "Run python setup_manager.py install-kokoro, then siglip-model --approve-as NAME"}


def download(reviewer=None):
    python = local_engines.venv_python("kokoro")
    if not python.is_file():
        raise ValueError("Run install-kokoro first; SigLIP uses the same environment")
    code = ("import sys;from huggingface_hub import snapshot_download;"
            "snapshot_download(sys.argv[1],revision=sys.argv[2],local_dir=sys.argv[3],allow_patterns=sys.argv[4].split(','))")
    execution.run([python, "-I", "-c", code, PIN["repo"], PIN["revision"], MODEL, ",".join(PIN["files"])], timeout=3600)
    weights = MODEL / "model.safetensors"
    if production.digest(weights) != PIN["sha256"]:
        weights.unlink()
        raise ValueError("The SigLIP weights do not match the pinned SHA-256")
    record = {"approved": bool(reviewer), "reviewer": reviewer or "", "license": PIN["license"], "sha256": PIN["sha256"],
              "version": PIN["repo"] + "@" + PIN["revision"], "source": "https://huggingface.co/" + PIN["repo"], "bytes": weights.stat().st_size,
              "scope": "Image-text matching of your own or licensed assets for B-roll suggestions; no identification of people",
              "approved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) if reviewer else ""}
    if reviewer:
        (MODEL / "model.safetensors.approval.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def embed(project, images=(), texts=()):
    """L2-normalized SigLIP vectors for image files and texts, cached per project by file digest or text. Returns
    (image_vectors, text_vectors, logit_scale, logit_bias): sigmoid(scale * cos + bias) is SigLIP's match probability."""
    if not status()["ready"]:
        raise ValueError("SigLIP is not installed and approved on this machine")
    path = production.state(project) / CACHE
    cache = production.read(path, {})
    keys_i = ["i:" + production.digest(Path(p)) for p in images]
    keys_t = ["t:" + hashlib.sha256(t.encode("utf-8")).hexdigest()[:32] for t in texts]
    todo_i = [(k, str(p)) for k, p in zip(keys_i, images) if k not in cache]
    todo_t = [(k, t) for k, t in zip(keys_t, texts) if k not in cache]
    if todo_i or todo_t or "_scale" not in cache:
        request = production.state(project) / "siglip-request.json"
        raw = []
        for key, image in todo_i:  # SigLIP's resize (224x224, bicubic) done by FFmpeg; the runner normalizes
            target = production.state(project) / "siglip-pixels" / (key[2:26] + ".rgb")
            target.parent.mkdir(parents=True, exist_ok=True)
            execution.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *execution.media_input(Path(image)), "-frames:v", "1",
                           "-vf", "scale=224:224:flags=bicubic,format=rgb24", "-f", "rawvideo", str(target)], timeout=120)
            raw.append(str(target))
        request.write_text(json.dumps({"model": str(MODEL), "images": raw, "texts": [t for _, t in todo_t]}), encoding="utf-8")
        out = execution.run([local_engines.venv_python("kokoro"), "-I", RUNNER, request], timeout=1800).stdout
        answer = json.loads(out.strip().splitlines()[-1])
        request.unlink(missing_ok=True)
        for pixels in raw:
            Path(pixels).unlink(missing_ok=True)
        for (k, _), v in zip(todo_i, answer["images"]):
            cache[k] = v
        for (k, _), v in zip(todo_t, answer["texts"]):
            cache[k] = v
        cache["_scale"], cache["_bias"] = answer["scale"], answer["bias"]
        production.save(path, cache)
    return [cache[k] for k in keys_i], [cache[k] for k in keys_t], cache["_scale"], cache["_bias"]
