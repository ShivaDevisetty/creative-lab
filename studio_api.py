"""Local-only Creative Lab Studio HTTP application."""
import asyncio
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_serializer

import brand_kits
import engine_manager
import execution
import local_providers
import motion
import ollama_inference
import studio_doctor
import studio_ollama
import studio_documents
import studio_film
import presenter
import studio_finishing
import studio_orchestrator
import studio_production_api
import studio_production_media
import studio_v101
import auto_broll
import auto_editor
import narration
import auto_styles
import v9_media
import production
import studio
import creative_chat
import creative_tools
import providers as ai_providers
import studio_jobs as render

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "studio-web" / "dist"
MAX_UPLOAD = 256 * 1024 * 1024


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Project(Model):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    title: str = Field(min_length=1, max_length=100)


class Metadata(Model):
    title: str = Field(min_length=1, max_length=100)
    archived: bool = False
    selections: dict[str, str] = Field(default_factory=dict, max_length=12)


class Brief(Model):
    text: str = Field(max_length=50000)


class Clip(Model):
    file: str
    start: float = Field(default=0, ge=0, le=86400)
    duration: float = Field(ge=.2, le=120)
    speed: float = Field(default=1, ge=.5, le=2)
    fade: float = Field(default=0, ge=0, le=1)
    keep_audio: bool = False
    rotate: Literal[0, 90, 180, 270] = 0
    follow: list[tuple[float, float, float]] | None = Field(default=None, max_length=600)  # fill-crop camera path: seconds, x, y
    matte: str | None = Field(default=None, max_length=255)  # presenter matte of this footage, for graphics behind the presenter

    @model_serializer(mode="wrap")
    def omit_unset(self, handler):
        return {k: v for k, v in handler(self).items() if not (k in ("follow", "matte") and v is None)}


class Overlay(Model):
    file: str
    x: int = Field(default=0, ge=0, le=3840)
    y: int = Field(default=0, ge=0, le=3840)
    width: int = Field(default=300, ge=16, le=3840)
    height: int = Field(default=300, ge=16, le=3840)
    offset: float = Field(default=0, ge=0, le=600)
    duration: float = Field(default=1, ge=.2, le=120)
    opacity: float = Field(default=1, ge=0, le=1)
    fit: Literal["cover", "contain"] | None = None
    behind: bool = False  # drawn behind the presenter through the clips' presenter matte
    slide: float = Field(default=0, ge=0, le=2)  # seconds to slide in from the nearer top or bottom edge and back out


class Track(Model):
    file: str
    offset: float = Field(default=0, ge=0, le=600)
    gain: float = Field(default=1, ge=0, le=2)
    bus: Literal["voice", "music", "effects"] = "effects"
    fade_in: float = Field(default=0, ge=0, le=10)
    fade_out: float = Field(default=0, ge=0, le=10)


class Mix(Model):
    """Bus levels in dB, voice clean-up, music ducked under the voice, and one WAV stem per bus."""
    voice_db: float = Field(default=0, ge=-24, le=12)
    music_db: float = Field(default=0, ge=-24, le=12)
    effects_db: float = Field(default=0, ge=-24, le=12)
    clean_voice: bool = False
    duck: Literal["off", "light", "medium", "strong"] = "off"
    stems: bool = False


class CaptionWord(Model):
    start: float = Field(ge=0, le=600)
    end: float = Field(gt=0, le=600)
    text: str = Field(min_length=1, max_length=60)


class Caption(Model):
    start: float = Field(ge=0, le=600)
    end: float = Field(gt=0, le=600)
    text: str = Field(min_length=1, max_length=300)
    words: list[CaptionWord] = Field(default_factory=list, max_length=40)

    @model_serializer(mode="wrap")
    def omit_empty_words(self, handler):
        data = handler(self)
        if not data.get("words"):
            data.pop("words", None)
        return data


class CaptionOptions(Model):
    font: str = Field(default="Arial", pattern=r"^[A-Za-z0-9 ]{1,40}$")
    size: int = Field(default=72, ge=24, le=200)
    color: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    highlight: str = Field(default="#FFD400", pattern=r"^#[0-9A-Fa-f]{6}$")
    outline: str = Field(default="#000000", pattern=r"^#[0-9A-Fa-f]{6}$")
    position: Literal["upper", "middle", "lower"] = "lower"
    margin: int = Field(default=360, ge=0, le=1500)


class ZoomEvent(Model):
    start: float = Field(ge=0, le=600)
    end: float = Field(gt=0, le=600)
    scale: float = Field(default=1.12, ge=1, le=1.3)
    reason: str = Field(default="", max_length=300)
    anchor_x: float | None = Field(default=None, ge=0, le=1)
    anchor_y: float | None = Field(default=None, ge=0, le=1)


class Zoom(Model):
    anchor_x: float = Field(default=.5, ge=0, le=1)
    anchor_y: float = Field(default=.4, ge=0, le=1)
    events: list[ZoomEvent] = Field(default_factory=list, max_length=40)


class Split(Model):
    """Split screen: the presenter band (centred on face_y, 0-1 of the frame) moves into one half; an overlay fills the other."""
    start: float = Field(ge=0, le=600)
    end: float = Field(gt=0, le=600)
    face_y: float = Field(default=.4, ge=0, le=1)
    slide: float = Field(default=0, ge=0, le=2)  # seconds for the presenter band to glide into its half and back
    presenter: Literal["top", "bottom"] = "top"


