"""Studio routes for V10 requirements, production and approval."""
from copy import deepcopy
from pathlib import Path
import json
import shutil
import time
import uuid

from fastapi import HTTPException

import ollama_inference as inference
import studio_jobs
import studio_orchestrator as plans
import studio_production_media as media


WORK = "production-v10"
REFERENCE = "reference-v10"


def projection(job, revision):
    spec = job["spec"]
    params = spec["params"]
    snapshot = params.get("snapshot", {})
    return {key: job[key] for key in ("id", "output", "status", "phase", "progress", "error", "started", "finished")} | {
        "operation": spec["operation"], "revision": params["revision"], "stale": params["revision"] != revision,
        "title": snapshot.get("title"), "style_name": snapshot.get("style_name"),
        "slot": snapshot.get("slot"), "engines": snapshot.get("engines", {}),
        "final": snapshot.get("final", False), "approval": snapshot.get("approval"),
        "range": snapshot.get("range"), "lineage": snapshot.get("lineage"),
        "editable": bool(snapshot.get("timeline") and not snapshot.get("intro") and not snapshot.get("speech"))}


def spec(snapshot):
    extension = snapshot["output_type"]
    stage = "final" if snapshot["final"] else "preview"
    name = f"v10-{stage}-r{snapshot['revision']}-{uuid.uuid4().hex[:10]}.{extension}"
    return {"operation": WORK, "output": name, "params": {"revision": snapshot["revision"], "snapshot": snapshot}}


def eligible(draft, snapshot):
    saved = snapshot["plan"]
    reviewed = {stage["id"]: stage["selected"] for stage in saved["stages"] if stage["selected"]}
    config = inference.settings()
    plan = plans.plan(draft, snapshot["revision"], reviewed, assistance=saved.get("assistance"),
                      services=plans.model_services(draft, config))
    if plan["blockers"]:
        raise ValueError(" ".join(plan["blockers"]))
    if any(stage["override_error"] for stage in plan["stages"]):
        raise ValueError("Engine readiness changed. Review recommendations before rendering.")
    for engine, role in (("ollama-editorial", "writing"), ("ollama-vision", "vision")):
        previous = saved.get("models", {}).get(role)
        if engine in reviewed.values() and previous and previous != plan["models"].get(role):
            raise ValueError("The configured local model changed. Regenerate recommendations before rendering.")
    return plan


def public_result(store, project, job_id, operation=WORK):
    try:
        job = store.get(job_id)
    except ValueError:
        raise HTTPException(404, "Production result not found") from None
    if job["project"] != project or job["spec"]["operation"] != operation:
        raise HTTPException(404, "Production result not found")
    return job


def result_snapshot(store, project, job_id):
    job = public_result(store, project, job_id)
    if job["status"] != "done" or not studio_jobs.file_path(project, "exports", job["output"]).is_file():
        raise ValueError("Choose a finished preview that is still on disk")
    snapshot = deepcopy(job["spec"]["params"]["snapshot"])
    if snapshot["final"]:
        raise ValueError("Choose a preview for revision or approval")
    if snapshot["revision"] != plans.state(project)["revision"]:
        raise ValueError("Choose a preview from the current requirement revision")
    return job, snapshot


