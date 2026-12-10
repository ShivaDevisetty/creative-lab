"""Local-only Creative Lab Studio HTTP application."""
import asyncio
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

import engine_manager
import motion
import production
import studio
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


class Track(Model):
    file: str
    offset: float = Field(default=0, ge=0, le=600)
    gain: float = Field(default=1, ge=0, le=2)


class Caption(Model):
    start: float = Field(ge=0, le=600)
    end: float = Field(gt=0, le=600)
    text: str = Field(min_length=1, max_length=300)


class Timeline(Model):
    width: int = Field(default=1080, ge=64, le=3840, multiple_of=2)
    height: int = Field(default=1920, ge=64, le=3840, multiple_of=2)
    fps: int = Field(default=30, ge=12, le=60)
    clips: list[Clip] = Field(default_factory=list, max_length=50)
    audio: list[Track] = Field(default_factory=list, max_length=16)
    captions: list[Caption] = Field(default_factory=list, max_length=2000)


class Job(Model):
    operation: Literal["timeline", "motion", "logo", "social", "master", "grade", "contact",
                       "image-resize", "video-convert", "video-trim", "gif", "audio-extract"]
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
    count: int = Field(default=9, ge=1, le=36)


class Preferences(Model):
    theme: Literal["light", "dark", "system"] = "system"
    collapsed: bool = False
    project: str = Field(default="", max_length=64)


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
                results.append({"name": path.name, "bytes": path.stat().st_size})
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
        raise ValueError("Render needs 1–50 clips and a total duration of at most 600 seconds")
    for row in [*timeline.clips, *timeline.audio]:
        check_media(safe_file(slug, "source", row.file))
    previous = 0
    if ready and any(track.offset > length for track in timeline.audio):
        raise ValueError("Audio offset exceeds timeline duration")
    for caption in timeline.captions:
        if caption.start < previous or caption.end <= caption.start or (ready and caption.end > length):
            raise ValueError("Caption times must be ordered, non-overlapping and within the render duration")
        previous = caption.end


def create_app(database=None):
    token = secrets.token_urlsafe(32)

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
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; media-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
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
        return {name: {
            "available": all(available[tool] for tool in render.TOOLS.get(name, ()))
                         and (name != "motion" or bool(motion.motion_backend())),
            "requires": [*render.TOOLS.get(name, ()), *(["an SVG decoder or installed Studio frontend dependencies"]
                         if name == "motion" else [])],
        } for name in sorted(set(render.SUFFIXES) - {"svg-raster"})}

    @lru_cache(maxsize=1)
    def engine_snapshot(window):
        return {**engine_manager.doctor(), "operations": operations(),
                "optional": {name: bool(shutil.which(name)) for name in ("piper", "whisper-cli", "blender", "inkscape")}}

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
            items.append({**record, "selections": json.loads(record["selections"])})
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
            if any(row.file == name for row in [*manifest.clips, *manifest.audio]):
                raise ValueError("Remove the asset from the saved timeline first")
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

    def submit(slug, data, stored_manifest=None):
        local_project(slug)
        operation = data.operation
        params = data.model_dump(exclude={"operation", "output"})
        if Path(production.filename(data.output)).suffix.lower() not in render.SUFFIXES[operation]:
            raise ValueError("Output extension must be " + ", ".join(sorted(render.SUFFIXES[operation])))
        missing = [tool for tool in render.TOOLS.get(operation, ()) if not shutil.which(tool)]
        if missing:
            raise ValueError("Install required tools and restart Studio: " + ", ".join(missing))
        verify = None
        if operation == "timeline":
            manifest = Timeline.model_validate(stored_manifest) if stored_manifest else timeline(slug)
            params["timeline"] = manifest.model_dump()

            def verify():
                verify_timeline(slug, manifest, ready=True)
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
        params = dict(old["spec"]["params"])
        manifest = params.pop("timeline", None)
        return submit(old["project"], Job(operation=old["spec"]["operation"], output=old["output"], **params), manifest)

    @app.get("/api/preferences")
    def preferences():
        with queue().db() as db:
            row = db.execute("SELECT data FROM preferences WHERE id=1").fetchone()
        return Preferences.model_validate_json(row[0]) if row else Preferences()

    @app.put("/api/preferences")
    def save_preferences(data: Preferences):
        with queue().db() as db:
            db.execute("INSERT INTO preferences VALUES(1,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                       (data.model_dump_json(),))
        return data

    if (DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="frontend")
    return app


def serve():
    import uvicorn

    if not (DIST / "index.html").is_file():
        raise ValueError("Build Studio first: cd studio-web, npm ci, npm run build")
    uvicorn.run(create_app(), host="127.0.0.1", port=8765, proxy_headers=False)


if __name__ == "__main__":
    serve()
