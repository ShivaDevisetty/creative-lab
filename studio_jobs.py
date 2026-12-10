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
import motion
import production
import social_tools
import studio
import video_tools

LOG = logging.getLogger(__name__)
MEDIA = execution.MEDIA | {".gif"}
ADAPTERS = set(production.ADAPTERS) - {"svg-raster"}
TOOLS = {name: ("ffmpeg", "ffprobe") for name in ADAPTERS | {"timeline", "motion", "master", "grade", "contact"}}
SUFFIXES = {**production.EXT, "timeline": {".mp4"}, "motion": {".mp4"}, "master": {".wav"},
            "grade": {".mp4"}, "contact": {".jpg"}, "logo": {".svg"}, "social": {".svg"}}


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

    if operation == "timeline":
        execution.timeline(project, params["timeline"], stage, progress=progress)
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

    def submit(self, project, spec, *, verify=None):
        job = uuid.uuid4().hex
        try:
            with self.lock, self.db() as db:
                if verify is not None:
                    verify()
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
        return self.get(job)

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
                        [sys.executable, "-B", str(Path(__file__).resolve()), job["project"], stage.name],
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
        run_render(sys.argv[1], json.load(sys.stdin), sys.argv[2])
    except subprocess.CalledProcessError as error:
        print(error.stderr or str(error), file=sys.stderr)
        raise SystemExit(1)
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