class Master(Model):
    lufs: float = Field(default=-14, ge=-24, le=-9)
    true_peak: float = Field(default=-1.5, ge=-6, le=-.5)


class Timeline(Model):
    version: Literal[1] = 1
    width: int = Field(default=1080, ge=64, le=3840, multiple_of=2)
    height: int = Field(default=1920, ge=64, le=3840, multiple_of=2)
    fps: int = Field(default=30, ge=12, le=60)
    clips: list[Clip] = Field(default_factory=list, max_length=200)
    audio: list[Track] = Field(default_factory=list, max_length=16)
    captions: list[Caption] = Field(default_factory=list, max_length=2000)
    overlays: list[Overlay] = Field(default_factory=list, max_length=16)
    framing: Literal["fit", "fill"] = "fit"
    look: Literal["neutral", "warm", "cool", "monochrome", "vivid", "soft"] = "neutral"
    caption_style: Literal["plain", "animated", "word"] = "plain"
    caption_options: CaptionOptions | None = None
    grade: auto_editor.Grade | None = None
    zoom: Zoom | None = None
    master: Master | None = None
    mix: Mix | None = None
    splits: list[Split] = Field(default_factory=list, max_length=20)

    @model_serializer(mode="wrap")
    def omit_unused_finishing(self, handler):
        data = handler(self)
        for key in ("grade", "zoom", "master", "mix"):
            if data.get(key) is None:
                data.pop(key, None)
        return data


class Job(Model):
    operation: Literal["timeline", "motion", "logo", "social", "master", "grade", "contact",
                       "image-resize", "video-convert", "video-trim", "gif", "audio-extract",
                       "range-preview", "reference-analysis", "audio-trim", "subtitle", "sound-cues", "workflow",
                       "graphic", "storyboard", "chart", "project-bundle", "transcribe", "local-image"]
    output: str
    source: str = ""
    title: str = Field(default="", max_length=120)
    subtitle: str = Field(default="", max_length=240)
    style: str = "hologram"
    values: list[float] = Field(default_factory=list, max_length=10)
    preset: str = "instagram-portrait"
    width: int = Field(default=1080, ge=2, le=4096, multiple_of=2)
    height: int = Field(default=1920, ge=2, le=4096, multiple_of=2)
    start: float = Field(default=0, ge=0, le=86400)
    seconds: int = Field(default=3, ge=1, le=3600)
    audio_length: float | None = Field(default=None, ge=.1, le=120)
    count: int = Field(default=9, ge=1, le=36)
    preview_start_frame: int = Field(default=0, ge=0, le=36000)
    preview_end_frame: int = Field(default=0, ge=0, le=36000)
    gain: float = Field(default=1, ge=0, le=2)
    language: str = Field(default="auto", pattern=r"^(auto|[a-z]{2,3})$")
    text: str = Field(default="", max_length=20000)
    aspect: Literal["1:1", "16:9", "9:16"] = "1:1"


class Preferences(Model):
    theme: Literal["light", "dark", "system"] = "dark"
    collapsed: bool = False
    project: str = Field(default="", max_length=64)
    palette: Literal["creative-lab", "telegram-blue", "ocean", "graphite", "emerald", "midnight", "copper", "rose",
                     "monochrome", "classic-purple"] = "creative-lab"
    custom_accent: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    density: Literal["comfortable", "compact"] = "comfortable"
    reduce_motion: bool = False
    render_notifications: bool = True
    editor_autosave: bool = False
    inspector_width: int = Field(default=280, ge=220, le=420)
    hidden_groups: list[str] = Field(default_factory=list, max_length=6)
    favorite_tools: list[str] = Field(default_factory=list, max_length=24)
    favorite_prompts: list[str] = Field(default_factory=list, max_length=24)
    recent_tools: list[str] = Field(default_factory=list, max_length=5)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def local_project(slug):
    path = studio.existing(slug)
    if path.resolve() != path:
        raise ValueError("Invalid workspace")
    return path


def safe_file(slug, folder, name):
    if folder not in {"source", "exports"}:
        raise ValueError("Unknown media collection")
    return render.file_path(slug, folder, name)


def file_list(slug, folder):
    base = studio.directory(local_project(slug), folder)
    if base.resolve() != base:
        raise ValueError("Invalid workspace folder")
    results = []
    for path in sorted(base.iterdir()):
        try:
            if safe_file(slug, folder, path.name).is_file():
                info = path.stat()
                results.append({"name": path.name, "bytes": info.st_size, "modified": info.st_mtime})
        except ValueError:
            continue
    return results


def check_media(path):
    with path.open("rb") as file:
        head = file.read(32)
    signatures = {
        ".png": head.startswith(b"\x89PNG\r\n\x1a\n"), ".jpg": head.startswith(b"\xff\xd8\xff"),
        ".jpeg": head.startswith(b"\xff\xd8\xff"), ".gif": head.startswith((b"GIF87a", b"GIF89a")),
        ".webp": head.startswith(b"RIFF") and head[8:12] == b"WEBP",
        ".wav": head.startswith(b"RIFF") and head[8:12] == b"WAVE",
        ".flac": head.startswith(b"fLaC"), ".mp3": head.startswith(b"ID3") or
        (len(head) > 1 and head[0] == 255 and head[1] & 224 == 224),
        ".mp4": head[4:8] == b"ftyp", ".m4a": head[4:8] == b"ftyp",
        ".mov": head[4:8] in {b"ftyp", b"moov", b"mdat", b"wide"},
        ".mkv": head.startswith(b"\x1aE\xdf\xa3"), ".webm": head.startswith(b"\x1aE\xdf\xa3"),
    }
    if not signatures.get(path.suffix.lower()):
        raise ValueError("File contents do not match a supported media format")
    return path


