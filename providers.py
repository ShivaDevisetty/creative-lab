"""AI providers and connections: one place for cloud and local creative-intelligence providers.

Secrets live only in the operating system's credential store (Windows Credential Manager, per user, this machine).
The browser receives masked hints and connection state, never a saved key. Cloud providers are off until you allow
them, media is never sent to a cloud provider unless you also allow that, and local-only mode blocks every cloud call.
Nothing switches from your chosen provider to another one unless you configured that fallback yourself.
"""
import contextlib
import ctypes
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

import production

ROOT = Path(__file__).resolve().parent
SETTINGS = ROOT / ".local-runtime" / "providers.json"
USAGE = ROOT / ".local-runtime" / "provider-usage.sqlite3"
TARGET = "CreativeLab/provider/"
LOCK = threading.Lock()

# What each adapter actually does. "chat" means creative intelligence (planning, writing, revisions) through the
# provider's official REST API. Media generation by cloud providers is not wired: Creative Lab's own engines render media.
CATALOG = {
    "ollama": {"name": "Ollama", "kind": "local", "auth": "Local endpoint", "base": "http://127.0.0.1:11434", "chat": True,
               "link": "https://ollama.com/download", "capabilities": ["chat", "vision (approved models)", "embeddings"]},
    "anthropic": {"name": "Anthropic Claude", "kind": "cloud", "auth": "API key", "base": "https://api.anthropic.com/v1", "chat": True,
                  "link": "https://console.anthropic.com/settings/keys", "capabilities": ["chat"]},
    "openai": {"name": "OpenAI", "kind": "cloud", "auth": "API key", "base": "https://api.openai.com/v1", "chat": True,
               "link": "https://platform.openai.com/api-keys", "capabilities": ["chat"]},
    "gemini": {"name": "Google Gemini", "kind": "cloud", "auth": "API key", "base": "https://generativelanguage.googleapis.com/v1beta",
               "chat": True, "link": "https://aistudio.google.com/apikey", "capabilities": ["chat"]},
    "openrouter": {"name": "OpenRouter", "kind": "cloud", "auth": "API key", "base": "https://openrouter.ai/api/v1", "chat": True,
                   "link": "https://openrouter.ai/keys", "capabilities": ["chat", "reported cost per request"]},
    "groq": {"name": "Groq", "kind": "cloud", "auth": "API key", "base": "https://api.groq.com/openai/v1", "chat": True,
             "link": "https://console.groq.com/keys", "capabilities": ["chat", "rate-limit headers"]},
    "huggingface": {"name": "Hugging Face", "kind": "cloud", "auth": "Access token", "base": "https://router.huggingface.co/v1", "chat": True,
                    "link": "https://huggingface.co/settings/tokens", "capabilities": ["chat (inference providers)"]},
    "replicate": {"name": "Replicate", "kind": "cloud", "auth": "API token", "base": "https://api.replicate.com/v1", "chat": False,
                  "link": "https://replicate.com/account/api-tokens", "capabilities": ["connection test only; media models not wired"]},
    "custom": {"name": "Custom OpenAI-compatible", "kind": "cloud", "auth": "API key (optional)", "base": "", "chat": True,
               "link": "", "capabilities": ["chat"]},
}
CLIS = {"claude": "Claude Code", "codex": "Codex CLI", "gemini": "Gemini CLI"}
Provider = Literal["ollama", "anthropic", "openai", "gemini", "openrouter", "groq", "huggingface", "replicate", "custom"]


# ---- operating-system credential store --------------------------------------------------------------------------------

class _Credential(ctypes.Structure):
    if os.name == "nt":
        from ctypes import wintypes as _w
        _fields_ = [("Flags", _w.DWORD), ("Type", _w.DWORD), ("TargetName", _w.LPWSTR), ("Comment", _w.LPWSTR),
                    ("LastWritten", _w.FILETIME), ("CredentialBlobSize", _w.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", _w.DWORD), ("AttributeCount", _w.DWORD), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", _w.LPWSTR), ("UserName", _w.LPWSTR)]


