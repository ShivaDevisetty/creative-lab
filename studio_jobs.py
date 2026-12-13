"""SQLite-backed single-worker queue and fixed renderer entry points."""
import json
import logging
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import execution
import local_providers
import ollama_inference as inference
import studio_documents
import studio_finishing
import studio_production_media
import v9_media
import zipfile
import motion
import production
import social_tools
import studio
import video_tools
import auto_broll
import auto_editor
import auto_motion
import auto_styles
import auto_vision
import local_engines

LOG = logging.getLogger(__name__)
MEDIA = execution.MEDIA | {".gif"}
ADAPTERS = set(production.ADAPTERS) - {"svg-raster"}
TOOLS = {name: ("ffmpeg", "ffprobe") for name in ADAPTERS | {"timeline", "motion", "master", "grade", "contact"}}
SUFFIXES = {**production.EXT, "timeline": {".mp4"}, "motion": {".mp4"}, "master": {".wav"},
            "grade": {".mp4"}, "contact": {".jpg"}, "logo": {".svg"}, "social": {".svg"},
            "range-preview": {".mp4"}, "reference-analysis": {".json"}, "audio-trim": {".wav", ".mp3"},
            "subtitle": {".srt", ".vtt"}, "sound-cues": {".wav"}, "workflow": {".json"},
            "graphic": {".svg", ".png", ".jpg", ".jpeg", ".webp"}, "storyboard": {".svg"}, "chart": {".svg", ".png"},
            "project-bundle": {".zip"}, "local-image": {".png"}, "transcribe": {".srt", ".vtt"},
            "auto-analyze": {".json"}, "acquire-reference": {".mp4"}, "style-measure": {".json"}, "auto-motion": {".json"},
            "auto-track": {".json"}, "auto-snapshots": {".json"}, "capture-screenshot": {".json"},
            "narration": {".wav"}, "narration-takes": {".json"}, "matte-v101": {".webm"}, "behind-v101": {".mp4"}, "crops-v101": {".mp4"}, "auto-matte": {".json"},
            "rig-v101": {".webm", ".mp4"}, "generate-image": {".png"}, "generate-video": {".mp4"}, "reel": {".mp4"}, "enhance": {".png", ".mp4"}}
TOOLS.update({name: ("ffmpeg", "ffprobe") for name in ("range-preview", "reference-analysis", "audio-trim", "local-image",
                                                        "generate-image", "generate-video", "reel", "enhance")})
TOOLS.update({"transcribe": ("whisper-cli", "ffmpeg"), "auto-analyze": ("ffmpeg", "ffprobe"), "acquire-reference": ("ffmpeg", "ffprobe"), "style-measure": ("ffmpeg", "ffprobe"), "auto-motion": ("ffmpeg", "ffprobe"),
              "auto-track": ("ffmpeg", "ffprobe"), "auto-snapshots": ("ffmpeg", "ffprobe"), "capture-screenshot": ("ffmpeg", "ffprobe"),
              "narration": ("ffmpeg", "ffprobe"), "narration-takes": ("ffmpeg", "ffprobe"),
              **{name: ("ffmpeg", "ffprobe") for name in ("matte-v101", "behind-v101", "crops-v101", "auto-matte", "rig-v101")}})
MODEL_ENV = {"transcribe": "STUDIO_WHISPER_MODEL"}


def file_path(project, folder, name):
    base = studio.directory(studio.existing(project), folder)
    path = production.local_file(base, name)
    if base.resolve() != base or path.resolve() != path or name.lower().startswith("v8-stage-"):
        raise ValueError("Invalid workspace file")
    return path


