"""Bounded loopback clients for explicitly configured local AI services."""
import http.client
import ipaddress
import json
import os
import re
from urllib.parse import urlsplit

PROVIDERS = {
    "ollama": ("127.0.0.1:11434", "/api/tags"),
    "llama": ("127.0.0.1:8080", "/v1/models"),
    "comfyui": ("127.0.0.1:8188", "/system_stats"),
    "open-higgsfield": ("127.0.0.1:8787", "/studio/api/local/models/dreamshaper-8"),
}
MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")
BODY_LIMIT = 2 * 1024 * 1024
IMAGE_MODELS = {"dreamshaper-8", "realistic-vision-v5.1", "z-image-turbo", "sdxl-base-1.0"}


def endpoint(provider, value=None):
    default, _ = PROVIDERS[provider]
    url = value if value is not None else os.getenv("STUDIO_" + provider.upper().replace("-", "_") + "_URL", "http://" + default)
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if (parsed.scheme != "http" or parsed.username is not None or parsed.password is not None
                or parsed.path not in ("", "/") or parsed.query or parsed.fragment or "%" in host
                or not ipaddress.ip_address(host).is_loopback or not parsed.port):
            raise ValueError
    except ValueError:
        raise ValueError("Provider URL must use a literal loopback IP and explicit port, without credentials or a path") from None
    return host, parsed.port


def request_bytes(provider, path, data=None, *, timeout=3, limit=BODY_LIMIT):
    host, port = endpoint(provider)
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET" if data is None else "POST", path, body=None if data is None else json.dumps(data),
                     headers={"Accept": "application/json", "Content-Type": "application/json"})
        reply = conn.getresponse()
        if not 200 <= reply.status < 300:
            raise ValueError(f"Local {provider} returned HTTP {reply.status}")
        payload = reply.read(limit + 1)
        if len(payload) > limit:
            raise ValueError(f"Local {provider} response exceeds the size limit")
        return payload
    except TimeoutError:
        raise ValueError(f"Local {provider} timed out") from None
    except (OSError, http.client.HTTPException):
        raise ValueError(f"Local {provider} is unreachable or returned an invalid response") from None
    finally:
        conn.close()


def request(provider, path, data=None, *, timeout=3):
    try:
        result = json.loads(request_bytes(provider, path, data, timeout=timeout))
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError(f"Invalid response from local {provider}") from None
    if not isinstance(result, dict):
        raise ValueError(f"Invalid response from local {provider}")
    return result


def image_model():
    model = os.getenv("STUDIO_OPEN_HIGGSFIELD_IMAGE_MODEL", "")
    if model not in IMAGE_MODELS or os.getenv("STUDIO_LOCAL_INFERENCE") != "1":
        raise ValueError("Set STUDIO_LOCAL_INFERENCE and a reviewed STUDIO_OPEN_HIGGSFIELD_IMAGE_MODEL")
    return model


def generate_image(prompt, aspect):
    model = image_model()
    if not 1 <= len(prompt.strip()) <= 4000 or aspect not in {"1:1", "16:9", "9:16"}:
        raise ValueError("Enter a prompt and choose a supported canvas aspect")
    provider = "open-higgsfield"
    status = request(provider, "/studio/api/local/models/" + model)
    if status.get("ready") is not True or status.get("installed") is not True:
        raise ValueError("The reviewed local Open-Higgsfield model or its engine is unavailable")
    result = request(provider, "/studio/api/generate/image",
                     {"model": "local/" + model, "prompt": prompt.strip(), "aspect_ratio": aspect, "n": 1},
                     timeout=180)
    records = result.get("data")
    first = records[0] if isinstance(records, list) and records and isinstance(records[0], dict) else {}
    path = first.get("url", "")
    if not isinstance(path, str) or not re.fullmatch(r"/files/[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\.png", path) or ".." in path:
        raise ValueError("Open-Higgsfield did not return an allowed local PNG path")
    raw = request_bytes(provider, path, timeout=20, limit=16 * 1024 * 1024)
    if not raw.startswith(bytes.fromhex("89504e470d0a1a0a")):
        raise ValueError("Open-Higgsfield did not return a PNG")
    return raw