class Vault:
    """Windows Credential Manager (generic credentials, persisted for this user on this machine). Other systems have no
    backend here, so saving a key fails closed instead of falling back to a file."""

    def _api(self):
        if os.name != "nt":
            raise ValueError("Secure credential storage needs Windows Credential Manager on this machine")
        return ctypes.WinDLL("advapi32", use_last_error=True)

    def put(self, provider, secret):
        api = self._api()
        blob = secret.encode("utf-16-le")
        buffer = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        record = _Credential(Type=1, TargetName=TARGET + provider, CredentialBlobSize=len(blob),
                             CredentialBlob=ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)), Persist=2, UserName="creative-lab")
        if not api.CredWriteW(ctypes.byref(record), 0):
            raise ValueError("Windows Credential Manager refused the credential")

    def get(self, provider):
        api = self._api()
        pointer = ctypes.POINTER(_Credential)()
        if not api.CredReadW(TARGET + provider, 1, 0, ctypes.byref(pointer)):
            return None
        try:
            item = pointer.contents
            return ctypes.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("utf-16-le")
        finally:
            api.CredFree(pointer)

    def delete(self, provider):
        self._api().CredDeleteW(TARGET + provider, 1, 0)


vault = Vault()


def mask(secret):
    return (secret[:3] + "…" + secret[-4:]) if len(secret) >= 12 else "…" + secret[-2:]


# ---- non-secret settings ----------------------------------------------------------------------------------------------

class Budget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requests: int | None = Field(default=None, ge=0, le=1_000_000)
    tokens: int | None = Field(default=None, ge=0, le=10_000_000_000)


class ProviderSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cloud_allowed: bool = False
    media_allowed: bool = False
    default_model: str = Field(default="", max_length=200)
    base_url: str = Field(default="", max_length=300)
    budget: Budget = Budget()


class Global(BaseModel):
    model_config = ConfigDict(extra="forbid")
    local_only: bool = False
    default_provider: Provider = "ollama"
    fallback: list[Provider] = Field(default_factory=list, max_length=4)


def load():
    data = production.read(SETTINGS, {})
    data.setdefault("global", Global().model_dump())
    data.setdefault("providers", {})
    for key in CATALOG:
        data["providers"].setdefault(key, {})
        data["providers"][key].setdefault("settings", ProviderSettings().model_dump())
    return data


def save(data):
    production.save(SETTINGS, data)


def base_url(provider, data=None):
    if provider != "custom":
        return CATALOG[provider]["base"]
    url = (data or load())["providers"]["custom"]["settings"].get("base_url", "")
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._~/-]*)?|http://127\.0\.0\.1:\d+(/[A-Za-z0-9._~/-]*)?", url or ""):
        raise ValueError("Set an https base URL (or a loopback http URL) for the custom provider")
    return url.rstrip("/")


def public(provider, data=None):
    """What the browser may see about a provider: never the key itself."""
    data = data or load()
    row = data["providers"][provider]
    info = CATALOG[provider]
    has_key = bool(row.get("masked"))
    return {"id": provider, **{k: info[k] for k in ("name", "kind", "auth", "link", "capabilities", "chat")},
            "credential": row.get("masked") if has_key else None, "saved_at": row.get("saved_at"),
            "status": row.get("status", "not configured" if info["kind"] == "cloud" and not has_key else "untested"),
            "last_ok": row.get("last_ok"), "last_error": row.get("last_error"), "models": row.get("models", [])[:400],
            "rate_limits": row.get("rate_limits", {}), "settings": row["settings"], "usage": usage_summary(provider)}


def overview():
    data = load()
    import shutil
    return {"global": data["global"], "providers": [public(p, data) for p in CATALOG],
            "clis": [{"id": k, "name": v, "installed": bool(shutil.which(k)),
                      "note": "Signs in with its own account. It can use Creative Lab's production tools through the MCP server."}
                     for k, v in CLIS.items()]}


def store_key(provider, secret):
    secret = secret.strip()
    if provider == "ollama":
        raise ValueError("Ollama uses a local endpoint, not a key")
    if not 8 <= len(secret) <= 512 or not re.fullmatch(r"[\x21-\x7e]+", secret):
        raise ValueError("Paste the key exactly as the provider shows it")
    vault.put(provider, secret)
    with LOCK:
        data = load()
        row = data["providers"][provider]
        row.update(masked=mask(secret), saved_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), status="untested", last_error=None)
        save(data)
    return public(provider)


def remove_key(provider):
    vault.delete(provider)
    with LOCK:
        data = load()
        row = data["providers"][provider]
        for key in ("masked", "saved_at", "last_ok", "last_error", "models", "rate_limits"):
            row.pop(key, None)
        row["status"] = "not configured"
        save(data)
    return public(provider)


def update_settings(provider, value: ProviderSettings):
    with LOCK:
        data = load()
        data["providers"][provider]["settings"] = value.model_dump()
        save(data)
    return public(provider)


def update_global(value: Global):
    with LOCK:
        data = load()
        data["global"] = value.model_dump()
        save(data)
    return data["global"]


# ---- usage and budgets ------------------------------------------------------------------------------------------------

