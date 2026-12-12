"""Project-scoped routes for film preparation, finishing and story audits."""
from pathlib import Path
import uuid
from typing import Literal

from fastapi import HTTPException
from pydantic import Field

import execution
import presenter
import rig
import production
import studio_documents
import studio_film as film
import studio_finishing as finishing
import studio_jobs
import studio_story_audit as audit


class FilmSave(studio_documents.Document):
    revision: int = Field(ge=0)
    film: film.Film


class FilmRender(studio_documents.Document):
    revision: int = Field(ge=1)
    shot: int | None = Field(default=None, ge=1, le=24)
    approved: bool = False


def archive(project, prefix, state):
    revision = state["revision"]
    if revision > 0:
        production.save(production.state(project) / f"{prefix}-{revision}.json", state)


def version(project, prefix, revision):
    if revision < 1:
        raise ValueError("Choose a positive revision.")
    value = production.read(production.state(project) / f"{prefix}-{revision}.json", None)
    if value is None:
        raise HTTPException(404, "Revision not found")
    return value


def snapshots(project, names):
    result = {}
    total = 0
    for name in sorted(names):
        source = execution.src(project, name)
        total += source.stat().st_size
        if total > 1024**3:
            raise ValueError("This operation accepts up to 1 GiB of local source media.")
        result[name] = production.digest(source)
    return result