def eligible_model(name):
    return bool(MODEL_NAME.fullmatch(name)) and not re.search(r"(?:[-:]cloud)(?:$|[-:/])", name, re.I)


def installed_models(provider, body):
    records = body.get("models" if provider == "ollama" else "data", [])
    if not isinstance(records, list):
        return []
    result = []
    for record in records[:250]:
        if not isinstance(record, dict):
            continue
        name = record.get("name" if provider == "ollama" else "id")
        if not isinstance(name, str) or not eligible_model(name):
            continue
        size = record.get("size")
        if provider == "ollama" and (type(size) is not int or size <= 0 or record.get("remote_model") or record.get("remote_host")):
            continue
        details = record.get("details")
        details = details if isinstance(details, dict) else {}
        result.append({"name": name, "bytes": size if type(size) is int else None, "family": details.get("family"),
                       "quantization": details.get("quantization_level"), "digest": record.get("digest"),
                       "license": "Review exact model terms"})
    return result


def status(provider):
    _, path = PROVIDERS[provider]
    try:
        configured_image = os.getenv("STUDIO_OPEN_HIGGSFIELD_IMAGE_MODEL", "")
        if provider == "open-higgsfield" and configured_image in IMAGE_MODELS:
            path = "/studio/api/local/models/" + configured_image
        body = request(provider, path)
        host, port = endpoint(provider)
        enabled = os.getenv("STUDIO_LOCAL_INFERENCE") == "1"
        models = []
        inference = False
        cloud_disabled = None
        if provider in {"ollama", "llama"}:
            models = installed_models(provider, body)
            if provider == "ollama":
                import ollama_inference
                models = ollama_inference.annotate(models)
                cloud_disabled = ollama_inference.offline()
            inference = enabled and bool(models) and cloud_disabled is not False
        elif provider == "open-higgsfield":
            model = path.rsplit("/", 1)[1]
            ready = body.get("ready") is True and body.get("installed") is True
            license = body.get("license")
            size = body.get("total_bytes")
            models = [{"name": model, "bytes": size if type(size) is int and size > 0 else None,
                       "license": license[:500] if isinstance(license, str) and license else "Review exact model terms",
                       "ready": ready}]
            inference = enabled and model == configured_image and ready
        return {"id": provider, "online": True, "host": host, "port": port, "inference": inference,
                "models": models, "cloud_disabled": cloud_disabled,
                "detail": ("Local inference available" if inference else
                           "Discovery only. Restart Ollama with cloud features disabled." if provider == "ollama" and cloud_disabled is False
                           else "Discovery only")}
    except ValueError as error:
        return {"id": provider, "online": False, "inference": False, "models": [], "detail": str(error)}


def generate(provider, model, prompt, *, config=None):
    if provider == "ollama":
        import ollama_inference
        return ollama_inference.chat(model, "refinement", prompt, config=config, reviewed=False)
    if provider != "llama" or os.getenv("STUDIO_LOCAL_INFERENCE") != "1":
        raise ValueError("Enable local inference only after configuring an offline local runtime")
    if not eligible_model(model) or not 1 <= len(prompt.strip()) <= 12000:
        raise ValueError("Choose a local model and enter a prompt of at most 12,000 characters")
    discovered = installed_models(provider, request(provider, PROVIDERS[provider][1]))
    if model not in {entry["name"] for entry in discovered}:
        raise ValueError("The selected model is absent from local discovery")
    messages = [{"role": "user", "content": prompt.strip()}]
    result = request(provider, "/v1/chat/completions", {"model": model, "messages": messages,
                     "stream": False, "max_tokens": 1024}, timeout=90)
    items = result.get("choices") or []
    message = items[0].get("message") if isinstance(items, list) and items and isinstance(items[0], dict) else None
    text = message.get("content") if isinstance(message, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Local model did not return usable text")
    return {"provider": provider, "model": model, "text": text[:48000]}