def project_file(slug, name):
    path = production.local_file(local_project(slug), name)
    if path.resolve() != path:
        raise ValueError("Invalid project file")
    return path


def write_text(path, text):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            file.write(text)
            file.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


@lru_cache(maxsize=1)
def catalog():
    return {
        "styles": read_json(ROOT / "resources/styles.json"),
        "logos": read_json(ROOT / "resources/logo-styles.json"),
        "fonts": read_json(ROOT / "resources/fonts.json"),
        "icons": [entry for entry in read_json(ROOT / "resources/catalog.json")["entries"]
                  if "icon" in str(entry.get("category", "")).lower()],
        "templates": [{"id": p.relative_to(ROOT / "templates/recipes").as_posix(), "recipe": read_json(p)}
                      for p in sorted((ROOT / "templates/recipes").glob("*/*.json"))],
        "motion": list(motion.STYLES.values()),
        "prompts": (ROOT / "prompt-library/original-briefs.md").read_text(encoding="utf-8"),
        "references": read_json(ROOT / "prompt-library/references.json"),
        "engines": engine_manager.ENTRIES,
        "presets": studio.PRESETS,
    }


def verify_timeline(slug, timeline, ready=False):
    length = sum(clip.duration for clip in timeline.clips)
    if length > 600 or (ready and not timeline.clips):
        raise ValueError("Render needs 1–200 clips and a total duration of at most 600 seconds")
    for overlay in timeline.overlays:
        if (overlay.x + overlay.width > timeline.width or overlay.y + overlay.height > timeline.height
                or (ready and overlay.offset + overlay.duration > length + .001)):
            raise ValueError("Overlay lies outside the composition dimensions or duration")
    for row in [*timeline.clips, *timeline.audio, *timeline.overlays]:
        check_media(safe_file(slug, "source", row.file))
    for clip in timeline.clips:
        if clip.matte:
            check_media(safe_file(slug, "source", clip.matte))
    if any(overlay.behind for overlay in timeline.overlays) and not any(clip.matte for clip in timeline.clips):
        raise ValueError("Graphics behind the presenter need a presenter matte on the clips")
    previous = 0
    if ready and any(track.offset > length for track in timeline.audio):
        raise ValueError("Audio offset exceeds timeline duration")
    for caption in timeline.captions:
        if caption.start < previous or caption.end <= caption.start or (ready and caption.end > length):
            raise ValueError("Caption times must be ordered, non-overlapping and within the render duration")
        previous = caption.end