def register(app, queue, local_project):
    @app.get("/api/v101/cameras")
    def cameras():
        return [{"id": name, "title": title, "guidance": guide, "movement": finishing.CAMERA_MOVES[name]}
                for name, (title, guide) in film.CAMERAS.items()]

    @app.get("/api/projects/{slug}/film-v101")
    def film_settings(slug: str):
        local_project(slug)
        return film.state(slug)

    @app.post("/api/projects/{slug}/film-v101/draft")
    def film_draft(slug: str, body: film.DraftArgs):
        local_project(slug)
        doc, evidence = film.draft(body, slug)
        return {"film": doc, "inference": evidence}

    @app.put("/api/projects/{slug}/film-v101")
    def film_save(slug: str, body: FilmSave):
        local_project(slug)
        for name in film.assets(body.film):
            execution.src(slug, name)
        approved = {ref.file for ref in body.film.references if ref.approved}
        hashes = snapshots(slug, approved)
        with queue().lock:
            previous = film.state(slug)
            if previous["revision"] != body.revision:
                raise ValueError("The film changed in another window. Reload it before saving.")
            old_refs = {row["file"]: row for row in previous["film"]["references"] if row["approved"]}
            for ref in body.film.references:
                if ref.approved and ref.file in old_refs and previous["digests"].get(ref.file) != hashes[ref.file]:
                    raise ValueError("A reviewed reference changed. Save it unapproved, inspect, and approve the new version.")
            if previous["film"] == body.film.model_dump() and previous["digests"] == hashes:
                return previous
            archive(slug, "film-v101", previous)
            saved = {"revision": previous["revision"] + 1, "film": body.film.model_dump(), "digests": hashes}
            production.save(film.path(slug), saved)
        return saved

    @app.get("/api/projects/{slug}/film-v101/revisions/{revision}")
    def film_revision(slug: str, revision: int):
        local_project(slug)
        current = film.state(slug)
        return current if current["revision"] == revision else version(slug, "film-v101", revision)

    @app.get("/api/projects/{slug}/film-v101/prompts")
    def film_prompts(slug: str):
        local_project(slug)
        saved = film.state(slug)
        approved = {}
        for name, digest in saved["digests"].items():
            try:
                finishing.verify_sources(slug, {name: digest})
            except (OSError, ValueError):
                continue
            approved[name] = digest
        return film.prompts(film.Film.model_validate(saved["film"]), approved) | {"revision": saved["revision"]}

    @app.post("/api/projects/{slug}/film-v101/render", status_code=201)
    def render_film(slug: str, body: FilmRender):
        local_project(slug)
        finishing.tools()
        saved = film.state(slug)
        if saved["revision"] != body.revision:
            raise ValueError("Save the current film before rendering.")
        if body.shot is None and not body.approved:
            raise ValueError("Approve the saved film before queuing a final export.")
        doc = film.Film.model_validate(saved["film"])
        manifest = film.assemble(slug, doc, body.shot)
        sources = snapshots(slug, {row["file"] for row in manifest["clips"] + manifest["audio"]})
        step = f"shot-{body.shot}" if body.shot is not None else "final"
        spec = {"operation": "film-v101", "output": f"film-r{body.revision}-{step}-{uuid.uuid4().hex[:10]}.mp4",
                "params": {"revision": body.revision, "shot": body.shot, "approved": body.approved,
                           "timeline": manifest, "sources": sources}}
        def verify():
            if film.state(slug)["revision"] != body.revision:
                raise ValueError("Film changed while preparing this render.")
            finishing.verify_sources(slug, sources)
        return queue().submit(slug, spec, verify=verify)

    def finish(slug, operation, suffix, body, background=None):
        local_project(slug)
        finishing.tools()
        sources = snapshots(slug, {body.source, background} if background else {body.source})
        params = body.model_dump() | {"sources": sources}
        store = queue()
        for existing in store.list_project(slug):
            spec = existing["spec"]
            if spec["operation"] == operation and spec["params"] == params:
                if existing["status"] in {"queued", "running"}:
                    return existing
                if existing["status"] == "done" and studio_jobs.file_path(slug, "exports", existing["output"]).is_file():
                    return existing
        spec = {"operation": operation, "output": f"{operation}-{uuid.uuid4().hex[:12]}{suffix}", "params": params}
        return store.submit(slug, spec, verify=lambda: finishing.verify_sources(slug, sources))

    @app.post("/api/projects/{slug}/finishing-v101/key", status_code=201)
    def key(slug: str, body: finishing.KeyRequest):
        local_project(slug)
        if not body.rights:
            raise ValueError("Confirm the rights to composite this source before keying.")
        source = execution.src(slug, body.source)
        return finish(slug, "key-v101", finishing.key_type(source), body)

    @app.post("/api/projects/{slug}/finishing-v101/composite", status_code=201)
    def composite(slug: str, body: finishing.CompositeRequest):
        local_project(slug)
        if not body.rights:
            raise ValueError("Confirm rights to both sources before compositing.")
        if body.background == body.source or execution.src(slug, body.background).suffix.lower() not in film.IMAGES:
            raise ValueError("Choose a different imported still as the replacement background.")
        kind = finishing.key_type(execution.src(slug, body.source))
        return finish(slug, "composite-v101", ".mp4" if kind == ".webm" else ".png", body, body.background)

    @app.post("/api/projects/{slug}/finishing-v101/levels", status_code=201)
    def levels(slug: str, body: finishing.SoundRequest):
        return finish(slug, "levels-v101", ".json", body)

    @app.post("/api/projects/{slug}/finishing-v101/camera", status_code=201)
    def camera(slug: str, body: finishing.CameraRequest):
        if body.camera not in film.CAMERAS or Path(body.source).suffix.lower() not in film.IMAGES:
            raise ValueError("Choose a camera preset and an illustrated still.")
        return finish(slug, "camera-v101", ".mp4", body)

    def presenter_job(slug, operation, suffix, body):
        local_project(slug)
        if not body.rights:
            raise ValueError("Confirm the rights to edit this presenter footage before segmenting it.")
        if execution.src(slug, body.source).suffix.lower() not in film.VIDEO:
            raise ValueError("Choose a video with a presenter.")
        return finish(slug, operation, suffix, body)

    @app.post("/api/projects/{slug}/finishing-v101/matte", status_code=201)
    def matte(slug: str, body: presenter.MatteRequest):
        return presenter_job(slug, "matte-v101", ".webm", body)

    @app.post("/api/projects/{slug}/finishing-v101/behind", status_code=201)
    def behind(slug: str, body: presenter.BehindRequest):
        return presenter_job(slug, "behind-v101", ".mp4", body)

    @app.post("/api/projects/{slug}/finishing-v101/crops", status_code=201)
    def crops(slug: str, body: presenter.CropRequest):
        return presenter_job(slug, "crops-v101", ".mp4", body)

    class RigRender(studio_documents.Document):
        name: str = Field(pattern=rig.ID)
        format: Literal["webm", "mp4"] = "webm"

    def rig_path(slug, name):
        return studio_jobs.file_path(slug, "source", rig.save_name(name))

    @app.get("/api/rig-v101/starter")
    def rig_starter():
        return rig.walker().model_dump()

    @app.get("/api/projects/{slug}/rig-v101")
    def rigs(slug: str):
        local_project(slug)
        folder = studio_jobs.file_path(slug, "source", "x").parent
        return {"rigs": sorted(p.name[:-len(".rig.json")] for p in folder.glob("*.rig.json"))}

    @app.get("/api/projects/{slug}/rig-v101/{name}")
    def get_rig(slug: str, name: str):
        local_project(slug)
        path = rig_path(slug, name)
        if not path.is_file():
            raise HTTPException(404, "No rig with that name")
        return rig.Rig.model_validate_json(path.read_text(encoding="utf-8")).model_dump()

    @app.put("/api/projects/{slug}/rig-v101/{name}")
    def save_rig(slug: str, name: str, body: rig.Rig):
        local_project(slug)
        if body.name != name:
            raise ValueError("The rig's name must match its file name")
        rig_path(slug, name).write_text(body.model_dump_json(indent=1), encoding="utf-8")
        return {"saved": rig.save_name(name), **rig.report(body, rig.evaluate(body))}

    @app.post("/api/projects/{slug}/rig-v101/evaluate")
    def evaluate_rig(slug: str, body: rig.Rig):
        local_project(slug)
        motion = rig.evaluate(body)
        return motion | {"report": rig.report(body, motion)}

    @app.post("/api/projects/{slug}/rig-v101/render", status_code=201)
    def render_rig(slug: str, body: RigRender):
        local_project(slug)
        path = rig_path(slug, body.name)
        if not path.is_file():
            raise HTTPException(404, "Save the rig before rendering it")
        data = rig.Rig.model_validate_json(path.read_text(encoding="utf-8")).model_dump()
        spec = {"operation": "rig-v101", "output": f"rig-v101-{body.name}-{uuid.uuid4().hex[:8]}.{body.format}", "params": {"rig": data}}
        return queue().submit(slug, spec)

    @app.get("/api/projects/{slug}/rig-v101-report/{output}")
    def rig_report(slug: str, output: str):
        local_project(slug)
        if not output.startswith("rig-v101-") or Path(output).suffix not in {".webm", ".mp4"}:
            raise HTTPException(404, "No rig report with that name")
        path = studio_jobs.file_path(slug, "exports", output + ".json")
        if not path.is_file():
            raise HTTPException(404, "No rig report with that name")
        return production.read(path, {})

    @app.get("/api/presenter/status")
    def presenter_status():
        return presenter.status()

    @app.get("/api/projects/{slug}/finishing-v101/report/{name}")
    def presenter_report(slug: str, name: str):
        local_project(slug)
        if not name.startswith(tuple(op + "-" for op in presenter.OPERATIONS)) or Path(name).suffix not in {".webm", ".mp4"}:
            raise HTTPException(404, "No presenter report with that name")
        path = studio_jobs.file_path(slug, "exports", name + ".json")
        if not path.is_file():
            raise HTTPException(404, "No presenter report with that name")
        data = production.read(path, {})
        data.pop("frames", None)
        return data

    @app.get("/api/projects/{slug}/story-audit-v101")
    def current_audit(slug: str):
        local_project(slug)
        return audit.state(slug)

    @app.post("/api/projects/{slug}/story-audit-v101", status_code=201)
    def analyze_audit(slug: str, body: audit.AuditInput):
        local_project(slug)
        report = audit.analyze(body)
        with queue().lock:
            previous = audit.state(slug)
            archive(slug, "audit-v101", previous)
            saved = {"revision": previous["revision"] + 1, "report": report, "edits": []}
            production.save(audit.path(slug), saved)
        return saved

    @app.get("/api/projects/{slug}/story-audit-v101/revisions/{revision}")
    def audit_revision(slug: str, revision: int):
        local_project(slug)
        current = audit.state(slug)
        return current if current["revision"] == revision else version(slug, "audit-v101", revision)

    @app.post("/api/projects/{slug}/story-audit-v101/edits", status_code=201)
    def edit_audit(slug: str, body: audit.Edit):
        local_project(slug)
        data = audit.state(slug)
        if data["revision"] != body.revision:
            raise ValueError("Reload the current audit before saving edits.")
        edit = audit.rewrite(slug, data, body)
        if len(edit["text"]) > 12000:
            raise ValueError("The revised script exceeds the 12,000 character budget.")
        with queue().lock:
            latest = audit.state(slug)
            if latest["revision"] != body.revision:
                raise ValueError("The audit changed while rewriting. Reload it before saving.")
            latest["edits"].append(edit | {"id": uuid.uuid4().hex})
            production.save(audit.path(slug), latest)
        return latest