@contextlib.contextmanager
def _usage_db():
    USAGE.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(USAGE, timeout=5)
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS usage (at REAL, provider TEXT, model TEXT, purpose TEXT, input_tokens INTEGER, "
                       "output_tokens INTEGER, cost_usd REAL, ok INTEGER, error TEXT)")
            yield db
    finally:
        db.close()


def record(provider, model, purpose, usage=None, cost=None, error=None):
    usage = usage or {}
    with _usage_db() as db:
        db.execute("INSERT INTO usage VALUES (?,?,?,?,?,?,?,?,?)", (time.time(), provider, model, purpose, usage.get("input"),
                   usage.get("output"), cost, 0 if error else 1, (error or "")[:300]))


def usage_summary(provider=None):
    month = time.mktime(time.strptime(time.strftime("%Y-%m-01"), "%Y-%m-%d"))
    with _usage_db() as db:
        rows = db.execute("SELECT provider, COUNT(*), SUM(ok), COALESCE(SUM(input_tokens),0), COALESCE(SUM(output_tokens),0), "
                          "SUM(cost_usd), COUNT(cost_usd) FROM usage WHERE at >= ? AND (? IS NULL OR provider = ?) GROUP BY provider",
                          (month, provider, provider)).fetchall()
    summary = {r[0]: {"requests": r[1], "succeeded": r[2], "input_tokens": r[3], "output_tokens": r[4],
                      "reported_cost_usd": round(r[5], 6) if r[6] else None, "cost_note": "reported by the provider" if r[6] else
                      "this provider's API does not report cost; see its billing page"} for r in rows}
    return summary.get(provider, {"requests": 0, "succeeded": 0, "input_tokens": 0, "output_tokens": 0, "reported_cost_usd": None,
                                  "cost_note": ""}) if provider else summary


def history(limit=100):
    with _usage_db() as db:
        rows = db.execute("SELECT at, provider, model, purpose, input_tokens, output_tokens, cost_usd, ok, error FROM usage "
                          "ORDER BY at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(zip(("at", "provider", "model", "purpose", "input_tokens", "output_tokens", "cost_usd", "ok", "error"), r)) for r in rows]


def check_budget(provider, data):
    budget = data["providers"][provider]["settings"]["budget"]
    used = usage_summary(provider)
    if budget.get("requests") is not None and used["requests"] >= budget["requests"]:
        raise ValueError(f"{CATALOG[provider]['name']} reached your monthly request budget ({budget['requests']})")
    if budget.get("tokens") is not None and used["input_tokens"] + used["output_tokens"] >= budget["tokens"]:
        raise ValueError(f"{CATALOG[provider]['name']} reached your monthly token budget ({budget['tokens']})")


# ---- adapters ---------------------------------------------------------------------------------------------------------

def _headers(provider, key):
    if provider == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}
    if provider == "gemini":
        return {"x-goog-api-key": key}
    if provider == "openrouter":
        return {"Authorization": f"Bearer {key}", "X-Title": "Creative Lab"}
    return {"Authorization": f"Bearer {key}"} if key else {}


def _client():
    return httpx.Client(timeout=httpx.Timeout(60, connect=10), follow_redirects=False)


def _error(response):
    try:
        body = response.json()
        message = body.get("error", {}).get("message") if isinstance(body.get("error"), dict) else body.get("error") or body.get("detail")
    except ValueError:
        message = None
    text = {401: "the key was rejected", 403: "the key has no access to this", 404: "not found", 429: "rate limited by the provider"}
    return f"{response.status_code}: {text.get(response.status_code, 'request failed')}" + (f" ({str(message)[:200]})" if message else "")


def _limits(response):
    return {k: v for k, v in response.headers.items() if re.match(r"(x-ratelimit-|anthropic-ratelimit-|retry-after)", k)}


def _key(provider):
    if CATALOG[provider]["kind"] == "local":
        return None
    key = vault.get(provider)
    if not key and provider != "custom":
        raise ValueError(f"Save a {CATALOG[provider]['auth'].lower()} for {CATALOG[provider]['name']} first")
    return key


