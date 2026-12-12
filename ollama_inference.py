"""Bounded Ollama inference shared by Studio requests and production workers."""
import base64
from contextlib import contextmanager
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
import time
from typing import Literal
import zlib

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

import local_providers
import production
import studio

Task = Literal["recommendations", "planning", "scriptwriting", "brainstorming", "reference", "refinement"]
DEFAULT_PLANNER = "qwen3:4b"
DEFAULT_VISION = "gemma3:4b"
DEFAULT_EMBEDDING = "nomic-embed-text:v1.5"
MODEL_FILE = Path(__file__).resolve().parent / "integrations" / "ollama-models.json"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class RefinedDraft(Strict):
    draft: str = Field(min_length=1, max_length=12000)

    @field_validator("draft")
    @classmethod
    def unpadded(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Return a usable rewritten draft")
        return value


class Tuning(Strict):
    context: int = Field(ge=2048, le=16384, multiple_of=512)
    tokens: int = Field(ge=32, le=8192)
    temperature: float = Field(ge=0, le=1.5)
    top_p: float = Field(default=.9, gt=0, le=1)
    top_k: int = Field(default=40, ge=1, le=100)

    @model_validator(mode="after")
    def reserve_input(self):
        if self.tokens + 512 > self.context:
            raise ValueError("Leave at least 512 context tokens for the input")
        return self


PRESETS = {
    task: Tuning(context=ctx, tokens=tokens, temperature=temp)
    for task, (ctx, tokens, temp) in {
        "recommendations": (4096, 2048, .2), "planning": (8192, 4096, .2),
        "scriptwriting": (8192, 4096, .7), "brainstorming": (4096, 2048, .8),
        "reference": (8192, 2048, .3), "refinement": (8192, 4096, .4),
    }.items()
}


class Settings(Strict):
    planning_model: str = DEFAULT_PLANNER
    writing_model: str = DEFAULT_PLANNER
    vision_model: str = DEFAULT_VISION
    mode: Literal["automatic", "recommended", "manual"] = "automatic"
    profiles: dict[Task, Tuning] = Field(default_factory=dict)
    thinking: bool = False
    timeout_seconds: int = Field(default=100, ge=5, le=180)
    keep_alive_seconds: int = Field(default=60, ge=0, le=300)
    auto_unload: bool = True
    cpu_fallback: bool = False

    @field_validator("planning_model", "writing_model", "vision_model")
    @classmethod
    def validate_name(cls, name):
        if not local_providers.eligible_model(name):
            raise ValueError("Select a local installed model")
        return name


class ResponseError(ValueError):
    """A completed transport that did not yield a complete usable answer."""

    def __init__(self, message, reason, metrics):
        super().__init__(message)
        self.reason = reason
        self.metrics = metrics


def runtime(filename):
    root = studio.ROOT / ".local-runtime"
    if root.resolve() != root:
        raise ValueError("Linked local inference state is unavailable")
    root.mkdir(exist_ok=True)
    path = root / filename
    if path.resolve() != path:
        raise ValueError("Linked local inference state is unavailable")
    return path


def settings():
    value = production.read(runtime("ollama-settings.json"), {})
    return Settings.model_validate(value)


def save_settings(value):
    production.save(runtime("ollama-settings.json"), value.model_dump())


@lru_cache(maxsize=1)
def catalog():
    return {row["name"]: row for row in json.loads(MODEL_FILE.read_text(encoding="utf-8"))["models"]}


def annotate(rows):
    for row in rows:
        record = catalog().get(row["name"])
        if record and row.get("digest") == record["digest"]:
            row.update(license=record["license"], capabilities=record["capabilities"], reviewed=True)
    return rows


def offline():
    try:
        response = local_providers.request("ollama", "/api/status")
        return isinstance(response.get("cloud"), dict) and response["cloud"].get("disabled") is True
    except ValueError:
        return False


def gpu_memory():
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.free,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=3,
        )
        pairs = [tuple(map(int, row.split(","))) for row in result.stdout.splitlines() if row.strip()]
        free, total = max(pairs)
        return {"free_mib": free, "total_mib": total}
    except (ValueError, OSError, subprocess.SubprocessError):
        return None