def register(app, queue, local_project, save_timeline):
    @app.get("/api/projects/{slug}/production-v10")
    def read_production(slug: str):
        local_project(slug)
        data = plans.state(slug)
        data["results"] = [projection(job, data["revision"]) for job in queue().list_project(slug)
                           if job["spec"]["operation"] in {WORK, REFERENCE}]
        return data

    @app.put("/api/projects/{slug}/production-v10/requirement")
    def write_requirement(slug: str, draft: plans.Requirement):
        local_project(slug)
        with queue().lock:
            data = plans.state(slug)
            if data["revision"] and plans.Requirement.model_validate(data["draft"]) == draft:
                return data
            if data["revision"]:
                data["history"].append({"revision": data["revision"], "draft": data["draft"], "plan": data["plan"]})
            data.update(revision=data["revision"] + 1, draft=draft.model_dump(), plan=None)
            plans.save(slug, data)
        return data

    @app.post("/api/projects/{slug}/production-v10/analyze")
    def analyze(slug: str, body: plans.Choices):
        local_project(slug)
        with queue().lock:
            data = plans.state(slug)
        if data["revision"] != body.revision:
            raise ValueError("Save the latest requirement before analyzing it")
        draft = plans.Requirement.model_validate(data["draft"])
        plans.inputs(slug, draft)
        desired = {**data["choices"], **body.engines}
        config = inference.settings()
        services = plans.model_services(draft, config)
        if body.engines and data["plan"]:
            assistance = data["plan"].get("assistance")
        else:
            assistance = plans.advise(draft, config, services, body.profile, slug)
        result = plans.plan(draft, body.revision, desired, assistance=assistance, services=services)
        for stage, engine in body.engines.items():
            if not any(row["id"] == stage and row["selected"] == engine for row in result["stages"]):
                raise ValueError("Choose an available engine for " + stage)
        with queue().lock:
            latest = plans.state(slug)
            if latest["revision"] != body.revision or latest["choices"] != data["choices"] or latest["plan"] != data["plan"]:
                raise ValueError("The requirement or engine choices changed. Refresh recommendations.")
            latest["choices"] = desired
            latest["plan"] = result
            plans.save(slug, latest)
        return result

    @app.post("/api/projects/{slug}/production-v10/validate")
    def validate(slug: str, body: plans.QueueRequest):
        local_project(slug)
        data = plans.current(slug, body.revision)
        draft = plans.Requirement.model_validate(data["draft"])
        paths = plans.inputs(slug, draft)
        result = eligible(draft, data)
        if shutil.disk_usage(local_project(slug)).free < 512 * 1024**2:
            raise ValueError("Free at least 512 MiB on the project drive before rendering")
        if sum(path.stat().st_size for path in paths.values()) > 2 * 1024**3:
            raise ValueError("Keep inputs under 2 GiB per production")
        return result

    @app.post("/api/projects/{slug}/production-v10/reference", status_code=201)
    def reference(slug: str, body: plans.QueueRequest):
        local_project(slug)
        data = plans.state(slug)
        if data["revision"] != body.revision:
            raise ValueError("Save the latest requirement before measuring references")
        draft = plans.Requirement.model_validate(data["draft"])
        names = list(dict.fromkeys([*draft.references, *draft.footage, *([draft.soundtrack] if draft.soundtrack else [])]))
        if not names or not draft.rights:
            raise ValueError("Select project media and confirm your rights before analysis")
        paths = plans.inputs(slug, draft)
        fingerprints = {name: media.fingerprint(paths[name]) for name in names}
        if sum(identity[0] for identity in fingerprints.values()) > 2 * 1024**3:
            raise ValueError("Keep analysis inputs under 2 GiB")
        config = inference.settings()
        services = plans.model_services(draft, config)
        engine = next((row["selected"] for row in (data["plan"] or {}).get("stages", []) if row["id"] == "reference"), None)
        if engine == "ollama-vision" and not services.get("vision"):
            raise ValueError("The selected vision engine is unavailable. Reanalyze the requirement or choose FFmpeg.")
        explicit_visual = any(Path(name).suffix.lower() in plans.VISUAL for name in draft.references)
        if engine == "ollama-vision" and (data["plan"] or {}).get("models", {}).get("vision") != services.get("vision"):
            raise ValueError("The configured vision model changed. Regenerate recommendations before analysis.")
        vision = services.get("vision") if engine == "ollama-vision" or (not engine and explicit_visual and draft.mode != "manual") else None
        result = {"revision": body.revision, "names": names, "sources": fingerprints, "vision": vision,
                  "ollama": config.model_dump() if vision else None}
        name = f"v10-reference-r{body.revision}-{uuid.uuid4().hex[:10]}.json"
        return projection(queue().submit(slug, {"operation": REFERENCE, "output": name, "params": result}), body.revision)

    @app.get("/api/projects/{slug}/production-v10/reference/{job_id}")
    def reference_result(slug: str, job_id: str):
        local_project(slug)
        job = public_result(queue(), slug, job_id, REFERENCE)
        if job["status"] != "done":
            raise ValueError("The reference report is not ready")
        report = studio_jobs.file_path(slug, "exports", job["output"])
        if not report.is_file():
            raise HTTPException(404, "The saved reference report is missing. Analyze the source media again.")
        return json.loads(report.read_text(encoding="utf-8"))

    @app.post("/api/projects/{slug}/production-v10/previews", status_code=201)
    def previews(slug: str, body: plans.QueueRequest):
        result = validate(slug, body)
        data = plans.current(slug, body.revision)
        draft = plans.Requirement.model_validate(data["draft"])
        paths = plans.inputs(slug, draft)
        fingerprints = {name: media.fingerprint(path) for name, path in paths.items()}
        reports = {}
        if result["purpose"] in plans.VIDEO_PURPOSES:
            for job in queue().list_project(slug):
                if job["spec"]["operation"] != REFERENCE or job["status"] != "done":
                    continue
                params = job["spec"]["params"]
                if not studio_jobs.file_path(slug, "exports", job["output"]).is_file():
                    continue
                cached = reference_result(slug, job["id"])["profiles"]
                reports.update({name: cached[name] for name in draft.footage
                                if name not in reports and name in cached and params["sources"].get(name) == fingerprints.get(name)})
                if all(name in reports for name in draft.footage):
                    break
            for name in draft.footage:
                if name not in reports:
                    reports[name] = media.visual_report(paths[name])
        slots = [body.slot] if body.slot is not None else range(1, result["count"] + 1)
        if body.slot and body.slot > result["count"]:
            raise ValueError("This slot is outside the current preview count")
        snapshots = [media.make_variation(slug, draft, result, slot, paths, reports, fingerprints) for slot in slots]
        if any(snapshot["engines"].get("write") == "ollama-editorial" for snapshot in snapshots):
            config = inference.settings().model_dump()
            for snapshot in snapshots:
                snapshot["ollama"] = config

        def verify():
            latest = plans.current(slug, body.revision)
            if latest["plan"] != data["plan"]:
                raise ValueError("Engine choices changed while preparing the previews")
            media.verify_snapshot(slug, fingerprints)
        return [projection(job, body.revision) for job in queue().submit_many(slug, [spec(item) for item in snapshots], verify=verify)]

    @app.get("/api/projects/{slug}/production-v10/variant/{job_id}")
    def variant(slug: str, job_id: str):
        local_project(slug)
        job = public_result(queue(), slug, job_id)
        snapshot = job["spec"]["params"]["snapshot"]
        response = {"snapshot": snapshot, "job": projection(job, plans.state(slug)["revision"])}
        if snapshot["purpose"] == "writing" and job["status"] == "done":
            response["result"] = studio_jobs.file_path(slug, "exports", job["output"]).read_text(encoding="utf-8")
            response["notes"] = media.editorial_notes(snapshot["text"])
        return response

    @app.post("/api/projects/{slug}/production-v10/open-timeline")
    def open_timeline(slug: str, body: plans.VersionRequest):
        local_project(slug)
        if not body.approved:
            raise ValueError("Confirm that the selected variant should replace the current timeline draft")
        _, snapshot = result_snapshot(queue(), slug, body.variant)
        if not snapshot.get("timeline") or snapshot.get("intro") or snapshot.get("speech"):
            raise ValueError("This variant uses a generated stage. Retain its production manifest for editing.")
        save_timeline(slug, snapshot)
        return {"opened": True}

    @app.post("/api/projects/{slug}/production-v10/annotations", status_code=201)
    def annotate(slug: str, body: plans.Annotation):
        local_project(slug)
        with queue().lock:
            _, snapshot = result_snapshot(queue(), slug, body.variant)
            if snapshot["output_type"] != "mp4":
                raise ValueError("Annotations need a playable video preview")
            start, end = snapshot["range"]
            if not start <= body.time <= end:
                raise ValueError("Place the note inside the preview time range")
            data = plans.state(slug)
            if len(data["annotations"]) >= 1000:
                raise ValueError("This project has reached its annotation limit")
            row = body.model_dump() | {"id": uuid.uuid4().hex, "created": time.time()}
            data["annotations"].append(row)
            plans.save(slug, data)
        return row

    def submit_version(slug, snapshot):
        def verify():
            plans.current(slug, snapshot["revision"])
            media.verify_snapshot(slug, snapshot["sources"])
        return projection(queue().submit(slug, spec(snapshot), verify=verify), snapshot["revision"])

    @app.post("/api/projects/{slug}/production-v10/combine", status_code=201)
    def combine(slug: str, body: plans.Combine):
        local_project(slug)
        originals = {}
        for name in dict.fromkeys(body.model_dump().values()):
            _, originals[name] = result_snapshot(queue(), slug, name)
            if originals[name]["output_type"] != "mp4":
                raise ValueError("Choose playable video variants to combine")
        snapshot = originals[body.base]
        original = snapshot["timeline"]
        signature = lambda doc: (doc["width"], doc["height"], doc["fps"], [round(clip["duration"], 6) for clip in doc["clips"]])
        for other in originals.values():
            if signature(other["timeline"]) != signature(original) or other["sources"] != snapshot["sources"]:
                raise ValueError("Variants use different timing, frame settings, or sources")
        grade = originals[body.look]["timeline"]["look"]
        original["look"] = grade
        original["audio"] = originals[body.audio]["timeline"]["audio"]
        for clip, audio_clip in zip(original["clips"], originals[body.audio]["timeline"]["clips"]):
            if (clip["file"], clip["start"]) != (audio_clip["file"], audio_clip["start"]) and audio_clip.get("keep_audio"):
                raise ValueError("Source audio needs matching footage and trim positions")
            clip["keep_audio"] = audio_clip.get("keep_audio", False)
        other = originals[body.captions]
        original["captions"] = other["timeline"]["captions"]
        original["caption_style"] = other["timeline"]["caption_style"]
        snapshot["speech"] = other["speech"]
        snapshot["style_name"] = "Combined · " + plans.LOOK_NAMES[grade]
        snapshot["lineage"] = {"combined": body.model_dump()}
        return submit_version(slug, snapshot)

    @app.post("/api/projects/{slug}/production-v10/revise", status_code=201)
    def revise(slug: str, body: plans.Revision):
        local_project(slug)
        _, snapshot = result_snapshot(queue(), slug, body.variant)
        if snapshot["output_type"] != "mp4":
            raise ValueError("Choose a playable video preview for a timed revision")
        if snapshot.get("speech") and not snapshot["timeline"]["captions"]:
            raise ValueError("Save the approved transcript as editable captions before revising a timed range")
        media.replace_caption(snapshot, body.start, body.end, body.caption)
        snapshot["lineage"] = {"revision": body.model_dump()}
        snapshot["style_name"] += " · Revised"
        return submit_version(slug, snapshot)

    @app.post("/api/projects/{slug}/production-v10/final", status_code=201)
    def final(slug: str, body: plans.VersionRequest):
        local_project(slug)
        if not body.approved:
            raise ValueError("Approve a finished preview before final export")
        job, snapshot = result_snapshot(queue(), slug, body.variant)
        snapshot["final"] = True
        snapshot["approval"] = {"preview": job["id"], "at": time.time(), "source": "local Studio approval"}
        # Text review is a real approval of the shown draft, not a request for a second model answer.
        if snapshot["purpose"] == "writing":
            snapshot["text"] = studio_jobs.file_path(slug, "exports", job["output"]).read_text(encoding="utf-8")
            snapshot["engines"]["write"] = "studio-editorial"
        return submit_version(slug, snapshot)