def discover(provider):
    """List the models this account can use (the provider's own model list), or Ollama's approved local models."""
    if provider == "ollama":
        import local_providers
        import ollama_inference
        rows = ollama_inference.annotate(local_providers.installed_models("ollama", local_providers.request("ollama", "/api/tags")))
        return sorted(r["name"] for r in rows if r.get("reviewed") and "embedding" not in (r.get("capabilities") or []))
    key = _key(provider)
    with _client() as client:
        if provider == "replicate":
            response = client.get(base_url(provider) + "/account", headers=_headers(provider, key))
            if response.status_code != 200:
                raise ValueError(_error(response))
            return []
        if provider == "huggingface":
            who = client.get("https://huggingface.co/api/whoami-v2", headers=_headers(provider, key))
            if who.status_code != 200:
                raise ValueError(_error(who))
        url = base_url(provider) + "/models" + ("?page_size=1000" if provider == "gemini" else "?limit=1000" if provider == "anthropic" else "")
        response = client.get(url, headers=_headers(provider, key))
        if response.status_code != 200:
            raise ValueError(_error(response))
        body = response.json()
    if provider == "gemini":
        return sorted(m["name"].removeprefix("models/") for m in body.get("models", [])
                      if "generateContent" in m.get("supportedGenerationMethods", []))
    return sorted(str(m.get("id")) for m in body.get("data", []) if m.get("id"))


def test(provider):
    """Test the saved connection by asking the provider for this account's model list."""
    data = load()
    row = data["providers"][provider]
    try:
        models = discover(provider)
    except (ValueError, httpx.HTTPError) as error:
        message = str(error) if isinstance(error, ValueError) else "could not reach the provider"
        with LOCK:
            data = load()
            data["providers"][provider].update(status="failed", last_error=message)
            save(data)
        raise ValueError(f"{CATALOG[provider]['name']}: {message}") from None
    with LOCK:
        data = load()
        row = data["providers"][provider]
        row.update(status="connected", last_ok=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), last_error=None, models=models)
        if not row["settings"].get("default_model") and models:
            row["settings"]["default_model"] = models[0]
        save(data)
    return public(provider)


def allowed(provider, *, media=False, data=None):
    """Raise unless this provider may be used now: cloud needs your permission (and separate permission for media), and
    local-only mode blocks every cloud provider."""
    data = data or load()
    if CATALOG[provider]["kind"] == "local":
        return
    settings = data["providers"][provider]["settings"]
    if data["global"]["local_only"]:
        raise ValueError("Local-only mode is on. Turn it off in AI Providers to use a cloud provider.")
    if not settings["cloud_allowed"]:
        raise ValueError(f"Allow cloud processing for {CATALOG[provider]['name']} in AI Providers first")
    if media and not settings["media_allowed"]:
        raise ValueError(f"Allow sending attachments to {CATALOG[provider]['name']} in AI Providers first")