def run_render(project, spec, stage):
    operation = spec["operation"]
    params = spec["params"]
    out = execution.dest(project, stage)

    def progress(done, total, phase):
        print(json.dumps({"progress": done / total if total else None, "phase": phase}), flush=True)

    if operation in {"timeline", "range-preview"}:
        bounds = (params["preview_start_frame"], params["preview_end_frame"]) if operation == "range-preview" else None
        execution.timeline(project, params["timeline"], stage, progress=progress, frame_range=bounds)
    elif operation == "subtitle":
        with out.open("x", encoding="utf-8") as handle:
            handle.write(v9_media.caption_text(params["timeline"]["captions"], out.suffix[1:]))
    elif operation in studio_documents.VISUALS:
        studio_documents.render_visual(project, operation, params["document"], out)
    elif operation == "sound-cues":
        document = params["document"]
        v9_media.sound(document["cues"], document["duration"], document["seed"], out)
    elif operation == "reference-analysis":
        out.write_text(json.dumps(v9_media.analyze(file_path(project, "source", params["source"])), indent=2), encoding="utf-8")
    elif operation == "audio-trim":
        src = file_path(project, "source", params["source"])
        encoding = "pcm_s16le" if out.suffix.lower() == ".wav" else "libmp3lame"
        length = params.get("audio_length") or params["seconds"]
        execution.ff(["-ss", str(params["start"]), *execution.media_input(src), "-map", "0:a:0", "-vn",
                      "-af", f'volume={params["gain"]}', "-t", str(length), "-c:a", encoding, out])
        if not any(s.get("codec_type") == "audio" for s in execution.probe(out).get("streams", [])):
            raise ValueError("No decoded audio in the selected range")
    elif operation == "workflow":
        workflow = studio_documents.Workflow.model_validate(params["document"])
        config = inference.Settings.model_validate(params["ollama"]) if params.get("ollama") else None
        v9_media.workflow(project, [node.model_dump() for node in workflow.ordered()], out, config=config)
    elif operation == "transcribe":
        execution.transcribe(project, params["source"], configured_model(operation), stage, language=params["language"])
    elif operation == "auto-analyze":
        auto_editor.analyze(project, params, out, progress)
    elif operation == "auto-motion":
        auto_motion.render(project, params, out, progress)
    elif operation == "style-measure":
        auto_styles.measure(project, params, out, progress)
    elif operation == "auto-track":
        auto_vision.track(project, params, out, progress)
    elif operation == "auto-snapshots":
        auto_vision.snapshots(project, params, out, progress)
    elif operation in {"narration", "narration-takes"}:
        import narration
        narration.run_job(project, operation, params, out, progress, spec["output"])
    elif operation == "capture-screenshot":
        auto_broll.capture(project, params, out, progress)
    elif operation == "acquire-reference":
        local_engines.acquire(params["url"], params["rights"], params["note"], out,
                              record=file_path(project, "exports", spec["output"] + ".provenance.json"), progress=progress)
    elif operation == "project-bundle":
        bundle(project, out)
    elif operation == "production-v10":
        studio_production_media.render_variation(project, params["snapshot"], out, progress)
    elif operation == "reference-v10":
        studio_production_media.verify_snapshot(project, params["sources"])
        config = inference.Settings.model_validate(params["ollama"]) if params.get("ollama") else None
        studio_production_media.analyze_references(project, params["names"], out, progress, vision=params.get("vision"), config=config)
    elif operation == "rig-v101":
        import rig
        report = rig.run_job(project, params, out, progress)
        out.with_name(Path(spec["output"]).name + ".json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    elif operation in {"matte-v101", "behind-v101", "crops-v101", "auto-matte"}:
        import presenter
        if operation != "auto-matte":
            studio_finishing.verify_sources(project, params["sources"])
        presenter.run_job(project, operation, params, out, progress, spec["output"])
    elif operation in studio_finishing.OPERATIONS:
        studio_finishing.verify_sources(project, params["sources"])
        if operation == "film-v101":
            execution.timeline(project, params["timeline"], stage, progress=progress)
        else:
            render_finish = {"key-v101": studio_finishing.key_media, "levels-v101": studio_finishing.levels,
                             "camera-v101": studio_finishing.camera_test, "composite-v101": studio_finishing.composite}[operation]
            render_finish(project, params, out, progress)
    elif operation == "local-image":
        with inference.device() as device:
            if inference.offline():
                active = inference.active_models()
                inference.release_ollama(device, active)
                if any(row.get("size_vram", 0) for row in active.values()):
                    raise ValueError("Release active Ollama GPU models before generating an image.")
            raw = local_providers.generate_image(params["text"], params["aspect"])
        with out.open("xb") as handle:
            handle.write(raw)
        execution.probe(out)
    elif operation == "enhance":
        import enhance
        enhance.run(file_path(project, "source", params["source"]), out, spec["output"], upscale=params["upscale"],
                    interpolate=params["interpolate"], progress=lambda f, phase: progress(f, 1, phase))
    elif operation == "reel":
        import reel
        reel.render(project, params, out, progress)
    elif operation in {"generate-image", "generate-video"}:
        import comfy
        def asset(name):
            return comfy.upload(file_path(project, "source", name)) if name else None
        report = lambda fraction: progress(fraction, 1, "Generating with ComfyUI")
        if operation == "generate-image":
            workflow, _ = comfy.image_workflow(params["prompt"], aspect=params["aspect"], seed=params["seed"], source=asset(params.get("source")),
                                               mask=asset(params.get("mask")), denoise=params.get("denoise"), steps=params.get("steps", 28),
                                               negative=params.get("negative", comfy.NEGATIVE))
            files = comfy.generate("image", workflow, timeout=1200, progress=report)
        else:
            workflow, _, _ = comfy.video_workflow(params["prompt"], aspect=params["aspect"], seconds=params["seconds"], seed=params["seed"],
                                                  reference=asset(params.get("reference")), steps=params.get("steps", 20),
                                                  negative=params.get("negative"))
            files = comfy.generate("video", workflow, timeout=3600, progress=report)
        if not files:
            raise ValueError("ComfyUI finished without an output file")
        with files[0].open("rb") as source, out.open("xb") as handle:
            handle.write(source.read())
        execution.probe(out)
    elif operation == "motion":
        motion.render(project, params["style"], params["title"], params["values"],
                      params["seconds"], output_name=stage, progress=progress)
    elif operation == "logo":
        studio.logo(project, params["title"], output_name=stage)
    elif operation == "social":
        social_tools.card(project, stage, params["title"], params["subtitle"], params["preset"])
    elif operation in {"master", "grade"}:
        video_tools.transform(project, params["source"], stage, operation)
    elif operation == "contact":
        video_tools.contact(project, params["source"], stage)
    else:
        src = file_path(project, "source", params["source"])
        cmd = production.build(operation, src, out, params["width"], params["height"],
                               params["start"], params["seconds"])
        execution.run(cmd)
        if not execution.probe(out).get("streams"):
            raise ValueError("Output contains no media streams")


def configured_model(operation):
    model = os.getenv(MODEL_ENV[operation])
    if not model or not Path(model).is_file():
        raise ValueError(f"Set {MODEL_ENV[operation]} to an installed local model with an approval sidecar")
    return model


def bundle(project, out):
    folder = studio.existing(project)
    names = {"brief.md", "STYLE.md", "brand.json", "storyboard.md", "timeline-v8.json",
             "graphic-v9.json", "storyboard-v9.json", "chart-v9.json", "workflow-v9.json", "cues-v9.json",
             "production-v10.json", "film-v101.json", "story-audit-v101.json"}
    files = [(folder / name, name) for name in sorted(names) if (folder / name).is_file()]
    for kind in ("source", "exports"):
        base = studio.directory(folder, kind)
        if base.resolve() != base:
            raise ValueError("Linked project folder")
        for path in sorted(base.iterdir()):
            if path.is_file() and not path.name.lower().startswith("v8-stage-") and path.suffix.lower() != ".zip":
                files.append((file_path(project, kind, path.name), f"{kind}/{path.name}"))
    if len(files) > 1000 or sum(path.stat().st_size for path, _ in files) > 2 * 1024**3:
        raise ValueError("A delivery bundle allows up to 1,000 files and 2 GiB of content")
    with zipfile.ZipFile(out, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as archive:
        for path, name in files:
            if path.resolve() != path:
                raise ValueError("Linked bundle file")
            archive.write(path, name)


@contextmanager
def exclusive_worker(database):
    """Keep one worker per database, including during startup recovery."""
    lock_path = database.with_suffix(database.suffix + ".lock")
    with lock_path.open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Queue:
    def __init__(self, database):
        self.database = database
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.process = None
        self.current = None
        self.revision = 0
        self.revision_lock = threading.Lock()
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS projects (
                    slug TEXT PRIMARY KEY, title TEXT NOT NULL, selections TEXT NOT NULL DEFAULT '{}',
                    archived INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, project TEXT NOT NULL, spec TEXT NOT NULL,
                    output TEXT NOT NULL, status TEXT NOT NULL, progress REAL,
                    phase TEXT, error TEXT, created REAL NOT NULL, finished REAL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS active_output ON jobs(project, output)
                    WHERE status IN ('queued', 'running');
                CREATE INDEX IF NOT EXISTS jobs_status_created ON jobs(status, created);
                CREATE INDEX IF NOT EXISTS jobs_project_status ON jobs(project, status);
                CREATE TABLE IF NOT EXISTS preferences (id INTEGER PRIMARY KEY, data TEXT NOT NULL);
            """)
            if 'started' not in {column['name'] for column in db.execute('PRAGMA table_info(jobs)')}:
                db.execute('ALTER TABLE jobs ADD COLUMN started REAL')
        self.thread = threading.Thread(target=self.work, daemon=True)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def decode(row):
        return {**dict(row), "spec": json.loads(row["spec"])}

    def list(self):
        with self.db() as db:
            return [self.decode(row) for row in db.execute("SELECT * FROM jobs ORDER BY created DESC")]

    def changed(self):
        with self.revision_lock:
            self.revision += 1

    def has_active(self, project):
        with self.db() as db:
            return db.execute("SELECT 1 FROM jobs WHERE project=? AND status IN ('queued','running') LIMIT 1",
                              (project,)).fetchone() is not None

    def get(self, job):
        with self.db() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        if row is None:
            raise ValueError("Job not found")
        return self.decode(row)

    def list_project(self, project):
        with self.db() as db:
            return [self.decode(row) for row in db.execute(
                "SELECT * FROM jobs WHERE project=? ORDER BY created DESC", (project,))]

    def submit(self, project, spec, *, verify=None):
        return self.submit_many(project, [spec], verify=verify)[0]

    def submit_many(self, project, specs, *, verify=None):
        if not 1 <= len(specs) <= 6:
            raise ValueError("Queue one to six related jobs")
        jobs = [uuid.uuid4().hex for _ in specs]
        try:
            with self.lock, self.db() as db:
                if verify is not None:
                    verify()
                active = db.execute("SELECT COUNT(*) FROM jobs WHERE project=? AND status IN ('queued','running')",
                                    (project,)).fetchone()[0]
                if active + len(specs) > 48:
                    raise ValueError("Wait for the active project jobs before queueing another batch")
                for job, spec in zip(jobs, specs):
                    if file_path(project, "exports", spec["output"]).exists():
                        raise ValueError("Output already exists. Choose another filename.")
                    if os.name == "nt" and db.execute(
                        "SELECT 1 FROM jobs WHERE project=? AND output=? COLLATE NOCASE AND status IN ('queued','running')",
                        (project, spec["output"]),
                    ).fetchone():
                        raise ValueError("Output already reserved by an active job")
                    db.execute("INSERT INTO jobs(id,project,spec,output,status,created) VALUES(?,?,?,?,?,?)",
                               (job, project, json.dumps(spec), spec["output"], "queued", time.time()))
        except sqlite3.IntegrityError as exc:
            raise ValueError("Output already reserved by an active job") from exc
        self.changed()
        self.wake.set()
        return [self.get(job) for job in jobs]

    def stage(self, job):
        base = studio.directory(studio.existing(job["project"]), "exports")
        if base.resolve() != base:
            raise ValueError('Invalid staging directory')
        return base / (
            "v8-stage-" + job["id"] + Path(job["output"]).suffix.lower()
        )

    def start(self):
        for job in self.list():
            if job["status"] in {"running", "cancelled", "failed", "done"}:
                try:
                    stage = self.stage(job)
                    target = file_path(job["project"], "exports", job["output"])
                    if job["status"] == "running" and stage.is_file() and target.is_file() and os.path.samefile(stage, target):
                        with self.db() as db:
                            db.execute("UPDATE jobs SET status='done', phase='Complete', progress=1, finished=? WHERE id=?",
                                       (time.time(), job["id"]))
                    stage.unlink(missing_ok=True)
                except (OSError, ValueError):
                    LOG.warning("Could not recover staged output for job %s", job["id"], exc_info=True)
        with self.db() as db:
            db.execute("UPDATE jobs SET status='failed', error=?, finished=? WHERE status='running'",
                       ("Studio stopped during rendering. Retry the job.", time.time()))
        self.thread.start()

    @staticmethod
    def terminate(process):
        if process is None or process.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                           capture_output=True, timeout=10, check=False)
            if process.poll() is None:
                process.kill()
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def cancel(self, job):
        with self.lock:
            with self.db() as db:
                changed = db.execute(
                    "UPDATE jobs SET status='cancelled', phase=NULL, progress=NULL, finished=? WHERE id=? AND status IN ('queued','running')",
                    (time.time(), job),
                ).rowcount
                if not changed:
                    raise ValueError("Only queued or running jobs can be cancelled")
            self.changed()
            if self.current == job:
                self.terminate(self.process)
        return self.get(job)

    def close(self):
        self.stop.set()
        self.wake.set()
        with self.lock:
            self.terminate(self.process)
        self.thread.join(timeout=12)

    def work(self):
        while not self.stop.is_set():
            self.wake.clear()
            with self.db() as db:
                row = db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
            if row is None:
                self.wake.wait(1)
            else:
                self.execute(self.decode(row))

    def execute(self, job):
        job_id = job["id"]
        stage = None
        try:
            with (tempfile.TemporaryFile(mode="w+b") as errors,
                  tempfile.TemporaryDirectory(prefix="render-", dir=self.database.parent) as scratch):
                with self.lock, self.db() as db:
                    if self.stop.is_set() or not db.execute(
                        "UPDATE jobs SET status='running', phase='Starting renderer', started=? WHERE id=? AND status='queued'",
                        (time.time(), job_id),
                    ).rowcount:
                        return
                    stage = self.stage(job)
                    process = subprocess.Popen(
                        [sys.executable, "-B", str(Path(__file__).resolve()), job["project"], stage.name, str(self.database)],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
                        text=True, encoding="utf-8", start_new_session=os.name != "nt", cwd=studio.ROOT,
                        env={**os.environ, "TMP": scratch, "TEMP": scratch, "TMPDIR": scratch},
                    )
                    self.current, self.process = job_id, process
                    with process.stdin:
                        process.stdin.write(json.dumps(job["spec"]))
                self.changed()
                with process.stdout:
                    for line in process.stdout:
                        event = json.loads(line)
                        with self.db() as db:
                            db.execute("UPDATE jobs SET progress=?, phase=? WHERE id=? AND status='running'",
                                       (event["progress"], event["phase"], job_id))
                        self.changed()
                if process.wait():
                    errors.seek(max(0, errors.seek(0, os.SEEK_END) - 4000))
                    raise RuntimeError(errors.read().decode("utf-8", errors="replace").strip() or "Renderer exited")
                with self.lock, self.db() as db:
                    if self.stop.is_set():
                        raise RuntimeError("Studio stopped during rendering. Retry the job.")
                    if db.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()[0] != "running":
                        return
                    if not stage.is_file() or not stage.stat().st_size:
                        raise ValueError("Renderer produced no output")
                    os.link(stage, file_path(job["project"], "exports", job["output"]))
                    db.execute("UPDATE jobs SET status='done', progress=1, phase='Complete', finished=? WHERE id=?",
                               (time.time(), job_id))
                self.changed()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            with self.db() as db:
                db.execute("UPDATE jobs SET status='failed', phase=NULL, error=?, finished=? WHERE id=? AND status='running'",
                           (str(exc)[-4000:], time.time(), job_id))
            self.changed()
        finally:
            with self.lock:
                if self.current == job_id:
                    self.terminate(self.process)
                    self.current, self.process = None, None
            if stage is not None:
                try:
                    stage.unlink(missing_ok=True)
                except OSError:
                    LOG.warning("Could not remove staging file for job %s", job_id, exc_info=True)


if __name__ == "__main__":
    try:
        if len(sys.argv) > 3:  # brand kits live beside the queue's database
            import brand_kits
            brand_kits.use_database(sys.argv[3])
        run_render(sys.argv[1], json.load(sys.stdin), sys.argv[2])
    except subprocess.CalledProcessError as error:
        print(error.stderr or str(error), file=sys.stderr)
        raise SystemExit(1)
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