@contextmanager
def device():
    # A SQLite writer lease covers FastAPI, its workers and Open-Higgsfield jobs.
    db = sqlite3.connect(runtime("inference-device.sqlite3"), timeout=4)
    try:
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS lease (id INTEGER PRIMARY KEY CHECK(id=1), model TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS activity (id INTEGER PRIMARY KEY, created REAL, data TEXT)")
        except sqlite3.OperationalError:
            raise ValueError("Studio is running another local inference job. Retry when it finishes.") from None
        with db:
            yield db
    finally:
        db.close()


def active_models():
    response = local_providers.request("ollama", "/api/ps")
    rows = response.get("models")
    if not isinstance(rows, list):
        raise ValueError("Ollama did not report active models")
    return {row["name"]: row for row in rows if isinstance(row, dict) and isinstance(row.get("name"), str)}


def release_ollama(db, active, *, keep=None):
    owned = db.execute("SELECT model FROM lease WHERE id=1").fetchone()
    if owned and owned[0] != keep:
        if owned[0] in active:
            local_providers.request("ollama", "/api/generate", {"model": owned[0], "keep_alive": 0}, timeout=8)
            if owned[0] in active_models():
                raise ValueError("Ollama is still releasing the previous Studio model. Retry shortly.")
            active.pop(owned[0], None)
        db.execute("DELETE FROM lease WHERE id=1")


def select_options(config, task, model, details, prompt, images, gpu, loaded):
    profile = config.profiles.get(task, PRESETS[task]) if config.mode == "manual" else PRESETS[task]
    context, tokens = profile.context, profile.tokens
    info = details.get("model_info")
    native = [value for key, value in info.items() if key.endswith(".context_length") and type(value) is int] if isinstance(info, dict) else []
    if native and context > min(native):
        raise ValueError("The selected context exceeds this model's reported limit")
    extension = 820 * len(images)
    # Estimate conservatively for multilingual prose and reserve room for the final answer.
    input_estimate = math.ceil(len(prompt.encode("utf-8")) / 3) + 256 + extension
    reserve = max(256, min(tokens, 1024))
    if input_estimate + reserve > context:
        raise ValueError("The request is too long for this profile. Shorten it or select a larger context.")
    cpu = not gpu
    if gpu:
        current = loaded.get("size_vram", 0)
        resident_mib = current // 1048576 if type(current) is int else 0
        free = gpu["free_mib"] + resident_mib
        weights = math.ceil(model["bytes"] / 1048576)
        overhead = 1350 if images else 720
        if config.mode == "automatic" and context > 4096 and free < weights + overhead + context // 8:
            target = 4096
            if input_estimate + min(reserve, 512) <= target:
                context = target
        cpu = free < weights + overhead + context // 8
    if cpu and not config.cpu_fallback:
        raise ValueError("Available GPU memory could not be verified or is too low. Close other GPU work, lower context, or enable CPU fallback.")
    tokens = min(tokens, context - input_estimate)
    options = {"num_ctx": context, "num_predict": tokens, "temperature": profile.temperature,
               "top_p": profile.top_p, "top_k": profile.top_k}
    if cpu:
        options["num_gpu"] = 0
    else:
        # Force the GPU request or fail cleanly instead of silently offloading when CPU fallback is disabled.
        options["num_gpu"] = 999
    return options, cpu


def metrics(result, elapsed, options, attempt, thinking, gpu, row):
    safe_count = lambda key: result.get(key) if type(result.get(key)) is int and result[key] >= 0 else 0
    eval_count, runtime_ns = safe_count("eval_count"), safe_count("eval_duration")
    return {"seconds": round(elapsed, 3), "prompt_tokens": safe_count("prompt_eval_count"), "tokens": eval_count,
            "tokens_per_second": round(eval_count * 1e9 / runtime_ns, 2) if runtime_ns else None,
            "load_seconds": round(safe_count("load_duration") / 1e9, 3), "context": options["num_ctx"],
            "limit": options["num_predict"], "attempts": attempt, "thinking": thinking,
            "gpu_free_mib_before": gpu["free_mib"] if gpu else None,
            "model_vram_bytes": row.get("size_vram"), "model_size_bytes": row.get("size"),
            "compute": "cpu" if options["num_gpu"] == 0 else "gpu-requested",
            "done_reason": result.get("done_reason") if result.get("done_reason") in {"stop", "length", "load", "unload"} else "unknown"}


def response_text(result, schema, evidence):
    reason = evidence["done_reason"]
    if reason == "length":
        raise ResponseError("Ollama stopped at the generation limit. Increase output tokens or shorten the request.", reason, evidence)
    if evidence.get("context") and evidence.get("prompt_tokens", 0) + evidence.get("tokens", 0) >= evidence["context"]:
        raise ResponseError("Ollama exhausted the usable context. Shorten the request or choose a larger context.", "context", evidence)
    if result.get("done") is not True or reason != "stop":
        raise ResponseError("Ollama did not confirm a complete response. Retry the request.", "incomplete", evidence)
    message = result.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip() or "<think>" in content.lower():
        raise ResponseError("Ollama returned no usable final answer. Try with thinking disabled.", "empty", evidence)
    text = content.strip()
    if schema is None:
        return text, None
    try:
        parsed = schema.model_validate_json(text).model_dump()
    except ValidationError:
        raise ResponseError("Ollama returned invalid structured output. No model proposal was applied.", "schema", evidence) from None
    return text, parsed


def record(db, model, task, project, evidence, status):
    data = {"model": model, "task": task, "project": project, "status": status, "metrics": evidence}
    db.execute("INSERT INTO activity(created,data) VALUES (?,?)", (time.time(), json.dumps(data)))
    db.execute("DELETE FROM activity WHERE id <= (SELECT max(id) - 100 FROM activity)")


def history():
    path = runtime("inference-device.sqlite3")
    if not path.is_file():
        return []
    db = sqlite3.connect(path, timeout=1)
    try:
        if not db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='activity'").fetchone():
            return []
        return [json.loads(data) | {"id": identifier, "created": created}
                for identifier, created, data in db.execute("SELECT id,created,data FROM activity ORDER BY id DESC LIMIT 100")]
    finally:
        db.close()


def chat(model, task, prompt, *, config=None, schema=None, images=(), reviewed=True, project=None):
    if os.getenv("STUDIO_LOCAL_INFERENCE") != "1":
        raise ValueError("Local inference needs explicit opt-in. Set STUDIO_LOCAL_INFERENCE=1 and restart Studio.")
    if not local_providers.eligible_model(model) or not 1 <= len(prompt.strip()) <= 20000:
        raise ValueError("Select a local model and enter a request of at most 20,000 characters")
    if len(images) > 2 or any(not 0 < len(data) <= 500_000 for data in images):
        raise ValueError("Use up to two normalized local image samples per request")
    config = config or settings()
    if not offline():
        raise ValueError("Ollama must report cloud disabled. Set OLLAMA_NO_CLOUD=1 and restart Ollama.")
    tags = local_providers.request("ollama", "/api/tags")
    available = annotate(local_providers.installed_models("ollama", tags))
    info = next((item for item in available if item["name"] == model), None)
    if not info or (reviewed and not info.get("reviewed")):
        raise ValueError("Select an installed local model whose exact digest is reviewed in the model registry")
    details = local_providers.request("ollama", "/api/show", {"model": model})
    caps = details.get("capabilities", [])
    if reviewed:
        license_text = details.get("license")
        digest = hashlib.sha256(license_text.encode("utf-8")).hexdigest() if isinstance(license_text, str) else None
        if digest != catalog()[model]["license_sha256"]:
            raise ValueError("The installed model license metadata does not match its reviewed build")
    if details.get("remote_model") or details.get("remote_host") or "completion" not in caps:
        raise ValueError("The selected model does not support local text generation")
    if images and "vision" not in caps:
        raise ValueError("The selected model does not accept image inputs")
    message = {"role": "user", "content": prompt.strip()}
    if images:
        message["images"] = [base64.b64encode(value).decode("ascii") for value in images]
    with device() as db:
        loaded = active_models()
        release_ollama(db, loaded, keep=model)
        options, cpu = select_options(config, task, info, details, prompt, images, gpu_memory(), loaded.get(model, {}))
        if not cpu and any(row.get("size_vram", 0) for name, row in loaded.items() if name != model):
            if not config.cpu_fallback:
                raise ValueError("Another Ollama model is using GPU memory. Release it or enable CPU fallback.")
            options["num_gpu"] = 0
        thinking = config.thinking if "thinking" in caps else None
        own = model not in loaded or bool(db.execute("SELECT 1 FROM lease WHERE id=1 AND model=?", (model,)).fetchone())
        deadline = time.monotonic() + config.timeout_seconds
        args = {"model": model, "messages": [message], "stream": False, "options": options,
                "keep_alive": (0 if config.auto_unload else config.keep_alive_seconds) if own else config.keep_alive_seconds}
        if thinking is not None:
            args["think"] = thinking
        if schema:
            args["format"] = schema.model_json_schema()
        # Keep an owned model briefly to take a real VRAM sample, then unload under the same lease.
        if own:
            if config.auto_unload or not config.keep_alive_seconds:
                args["keep_alive"] = 20
            db.execute("INSERT INTO lease (id,model) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET model=excluded.model", (model,))
        start = time.monotonic()
        try:
            for attempt in (1, 2):
                remaining = deadline - time.monotonic()
                if remaining <= 1:
                    raise ValueError("Ollama exceeded the configured inference timeout")
                gpu = gpu_memory()
                result = local_providers.request("ollama", "/api/chat", args, timeout=remaining)
                try:
                    row = active_models().get(model, {})
                except ValueError:
                    row = {}
                evidence = metrics(result, time.monotonic()-start, options, attempt, args.get("think"), gpu, row)
                try:
                    text, parsed = response_text(result, schema, evidence)
                except ResponseError as error:
                    # Retrying is useful when thinking consumed the generation budget or output violated its schema.
                    if attempt == 2 or time.monotonic() + 5 >= deadline or (error.reason == "length" and args.get("think") is not True):
                        raise
                    if args.get("think") is True:
                        args["think"] = False
                    continue
                record(db, model, task, project, evidence, "complete")
                return {"provider": "ollama", "model": model, "digest": info.get("digest"), "task": task,
                        "text": text, "structured": parsed, "metrics": evidence}
        except ResponseError as error:
            record(db, model, task, project, error.metrics, error.reason)
            raise
        except ValueError:
            record(db, model, task, project, {"seconds": round(time.monotonic()-start, 3)}, "failed")
            raise
        finally:
            if own and (config.auto_unload or not config.keep_alive_seconds):
                try:
                    release_ollama(db, {model: {}})
                except ValueError:
                    # The marker allows the next request to release a lingering model after a timeout.
                    pass
            db.commit()


def approval_file(model):
    """Where setup_manager records a named reviewer's approval of a model that the registry marks approval-required."""
    folder = runtime("models") / "ollama"
    return folder / (model.replace(":", "-").replace("/", "-") + ".approval.json")


def approved(model, digest):
    record = production.read(approval_file(model), None)
    return bool(record and record.get("approved") and record.get("reviewer") and record.get("digest") == digest)


def embed(texts, *, model=DEFAULT_EMBEDDING, project=None):
    """Local text embeddings from the reviewed, approved embedding model. Same safeguards as chat: explicit opt-in,
    cloud disabled, exact reviewed digest and licence, one Studio model on the device at a time."""
    if os.getenv("STUDIO_LOCAL_INFERENCE") != "1":
        raise ValueError("Local inference needs explicit opt-in. Set STUDIO_LOCAL_INFERENCE=1 and restart Studio.")
    if not texts or len(texts) > 512 or any(not isinstance(t, str) or not 1 <= len(t.strip()) <= 4000 for t in texts):
        raise ValueError("Embed between 1 and 512 texts of at most 4,000 characters")
    entry = catalog().get(model)
    if not entry or "embedding" not in entry["capabilities"]:
        raise ValueError("Select an embedding model that is reviewed in the model registry")
    if not offline():
        raise ValueError("Ollama must report cloud disabled. Set OLLAMA_NO_CLOUD=1 and restart Ollama.")
    info = next((row for row in annotate(local_providers.installed_models("ollama", local_providers.request("ollama", "/api/tags")))
                 if row["name"] == model), None)
    if not info or not info.get("reviewed"):
        raise ValueError(f"Install {model} with its reviewed digest: setup_manager.py embedding-model --approve-as \"Your Name\"")
    if not approved(model, info["digest"]):
        raise ValueError(f"Approve {model} first: setup_manager.py embedding-model --approve-as \"Your Name\"")
    details = local_providers.request("ollama", "/api/show", {"model": model})
    license_text = details.get("license")
    if not isinstance(license_text, str) or hashlib.sha256(license_text.encode("utf-8")).hexdigest() != entry["license_sha256"]:
        raise ValueError("The installed model license metadata does not match its reviewed build")
    if details.get("remote_model") or details.get("remote_host") or "embedding" not in details.get("capabilities", []):
        raise ValueError("The selected model does not provide local embeddings")
    with device() as db:
        release_ollama(db, active_models(), keep=model)
        db.execute("INSERT INTO lease (id,model) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET model=excluded.model", (model,))
        start, vectors, row = time.monotonic(), [], {}
        try:
            for first in range(0, len(texts), 32):
                batch = texts[first:first + 32]
                result = local_providers.request("ollama", "/api/embed", {"model": model, "input": batch, "truncate": True,
                                                                          "keep_alive": 20}, timeout=120)
                rows = result.get("embeddings")
                if not isinstance(rows, list) or len(rows) != len(batch) or any(
                        not isinstance(v, list) or len(v) != entry["dimensions"] or not all(type(x) in (int, float) for x in v) for v in rows):
                    raise ValueError("Ollama returned malformed embeddings")
                vectors += rows
                if not row:
                    try:
                        row = active_models().get(model, {})
                    except ValueError:
                        row = {}
            evidence = {"seconds": round(time.monotonic() - start, 3), "texts": len(texts), "dimensions": entry["dimensions"],
                        "model_vram_bytes": row.get("size_vram"), "model_size_bytes": row.get("size")}
            record(db, model, "embedding", project, evidence, "complete")
            return {"provider": "ollama", "model": model, "digest": info["digest"], "vectors": vectors, "metrics": evidence}
        except ValueError:
            record(db, model, "embedding", project, {"seconds": round(time.monotonic() - start, 3)}, "failed")
            raise
        finally:
            try:
                release_ollama(db, {model: {}})
            except ValueError:
                pass
            db.commit()


def refine(model, prompt, *, config, project):
    directive = "Return one finished revision in the draft field. Preserve facts and constraints. Stop at the end of the revision."
    result = chat(model, "refinement", directive + "\n\n" + prompt,
                  config=config, project=project, schema=RefinedDraft)
    return result | {"text": result["structured"]["draft"]}


def color_sample(red, green, blue):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind+data))
    width = height = 160
    rows = (b"\x00" + bytes((red, green, blue)) * width) * height
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width,height,8,2,0,0,0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