def chat(provider, messages, *, model="", system="", purpose="chat", project=None, json_mode=False, images=(), schema=None):
    """One reply from the chosen provider. messages: [{"role": "user"|"assistant", "content": str}].
    Returns {"text", "provider", "model", "usage", "cost_usd"}. Never switches provider on its own."""
    data = load()
    if provider not in CATALOG or not CATALOG[provider]["chat"]:
        raise ValueError("Choose a provider that supports chat")
    allowed(provider, media=bool(images), data=data)
    model = model or data["providers"][provider]["settings"].get("default_model", "")
    if provider == "ollama":
        import ollama_inference
        model = model or ollama_inference.settings().writing_model
        prompt = ((system + "\n\n") if system else "") + "\n\n".join(
            ("User: " if m["role"] == "user" else "Assistant: ") + m["content"] for m in messages[-12:])
        result = ollama_inference.chat(model, "planning" if schema else "refinement", prompt[-19000:], images=tuple(images)[:2],
                                       project=project, schema=schema)
        if schema is not None and result.get("structured") is not None:
            result["text"] = json.dumps(result["structured"])
        metrics = result.get("metrics") or {}
        record("ollama", model, purpose, {"input": metrics.get("prompt_tokens"), "output": metrics.get("tokens")})
        return {"text": result["text"], "provider": "ollama", "model": model, "usage": metrics, "cost_usd": 0.0}
    if images:
        raise ValueError("Pictures go to local models only: cloud vision is not wired in Creative Lab")
    if not model:
        raise ValueError(f"Test the {CATALOG[provider]['name']} connection or choose a model first")
    check_budget(provider, data)
    key = _key(provider)
    usage, cost = {}, None
    try:
        with _client() as client:
            if provider == "anthropic":
                body = {"model": model, "max_tokens": 4096, "messages": messages[-40:]}
                if system:
                    body["system"] = system
                response = client.post(base_url(provider) + "/messages", headers=_headers(provider, key), json=body)
                if response.status_code != 200:
                    raise ValueError(_error(response))
                out = response.json()
                text = "".join(part.get("text", "") for part in out.get("content", []) if part.get("type") == "text")
                usage = {"input": out.get("usage", {}).get("input_tokens"), "output": out.get("usage", {}).get("output_tokens")}
            elif provider == "gemini":
                body = {"contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in messages[-40:]]}
                if system:
                    body["systemInstruction"] = {"parts": [{"text": system}]}
                if json_mode:
                    body["generationConfig"] = {"responseMimeType": "application/json"}
                response = client.post(f"{base_url(provider)}/models/{model}:generateContent", headers=_headers(provider, key), json=body)
                if response.status_code != 200:
                    raise ValueError(_error(response))
                out = response.json()
                parts = (out.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts)
                meta = out.get("usageMetadata", {})
                usage = {"input": meta.get("promptTokenCount"), "output": meta.get("candidatesTokenCount")}
            else:  # OpenAI and OpenAI-compatible: OpenRouter, Groq, Hugging Face router, custom
                body = {"model": model, "messages": ([{"role": "system", "content": system}] if system else []) + messages[-40:]}
                if json_mode and provider in ("openai", "groq"):
                    body["response_format"] = {"type": "json_object"}
                if provider == "openrouter":
                    body["usage"] = {"include": True}
                response = client.post(base_url(provider) + "/chat/completions", headers=_headers(provider, key), json=body)
                if response.status_code != 200:
                    raise ValueError(_error(response))
                out = response.json()
                text = ((out.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                u = out.get("usage") or {}
                usage = {"input": u.get("prompt_tokens"), "output": u.get("completion_tokens")}
                cost = u.get("cost") if provider == "openrouter" else None
        limits = _limits(response)
        if limits:
            with LOCK:
                data = load()
                data["providers"][provider]["rate_limits"] = limits
                save(data)
    except httpx.HTTPError:
        record(provider, model, purpose, error="network error")
        raise ValueError(f"Could not reach {CATALOG[provider]['name']}. Check the connection and try again.") from None
    except ValueError as error:
        record(provider, model, purpose, error=str(error))
        raise ValueError(f"{CATALOG[provider]['name']}: {error}") from None
    record(provider, model, purpose, usage, cost)
    return {"text": text, "provider": provider, "model": model, "usage": usage, "cost_usd": cost}


def chat_with_fallback(provider, messages, **kwargs):
    """chat(), then only the fallbacks you configured, in order; local stays local unless you listed a cloud fallback."""
    data = load()
    chain = [provider] + [p for p in data["global"]["fallback"] if p != provider]
    errors = []
    for candidate in chain:
        try:
            result = chat(candidate, messages, **({**kwargs, "model": kwargs.get("model", "")} if candidate == provider else {**kwargs, "model": ""}))
            if candidate != provider:
                result["fallback_from"] = provider
                result["fallback_reason"] = errors[-1]
            return result
        except ValueError as error:
            errors.append(str(error))
    raise ValueError(" / ".join(errors))


# ---- routes -----------------------------------------------------------------------------------------------------------

class Credential(BaseModel):
    model_config = ConfigDict(extra="forbid")
    secret: str = Field(min_length=8, max_length=512)


def use_database(database):
    """Keep settings, usage and saved keys with one Studio database; a test database never touches the real ones."""
    global SETTINGS, USAGE, TARGET
    database = Path(database).resolve()
    SETTINGS, USAGE = database.with_name("providers.json"), database.with_name("provider-usage.sqlite3")
    default = (ROOT / ".local-runtime" / "studio-v8.sqlite3").resolve()
    TARGET = "CreativeLab/provider/" if database == default else \
        "CreativeLab/test-" + hashlib.sha256(str(database).encode()).hexdigest()[:10] + "/provider/"


def register(app, database):
    from fastapi.concurrency import run_in_threadpool
    use_database(database)

    def known(provider):
        if provider not in CATALOG:
            raise ValueError("Unknown provider")
        return provider

    @app.get("/api/providers")
    def providers_overview():
        return overview()

    @app.put("/api/providers/global")
    def providers_global(value: Global):
        return update_global(value)

    @app.put("/api/providers/{provider}/credential")
    def provider_credential(provider: str, value: Credential):
        return store_key(known(provider), value.secret)

    @app.delete("/api/providers/{provider}/credential")
    def provider_remove(provider: str):
        return remove_key(known(provider))

    @app.put("/api/providers/{provider}/settings")
    def provider_settings(provider: str, value: ProviderSettings):
        return update_settings(known(provider), value)

    @app.post("/api/providers/{provider}/test")
    async def provider_test(provider: str):
        return await run_in_threadpool(test, known(provider))

    @app.get("/api/usage")
    def provider_usage():
        return {"month": usage_summary(), "history": history()}