def create_app(database=None):
    token = secrets.token_urlsafe(32)
    interactive_media = threading.BoundedSemaphore(1)

    @asynccontextmanager
    async def lifespan(app):
        path = Path(database or ROOT / ".local-runtime" / "studio-v8.sqlite3")
        path.parent.mkdir(parents=True, exist_ok=True)
        with render.exclusive_worker(path):
            queue = render.Queue(path)
            app.state.queue = queue
            queue.start()
            try:
                yield
            finally:
                queue.close()

    app = FastAPI(title="Creative Lab Studio", lifespan=lifespan, docs_url=None,
                  redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def local_only(request, call_next):
        host = request.headers.get("host", "")
        try:
            valid_host = urlsplit("//" + host).hostname in {"127.0.0.1", "localhost", "::1"}
            parsed_host = urlsplit("//" + host)
            valid_host = valid_host and not any((parsed_host.username, parsed_host.password, parsed_host.path,
                                                 parsed_host.query, parsed_host.fragment))
        except ValueError:
            valid_host = False
        origin = request.headers.get("origin")
        if (not valid_host or (origin and origin != f"{request.url.scheme}://{host}")
                or request.headers.get("sec-fetch-site", "none") not in {"same-origin", "none"}):
            return JSONResponse({"detail": "Use the local Studio origin"}, status_code=403)
        path = request.url.path
        if path.startswith("/api/") and not secrets.compare_digest(request.cookies.get("studio_session", ""), token):
            return JSONResponse({"detail": "Reload the Studio to start a local session"}, status_code=403)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if request.headers.get("x-studio-request") != "1":
                return JSONResponse({"detail": "Missing Studio request header"}, status_code=403)
            try:
                size = int(request.headers.get("content-length", "0" if request.method == "DELETE" else "-1"))
            except ValueError:
                size = -1
            limit = MAX_UPLOAD + 1024 * 1024 if path.endswith("/assets") else 2 * 1024 * 1024
            if not 0 <= size <= limit or request.headers.get("transfer-encoding"):
                return JSONResponse({"detail": "Request size exceeds limit or is missing"}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def queue():
        return app.state.queue

    @app.exception_handler(ValueError)
    @app.exception_handler(OSError)
    @app.exception_handler(subprocess.SubprocessError)
    async def bad_request(_, error):
        return JSONResponse({"detail": str(error)[-3000:]}, status_code=400)

    @app.get("/")
    def home():
        if not (DIST / "index.html").is_file():
            response = JSONResponse({"detail": "Build the frontend with npm run build in studio-web"}, status_code=503)
        else:
            response = FileResponse(DIST / "index.html", headers={"Cache-Control": "no-store"})
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; style-src-attr 'unsafe-inline'; "
            "img-src 'self' data: blob:; media-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        response.set_cookie("studio_session", token, httponly=True, samesite="strict")
        return response

    @lru_cache(maxsize=1)
    def catalog_bytes():
        return json.dumps(catalog(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    @app.get("/api/catalog")
    def get_catalog():
        return Response(catalog_bytes(), media_type="application/json")

    @app.get("/api/motion-previews/{style}")
    def motion_preview(style: str):
        if style not in motion.STYLES:
            raise HTTPException(404, "Unknown motion style")
        return Response(motion.svg(style, "", values=(12, 24, 36)), media_type="image/svg+xml",
                        headers={"Content-Security-Policy": "sandbox; default-src 'none'"})

    @app.get("/api/operations")
    def operations():
        available = {tool: bool(shutil.which(tool)) for tool in ("ffmpeg", "ffprobe")}
        available["whisper-cli"] = bool(shutil.which("whisper-cli"))
        result = {}
        for name in sorted(set(render.SUFFIXES) - {"svg-raster"}):
            deps = list(render.TOOLS.get(name, ()))
            ready = all(available[tool] for tool in deps)
            if name == "motion":
                ready = ready and bool(motion.motion_backend())
                deps.append("an SVG decoder or installed Studio frontend dependencies")
            if name in render.MODEL_ENV:
                try:
                    render.configured_model(name)
                except ValueError:
                    ready = False
                deps.append(render.MODEL_ENV[name] + " and an approved model")
            if name == "local-image":
                try:
                    local_providers.image_model()
                except ValueError:
                    ready = False
                deps.append("a reviewed Open-Higgsfield image model and explicit local inference")
            result[name] = {"available": ready, "requires": deps}
        return result

    @lru_cache(maxsize=1)
    def engine_snapshot(window):
        return {**engine_manager.doctor(), "operations": operations(),
                "optional": {name: bool(shutil.which(name)) for name in ("whisper-cli", "blender", "inkscape")}}

    @app.get("/api/engines")
    def engines(refresh: bool = False):
        if refresh:
            engine_snapshot.cache_clear()
        return engine_snapshot(int(time.monotonic() // 30))

    @app.get("/api/projects")
    def projects():
        with queue().db() as db:
            saved = {row["slug"]: dict(row) for row in db.execute("SELECT * FROM projects")}
        items = []
        base = studio.ROOT / "projects"
        if not base.exists():
            return items
        if base.resolve() != base:
            raise ValueError("Invalid projects directory")
        for path in sorted(base.iterdir()):
            try:
                local_project(path.name)
            except ValueError:
                continue
            record = saved.get(path.name, {"slug": path.name, "title": path.name, "selections": "{}", "archived": 0})
            activity = [path.stat().st_mtime]
            for name in ("brief.md", "timeline-v8.json", "graphic-v9.json", "source", "exports"):
                entry = path / name
                if entry.exists() and entry.resolve() == entry:
                    activity.append(entry.stat().st_mtime)
            items.append({**record, "selections": json.loads(record["selections"]), "modified": max(activity)})
        return items

    @app.post("/api/projects", status_code=201)
    def create_project(data: Project):
        studio.new(data.slug)
        with queue().db() as db:
            db.execute("INSERT INTO projects(slug,title) VALUES(?,?) ON CONFLICT(slug) DO UPDATE SET title=excluded.title, archived=0, selections='{}'",
                       (data.slug, data.title))
        return data

    @app.put("/api/projects/{slug}")
    def update_project(slug: str, data: Metadata):
        local_project(slug)
        with queue().db() as db:
            db.execute("""INSERT INTO projects VALUES (?,?,?,?)
                          ON CONFLICT(slug) DO UPDATE SET title=excluded.title,
                          selections=excluded.selections, archived=excluded.archived""",
                       (slug, data.title, json.dumps(data.selections), data.archived))
        return data

    @app.get("/api/projects/{slug}/brief")
    def brief(slug: str):
        return {"text": project_file(slug, "brief.md").read_text(encoding="utf-8")}

    @app.put("/api/projects/{slug}/brief")
    def save_brief(slug: str, data: Brief):
        write_text(project_file(slug, "brief.md"), data.text)
        return data

    @app.get("/api/projects/{slug}/assets")
    def assets(slug: str):
        return file_list(slug, "source")

    @app.post("/api/projects/{slug}/assets", status_code=201)
    def import_asset(slug: str, file: UploadFile):
        name = file.filename or ""
        target = safe_file(slug, "source", name)
        if target.suffix.lower() not in render.MEDIA or not file.size or file.size > MAX_UPLOAD:
            raise ValueError("Choose a supported image, video or audio file up to 256 MiB")
        digest = hashlib.sha256()
        with tempfile.TemporaryDirectory(dir=target.parent) as directory:
            temporary = Path(directory) / name
            with temporary.open("xb") as handle:
                for chunk in iter(lambda: file.file.read(1024 * 1024), b""):
                    handle.write(chunk)
                    digest.update(chunk)
            check_media(temporary)
            os.link(temporary, target)
        return {"name": name, "bytes": file.size, "sha256": digest.hexdigest()}

    @app.delete("/api/projects/{slug}/assets/{name}")
    def remove_asset(slug: str, name: str):
        with queue().lock:
            if queue().has_active(slug):
                raise ValueError("Wait for active project renders before removing assets")
            manifest = timeline(slug)
            if any(row.file == name for row in [*manifest.clips, *manifest.audio, *manifest.overlays]):
                raise ValueError("Remove the asset from the saved timeline first")
            if any(name in document_inputs(kind, document(slug, kind)) for kind in studio_documents.DOCUMENTS):
                raise ValueError("Remove the asset from saved Studio documents first")
            draft = studio_orchestrator.Requirement.model_validate(studio_orchestrator.state(slug)["draft"])
            if name in [*draft.footage, *draft.references, draft.overlay, draft.soundtrack]:
                raise ValueError("Remove the asset from the current production requirement first")
            film = studio_film.Film.model_validate(studio_film.state(slug)["film"])
            if name in studio_film.assets(film):
                raise ValueError("Remove the asset from the saved film first")
            safe_file(slug, "source", name).unlink()
        return {"removed": name}

    @app.get("/api/projects/{slug}/timeline")
    def timeline(slug: str):
        path = project_file(slug, "timeline-v8.json")
        return Timeline.model_validate(read_json(path)) if path.exists() else Timeline()

    @app.post("/api/projects/{slug}/timeline/check")
    def check_timeline(slug: str, data: Timeline):
        local_project(slug)
        return data

    @app.put("/api/projects/{slug}/timeline")
    def save_timeline(slug: str, data: Timeline):
        with queue().lock:
            verify_timeline(slug, data)
            production.save(project_file(slug, "timeline-v8.json"), data.model_dump())
        return data

    @app.get("/api/projects/{slug}/exports")
    def exports(slug: str):
        return file_list(slug, "exports")

    @app.post("/api/projects/{slug}/exports/{name}/use", status_code=201)
    def use_export(slug: str, name: str):
        source = check_media(safe_file(slug, "exports", name))
        target = safe_file(slug, "source", name)
        if source.stat().st_size > MAX_UPLOAD:
            raise ValueError("Export exceeds the source media size limit")
        with tempfile.TemporaryDirectory(dir=target.parent) as folder:
            staged = Path(folder) / target.name
            shutil.copyfile(source, staged)
            os.link(staged, target)
        return {"name": name, "bytes": target.stat().st_size}

    @app.get("/api/projects/{slug}/files/{folder}/{name}")
    def download(slug: str, folder: Literal["source", "exports"], name: str, download: bool = False):
        path = safe_file(slug, folder, name)
        if not path.is_file():
            raise HTTPException(404, "File not found")
        inline = path.suffix.lower() in render.MEDIA | {".svg"}
        return FileResponse(path, filename=name, content_disposition_type="attachment" if download or not inline else "inline",
                            media_type=None if inline else "application/octet-stream",
                            headers={"Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'"})

    @app.post("/api/projects/{slug}/validate")
    def validate(slug: str):
        with queue().lock:
            if queue().has_active(slug):
                raise ValueError("Wait for active renders before validation")
            files = [safe_file(slug, "exports", item["name"]) for item in file_list(slug, "exports")]
        return studio.validate(slug, files=files)

    @app.get("/api/projects/{slug}/records")
    def records(slug: str):
        folder = local_project(slug) / "production"
        if not folder.exists():
            return []
        if folder.resolve() != folder:
            raise ValueError("Invalid records directory")
        return [{"name": p.name, "record": read_json(p)} for p in sorted(folder.glob("*.json"))
                if p.resolve() == p and p.name.startswith(("model-", "approval-", "engine-approval-"))]

    @app.get("/api/projects/{slug}/cli-jobs")
    def legacy_jobs(slug: str):
        folder = local_project(slug) / "production"
        if folder.resolve() != folder:
            raise ValueError("Invalid production directory")
        return production.read(folder / "jobs.json", [])

    @app.get("/api/doctor")
    def doctor():
        return studio_doctor.doctor()

    @app.get("/api/providers/{provider}")
    def providers(provider: Literal["ollama", "llama", "comfyui", "open-higgsfield"]):
        return local_providers.status(provider)

    def document_path(slug, kind):
        if kind not in studio_documents.DOCUMENTS:
            raise ValueError("Unsupported document type")
        return project_file(slug, kind + "-v9.json")

    @app.get("/api/projects/{slug}/documents/{kind}")
    def document(slug: str, kind: str):
        path = document_path(slug, kind)
        model = studio_documents.DOCUMENTS[kind]
        return model.model_validate(read_json(path)) if path.exists() else model()

    def document_inputs(kind, content):
        if kind == "graphic":
            return [layer.file for layer in content.layers if layer.kind == "image"]
        if kind == "storyboard":
            return [scene.image for scene in content.scenes if scene.image]
        if kind == "workflow":
            return [node.config["file"] for node in content.nodes if node.operation != "text"]
        return []

    @app.put("/api/projects/{slug}/documents/{kind}")
    def save_document(slug: str, kind: str, data: dict):
        path = document_path(slug, kind)
        model = studio_documents.DOCUMENTS[kind].model_validate(data)
        with queue().lock:
            for name in document_inputs(kind, model):
                check_media(safe_file(slug, "source", name))
            production.save(path, model.model_dump())
        return model

    @app.post("/api/projects/{slug}/visual-preview/{kind}")
    def visual_preview(slug: str, kind: str, data: dict):
        local_project(slug)
        if kind not in studio_documents.VISUALS:
            raise ValueError("Unsupported visual preview")
        return Response(studio_documents.visual(slug, kind, data), media_type="image/svg+xml",
                        headers={"Content-Security-Policy": "sandbox; default-src 'none'; img-src data:"})

    @app.get("/api/projects/{slug}/asset-info/{name}")
    def asset_info(slug: str, name: str):
        source = check_media(safe_file(slug, "source", name))
        if not interactive_media.acquire(blocking=False):
            raise HTTPException(429, "Another interactive media operation is in progress")
        try:
            metadata = execution.probe(source)
            info = metadata.get("format", {})
            streams = [{key: stream[key] for key in ("codec_type", "codec_name", "width", "height", "sample_rate")
                        if key in stream} for stream in metadata.get("streams", [])]
            digest = production.digest(source)
            size = source.stat().st_size
            duplicates = []
            matched = 0
            for candidate in source.parent.iterdir():
                if candidate.name == name or candidate.is_symlink() or not candidate.is_file():
                    continue
                if candidate.resolve() != candidate or candidate.stat().st_size != size:
                    continue
                matched += 1
                if matched * size > 512 * 1024**2 or matched > 20:
                    break
                if production.digest(candidate) == digest:
                    duplicates.append(candidate.name)
            refs = [kind for kind in studio_documents.DOCUMENTS if name in document_inputs(kind, document(slug, kind))]
            manifest = timeline(slug)
            if any(row.file == name for row in [*manifest.clips, *manifest.audio, *manifest.overlays]):
                refs.append("timeline")
            return {"bytes": size, "sha256": digest, "duration": info.get("duration"), "streams": streams,
                    "duplicates": duplicates, "duplicate_scan_limited": matched > 20 or matched * size > 512 * 1024**2,
                    "documents": refs}
        finally:
            interactive_media.release()

    @app.get("/api/projects/{slug}/waveform/{name}")
    def get_waveform(slug: str, name: str, start: float = 0, duration: float = 30):
        source = check_media(safe_file(slug, "source", name))
        if not interactive_media.acquire(blocking=False):
            raise HTTPException(429, "Another interactive media operation is in progress")
        try:
            return v9_media.waveform(source, start, duration)
        finally:
            interactive_media.release()

    @app.get("/api/projects/{slug}/captions/{name}")
    def captions(slug: str, name: str):
        path = safe_file(slug, "exports", name)
        if path.suffix.lower() not in {".srt", ".vtt"} or not path.is_file() or path.stat().st_size > 1024 * 1024:
            raise ValueError("Choose an exported SRT or VTT file under 1 MiB")
        rows = v9_media.parse_captions(path.read_text(encoding="utf-8-sig"))
        return {"captions": [Caption.model_validate(row) for row in rows]}

    @app.get("/api/projects/{slug}/style")
    def style(slug: str):
        path = project_file(slug, "STYLE.md")
        return {"text": path.read_text(encoding="utf-8") if path.exists() else ""}

    @app.put("/api/projects/{slug}/style")
    def save_style(slug: str, data: Brief):
        with queue().lock:
            path = project_file(slug, "STYLE.md")
            if path.exists() and path.read_text(encoding="utf-8") != data.text:
                revisions = project_file(slug, "style-revisions-v9.json")
                history = read_json(revisions) if revisions.exists() else []
                production.save(revisions, [*history[-9:], {"at": time.time(), "text": path.read_text(encoding="utf-8")}])
            write_text(path, data.text)
        return data

    @app.get("/api/projects/{slug}/style-revisions")
    def style_revisions(slug: str):
        path = project_file(slug, "style-revisions-v9.json")
        return read_json(path) if path.exists() else []

    @app.get("/api/projects/{slug}/editing-styles")
    def editing_styles(slug: str):
        path = project_file(slug, "editing-styles-v9.json")
        return read_json(path) if path.exists() else []

    @app.post("/api/projects/{slug}/editing-styles", status_code=201)
    def import_style(slug: str, file: UploadFile):
        item = studio_documents.read_style(file.file.read(256 * 1024 + 1))
        with queue().lock:
            items = editing_styles(slug)
            if len(items) >= 20 or item["name"] in {old["name"] for old in items}:
                raise ValueError("Style name already exists or project style limit reached")
            production.save(project_file(slug, "editing-styles-v9.json"), [*items, item])
        return item

    class StyleToggle(Model):
        enabled: bool

    @app.put("/api/projects/{slug}/editing-styles/{name}")
    def toggle_style(slug: str, name: str, data: StyleToggle):
        with queue().lock:
            items = editing_styles(slug)
            selected = next((item for item in items if item["name"] == name), None)
            if selected is None:
                raise HTTPException(404, "Editing style not found")
            selected["enabled"] = data.enabled
            production.save(project_file(slug, "editing-styles-v9.json"), items)
        return selected

    @app.delete("/api/projects/{slug}/editing-styles/{name}")
    def delete_style(slug: str, name: str):
        with queue().lock:
            latest = editing_styles(slug)
            items = [item for item in latest if item["name"] != name]
            if len(items) == len(latest):
                raise HTTPException(404, "Editing style not found")
            production.save(project_file(slug, "editing-styles-v9.json"), items)
        return {"removed": name}

    @app.get("/api/jobs")
    def jobs():
        return [{**job, "spec": {"operation": job["spec"]["operation"]}} for job in queue().list()]

    @app.get("/api/jobs/events")
    async def events(request: Request):
        async def stream():
            previous = -1
            last_sent = time.monotonic()
            while not await request.is_disconnected():
                revision = queue().revision
                if revision != previous:
                    data = json.dumps(await asyncio.to_thread(jobs), separators=(",", ":"))
                    yield f"data: {data}\n\n"
                    previous = revision
                    last_sent = time.monotonic()
                elif time.monotonic() - last_sent >= 15:
                    yield ": keepalive\n\n"
                    last_sent = time.monotonic()
                await asyncio.sleep(.35)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})

    def submit(slug, data, stored_manifest=None, stored_document=None):
        local_project(slug)
        operation = data.operation
        document_kind = "cues" if operation == "sound-cues" else operation
        params = data.model_dump(exclude={"operation", "output"})
        if Path(production.filename(data.output)).suffix.lower() not in render.SUFFIXES[operation]:
            raise ValueError("Output extension must be " + ", ".join(sorted(render.SUFFIXES[operation])))
        missing = [tool for tool in render.TOOLS.get(operation, ()) if not shutil.which(tool)]
        if missing:
            raise ValueError("Install required tools and restart Studio: " + ", ".join(missing))
        verify = None
        if operation in {"timeline", "range-preview", "subtitle"}:
            manifest = Timeline.model_validate(stored_manifest) if stored_manifest is not None else timeline(slug)
            params["timeline"] = manifest.model_dump()

            def verify():
                verify_timeline(slug, manifest, ready=True)
                if operation == "subtitle" and not manifest.captions:
                    raise ValueError("Add captions before exporting a subtitle file")
                frames = int(sum(clip.duration for clip in manifest.clips) * manifest.fps + 1e-7)
                if operation == "range-preview" and not 0 <= data.preview_start_frame < data.preview_end_frame <= frames:
                    raise ValueError(f"Preview frames must lie within the {frames}-frame composition")
        elif document_kind in studio_documents.DOCUMENTS:
            model = studio_documents.DOCUMENTS[document_kind]
            content = model.model_validate(stored_document) if stored_document is not None else document(slug, document_kind)
            params["document"] = content.model_dump()
            if operation == "workflow":
                if not content.nodes:
                    raise ValueError("Add a workflow node before running the graph")
                if any(node.operation == "text" and node.config["provider"] == "ollama" for node in content.nodes):
                    params["ollama"] = ollama_inference.settings().model_dump()
            if operation in studio_documents.VISUALS and not data.output.lower().endswith(".svg") and not shutil.which("node"):
                raise ValueError("Raster graphics require Node.js and the bundled SVG rasterizer")

            def verify():
                for name in document_inputs(document_kind, content):
                    check_media(safe_file(slug, "source", name))
        elif operation == "project-bundle":
            pass
        elif operation == "local-image":
            local_providers.image_model()
            if not 1 <= len(data.text.strip()) <= 4000:
                raise ValueError("Enter a local image prompt of at most 4,000 characters")
        elif operation == "transcribe":
            render.configured_model(operation)

            def verify():
                check_media(safe_file(slug, "source", data.source))
        elif operation == "motion":
            if data.style not in motion.STYLES or data.seconds > 30:
                raise ValueError("Choose a bundled style and a duration of 1–30 seconds")
            if not motion.motion_backend():
                raise ValueError("Install Studio frontend dependencies or use FFmpeg with an SVG decoder")
            motion.svg(data.style, data.title, values=data.values)
        elif operation in {"logo", "social"}:
            if not data.title.strip() or (operation == "logo" and len(data.title) > 40):
                raise ValueError("Enter a title of 1–40 characters for logos or up to 120 for social cards")
            if data.preset not in studio.PRESETS:
                raise ValueError("Unknown platform preset")
        else:
            def verify():
                check_media(safe_file(slug, "source", data.source))
        return queue().submit(slug, {"operation": operation, "output": data.output, "params": params}, verify=verify)

    @app.post("/api/projects/{slug}/jobs", status_code=201)
    def start_job(slug: str, data: Job):
        return submit(slug, data)

    @app.post("/api/jobs/{job}/cancel")
    def cancel_job(job: str):
        return queue().cancel(job)

    @app.post("/api/jobs/{job}/retry", status_code=201)
    def retry_job(job: str):
        old = queue().get(job)
        if old["status"] not in {"failed", "cancelled"}:
            raise ValueError("Only failed or cancelled jobs can be retried")
        if old["spec"]["operation"] in studio_finishing.OPERATIONS | presenter.OPERATIONS - {"auto-matte"}:
            project, params = old["project"], old["spec"]["params"]

            def verify():
                if old["spec"]["operation"] == "film-v101" and studio_film.state(project)["revision"] != params["revision"]:
                    raise ValueError("The saved film changed. Start a render from the current revision.")
                studio_finishing.verify_sources(project, params["sources"])

            return queue().submit(project, old["spec"], verify=verify)
        if old["spec"]["operation"] == "auto-analyze":
            source = old["spec"]["params"]["source"]
            return queue().submit(old["project"], old["spec"], verify=lambda: execution.src(old["project"], source))
        if old["spec"]["operation"] in {"auto-motion", "auto-snapshots", "capture-screenshot"}:
            return queue().submit(old["project"], old["spec"])
        if old["spec"]["operation"] in {"auto-track", "auto-matte"}:
            source = old["spec"]["params"]["source"]
            return queue().submit(old["project"], old["spec"], verify=lambda: execution.src(old["project"], source))
        if old["spec"]["operation"] == "style-measure":
            names = old["spec"]["params"]["references"]
            return queue().submit(old["project"], old["spec"], verify=lambda: [execution.src(old["project"], n) for n in names])
        if old["spec"]["operation"] == "acquire-reference":
            return queue().submit(old["project"], old["spec"])
        if old["spec"]["operation"] in {"production-v10", "reference-v10"}:
            project = old["project"]
            params = old["spec"]["params"]

            def verify():
                if studio_orchestrator.state(project)["revision"] != params["revision"]:
                    raise ValueError("The original requirement is stale. Generate a fresh preview.")
                studio_production_media.verify_snapshot(project, params.get("snapshot", params)["sources"])
            return queue().submit(project, old["spec"], verify=verify)
        params = dict(old["spec"]["params"])
        manifest = params.pop("timeline", None)
        content = params.pop("document", None)
        return submit(old["project"], Job(operation=old["spec"]["operation"], output=old["output"], **params), manifest, content)

    @app.get("/api/preferences", response_model=Preferences, response_model_exclude_unset=True)
    def preferences():
        with queue().db() as db:
            row = db.execute("SELECT data FROM preferences WHERE id=1").fetchone()
        return Preferences.model_validate_json(row[0]) if row else Preferences()

    @app.put("/api/preferences", response_model=Preferences, response_model_exclude_unset=True)
    def save_preferences(data: Preferences):
        with queue().lock, queue().db() as db:
            row = db.execute("SELECT data FROM preferences WHERE id=1").fetchone()
            saved = json.loads(row[0]) if row else {}
            current = Preferences.model_validate({**saved, **data.model_dump(exclude_unset=True)})
            db.execute("INSERT INTO preferences VALUES(1,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                       (current.model_dump_json(exclude_unset=True),))
        return current

    @app.get("/api/production-prompts")
    def production_prompts():
        return read_json(ROOT / "prompt-library" / "production-v10.json")

    @app.get("/api/integrations-v10")
    def integrations_v10():
        return read_json(ROOT / "integrations" / "v10-registry.json")

    def load_production_timeline(slug, snapshot):
        data = Timeline.model_validate(snapshot["timeline"])
        with queue().lock:
            studio_orchestrator.current(slug, snapshot["revision"])
            studio_production_media.verify_snapshot(slug, snapshot["sources"])
            verify_timeline(slug, data)
            current = project_file(slug, "timeline-v8.json")
            if current.exists():
                inherited = read_json(current)
                archive = production.state(slug) / ("timeline-before-v10-" + uuid.uuid4().hex + ".json")
                production.save(archive, inherited)
            production.save(current, data.model_dump())

    studio_ollama.register(app, local_project)
    studio_production_api.register(app, queue, local_project, load_production_timeline)
    studio_v101.register(app, queue, local_project)

    def apply_auto_timeline(slug, data):
        manifest = Timeline.model_validate(data)
        with queue().lock:
            verify_timeline(slug, manifest, ready=True)
            current = project_file(slug, "timeline-v8.json")
            if current.exists():
                production.save(production.state(slug) / ("timeline-before-auto-" + uuid.uuid4().hex + ".json"),
                                read_json(current))
            production.save(current, manifest.model_dump())
        return manifest

    def submit_auto_timeline(slug, output, data, frames):
        job = Job(operation="range-preview" if frames else "timeline", output=output,
                  preview_start_frame=frames[0] if frames else 0, preview_end_frame=frames[1] if frames else 0)
        return submit(slug, job, Timeline.model_validate(data).model_dump())

    auto_editor.register(app, queue, local_project, apply_auto_timeline, submit_auto_timeline)
    auto_styles.register(app, queue, local_project)
    auto_broll.register(app, queue, local_project)
    ai_providers.register(app, database or ROOT / ".local-runtime" / "studio-v8.sqlite3")
    creative_tools.register(app, queue)
    brand_kits.register(app, database or ROOT / ".local-runtime" / "studio-v8.sqlite3")
    creative_chat.register(app, queue, database or ROOT / ".local-runtime" / "studio-v8.sqlite3")
    narration.register(app, queue, local_project, apply_auto_timeline)
    if (DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="frontend")
    if (DIST / "brand").is_dir():
        app.mount("/brand", StaticFiles(directory=DIST / "brand"), name="brand")
    return app


def serve():
    import uvicorn

    if not (DIST / "index.html").is_file():
        raise ValueError("Build Studio first: cd studio-web, npm ci, npm run build")
    uvicorn.run(create_app(), host="127.0.0.1", port=8765, proxy_headers=False)


if __name__ == "__main__":
    serve()
