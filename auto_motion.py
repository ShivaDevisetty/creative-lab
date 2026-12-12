"""Speech-synchronized motion for the Auto Video Editor.

Emphasized words drive keyword zooms around a tracked face or a manual subject anchor, kinetic keyword cards and an opening
heading rendered with HyperFrames, and sound cues placed on those events. The final mix can be
loudness-normalized. Every event records its reason, output time and source time. Graphics are
Studio-generated HTML with escaped text and the Studio CSP; no user HTML or script is rendered.
"""
import hashlib
import html
import json
import re
import shutil
import tempfile
from pathlib import Path

import auto_editor
import auto_vision
import execution
import local_engines
import production
import studio
import v9_media

VERSION = 1
MAX_CARDS = 6
MAX_SOUNDS = 12
CARD_SECONDS = 1.2
STOP = set("a an and are as at be but by do for from had has have he her his i if in into is it its me my no not of on "
           "or our she so than that the their them then there these they this to us was we were what when which who "
           "will with you your".split())


def text(word):
    return re.sub(r"^[^\w]+|[^\w]+$", "", word["word"].strip())


def norm(value):
    return re.sub(r"[^a-z0-9]", "", value.lower())


def hook_check(hook, words):
    """Content words and numbers in a hook that the transcript does not contain."""
    said = {norm(w["word"]) for w in words}
    said |= {value[:-1] for value in said if value.endswith("s")}
    missing = []
    for token in re.findall(r"[\w'’]+", hook):
        key = norm(token)
        if key and (key.isdigit() or key not in STOP) and key not in said and key.rstrip("s") not in said:
            missing.append(token)
    return missing


def suggest_hook(words, limit=8):
    """The opening sentence, trimmed to at most eight words: no new wording, so no new claims."""
    first = []
    for word in words:
        first.append(word["word"].strip())
        if re.search(r"[.!?]$", first[-1]) or len(first) >= limit:
            break
    return " ".join(first).rstrip(".,;:")


def label(w, following):
    """Card text: a number keeps the word it counts ("3 STEPS")."""
    word = text(w)
    if word.replace(",", "").replace(".", "").isdigit() and following and norm(text(following)) not in STOP:
        word += " " + text(following)
    return word.upper()


def windows(edit, kept, total, after=0):
    """Output-time windows of B-roll placements, from the words they cover that survive the cut.
    They start after the opening heading so it is never hidden."""
    rows = []
    for b in edit.broll:
        covered = [w for w in kept if b.first <= w["i"] <= b.last]
        if not covered:
            continue
        start = max(covered[0]["start"], after)
        end = min(total, max(covered[-1]["end"], start + 1.5), start + 5)
        if end - start >= .5:
            rows.append({"file": b.file, "start": round(start, 3), "end": round(end, 3), "seconds": round(end - start, 3),
                         "fit": b.fit, "reason": f'B-roll {b.file} over "{" ".join(w["word"].strip() for w in covered)[:80]}" '
                                                 f'at {start:.2f}s (source {b.first}-{b.last}): {b.reason}'})
    return rows


def framing(edit, tracking):
    """The fill crop's camera path in source coordinates, with evidence. None keeps the centred crop."""
    m = edit.motion
    if m.reframe == "manual":
        return [(0, m.frame_x, m.frame_y)], {"mode": "manual", "point": [m.frame_x, m.frame_y]}
    if m.reframe == "centre" or not tracking:
        return None, {"mode": "centre"}
    subject = (m.subject_x, m.subject_y) if m.subject_x is not None and m.subject_y is not None else None
    path, evidence = auto_vision.camera(tracking, subject)
    return path, {"mode": "follow" if path else "centre", **evidence}


def events(edit, analysis, result, tracking=None, camera=None):
    m = edit.motion
    subject = (m.subject_x, m.subject_y) if m.subject_x is not None and m.subject_y is not None else None
    removed = set(result["removed_words"])
    source = {w["i"]: w for w in analysis["words"]}
    kept = auto_editor.remap([w for w in analysis["words"] if w["i"] not in removed], result["keeps"])
    after = {a["i"]: b for a, b in zip(kept, kept[1:])}
    total = result["output_seconds"]
    heading_end = min(m.heading_seconds, total) if m.heading.strip() else 0
    broll = windows(edit, kept, total, heading_end)
    covered = lambda a, b: any(a < row["end"] and b > row["start"] for row in broll if row["fit"] == "cover")
    chosen = sorted((w for w in kept if w["i"] in set(m.emphasis) and text(w)), key=lambda w: w["start"])
    zooms, cards, sounds, last_zoom, last_card = [], [], [], -1e9, -1e9
    for w in chosen:
        where = f'"{text(w)}" at {w["start"]:.2f}s (source {source[w["i"]]["start"]:.2f}s)'
        a, b = max(0, w["start"] - .1), min(total, w["end"] + 1.0)
        # A zoom under full-frame B-roll is invisible, so it is skipped.
        if m.zoom and w["start"] - last_zoom >= m.min_gap and w["start"] < total - .3 and not covered(a, b):
            zoom = {"start": round(a, 3), "end": round(b, 3), "scale": m.zoom_scale, "reason": "Keyword " + where}
            spot = auto_vision.anchor(tracking, source[w["i"]]["start"] - .1, source[w["i"]]["end"] + 1, edit.settings,
                                      camera, subject) if tracking and m.anchor == "auto" else None
            if spot:
                zoom |= {"anchor_x": spot["anchor_x"], "anchor_y": spot["anchor_y"], "reason": zoom["reason"] + "; centred on " + spot["tracked"]}
            zooms.append(zoom)
            sounds.append({"kind": "whoosh", "at": a, "reason": "Zoom on " + where})
            last_zoom = a
        if m.cards and len(cards) < MAX_CARDS and w["start"] >= heading_end and w["start"] - last_card >= CARD_SECONDS + .2 \
                and total - w["start"] >= .5 and not covered(w["start"], w["start"] + CARD_SECONDS):
            cards.append({"text": label(w, after.get(w["i"])), "start": w["start"],
                          "seconds": round(min(CARD_SECONDS, total - w["start"]), 3), "reason": "Keyword card " + where})
            sounds.append({"kind": "pop", "at": w["start"], "reason": "Card " + where})
            last_card = w["start"]
    sounds += [{"kind": "whoosh", "at": row["start"], "reason": "Entry of " + row["file"]} for row in broll]
    heading = None
    if heading_end:
        heading = {"text": m.heading.strip(), "start": 0, "seconds": round(heading_end, 3), "reason": "Opening heading",
                   "unsupported_words": hook_check(m.heading, analysis["words"])}
        sounds.append({"kind": "impact", "at": .05, "reason": "Opening heading"})
    spaced = []
    for row in sorted(sounds, key=lambda row: row["at"]):  # cues closer than 0.35 s would smear together
        if not spaced or row["at"] - spaced[-1]["at"] >= .35:
            spaced.append(row)
    sounds = spaced[:MAX_SOUNDS] if m.sfx else []
    return {"zooms": zooms, "cards": cards, "heading": heading, "sounds": sounds, "broll": broll, "total": total}


def suggest_emphasis(analysis, removed, limit=None):
    """Measured choice of words to emphasize: numbers, repeated topic words, long words and words spoken
    louder than their phrase. Returns indices with the evidence for each."""
    words = [w for w in analysis["words"] if w["i"] not in removed]
    counts = {}
    for w in words:
        counts[norm(text(w))] = counts.get(norm(text(w)), 0) + 1
    loud = {}
    for group in auto_editor.phrases(words):
        levels = sorted(w["db"] for w in group if w.get("db") is not None)
        for w in group:
            if levels and w.get("db") is not None:
                loud[w["i"]] = w["db"] - levels[len(levels) // 2]
    scored = []
    for w in words:
        key = norm(text(w))
        if (len(key) < 3 and not key.isdigit()) or key in STOP or key in auto_editor.FILLERS:
            continue
        score, why = 1.0, []
        if key.isdigit():
            score += 3; why.append("number")
        if counts[key] >= 2:
            score += 1; why.append(f"said {counts[key]} times")
        if len(key) >= 7:
            score += .5; why.append("long word")
        if loud.get(w["i"], 0) >= 2:
            score += 2; why.append(f"{loud[w['i']]:+.1f} dB above its phrase")
        if w["word"].rstrip()[-1:] in ".!?":
            score += .5; why.append("ends a sentence")
        if why:
            scored.append((score, w, why))
    limit = limit or max(1, min(10, round(analysis["duration"] / 6)))
    picked, used = [], set()
    for score, w, why in sorted(scored, key=lambda row: -row[0]):
        key = norm(text(w))
        if key in used or any(abs(w["start"] - p["start"]) < 2.5 for p, _, _ in picked):
            continue
        picked.append((w, score, why))
        used.add(key)
        if len(picked) >= limit:
            break
    return [{"i": w["i"], "word": text(w), "score": score, "evidence": ", ".join(why)}
            for w, score, why in sorted(picked, key=lambda row: row[0]["start"])]


def asset_name(prefix, spec):
    return f"{prefix}-{hashlib.sha256(json.dumps(spec | {'v': VERSION}, sort_keys=True).encode()).hexdigest()[:12]}"


def layout(edit, plan):
    """Graphic and sound files with their placement. Text sits opposite the captions, away from the subject anchor."""
    s, m = edit.settings, edit.motion
    w, h = s.width, s.height
    upper = s.captions.position != "upper"
    graphics, overlays, tracks = [], [], []
    for kind, row in [("heading", plan["heading"])] * bool(plan["heading"]) + [("card", row) for row in plan["cards"]]:
        height = round(h * (.26 if kind == "heading" else .14) / 2) * 2
        spec = {"kind": kind, "text": row["text"], "seconds": row["seconds"], "width": w, "height": height,
                "color": s.captions.color, "highlight": s.captions.highlight, "outline": s.captions.outline}
        name = asset_name("motion-" + kind, spec) + ".webm"
        graphics.append(spec | {"name": name})
        y = round(h * .07) if upper else round(h * .62)
        overlays.append({"file": name, "x": 0, "y": min(y, h - height), "width": w, "height": height,
                         "offset": row["start"], "duration": max(.2, row["seconds"]), "opacity": 1})
    for row in plan["sounds"]:
        spec = {"kind": row["kind"], "seconds": .6}
        name = asset_name("sfx-" + row["kind"], spec) + ".wav"
        if name not in {g["name"] for g in graphics}:
            graphics.append(spec | {"name": name})
        tracks.append({"file": name, "offset": round(row["at"], 3), "gain": .35})
    unique = list({row["name"]: row for row in graphics}.values())
    for row in plan["broll"]:
        overlays.append({"file": row["file"], "x": 0, "y": 0, "width": w, "height": h, "offset": row["start"],
                         "duration": max(.2, row["seconds"]), "opacity": 1, "fit": row["fit"]})
    zoom = {"anchor_x": m.anchor_x, "anchor_y": m.anchor_y, "events": plan["zooms"]} if plan["zooms"] else None
    return unique, overlays, tracks, zoom


def apply(project, edit, analysis, result, built):
    """Add the motion layers whose files exist; report the rest as missing."""
    tracking = None
    if edit.tracking:
        tracking = auto_editor.read_analysis(project, edit.tracking, kind="auto-track")
        if tracking["source"] != edit.source:
            tracking = None
    path, plan_camera = framing(edit, tracking)
    plan = events(edit, analysis, result, tracking, path)
    plan["camera"] = plan_camera
    if path and edit.settings.framing == "fill":
        display = tracking["display"] if tracking else analysis["orientation"]["display"]
        built = built | {"clips": [clip | {"follow": auto_vision.crop_path(path, display, edit.settings, clip["start"], clip["duration"])}
                                   for clip in built["clips"]]}
    folder = studio.directory(studio.existing(project), "source")
    absent = [row["file"] for row in plan["broll"] if not production.local_file(folder, row["file"]).is_file()]
    plan["broll"] = [row for row in plan["broll"] if row["file"] not in absent]
    files, overlays, tracks, zoom = layout(edit, plan)
    missing = [row for row in files if not production.local_file(folder, row["name"]).is_file()]
    names = {row["name"] for row in missing}
    plan["warnings"] = [f"B-roll file {name} is no longer in the project" for name in absent]
    # B-roll first so text graphics draw above it.
    order = sorted(overlays, key=lambda row: "fit" not in row)
    built = built | {"overlays": [row for row in order if row["file"] not in names][:16],
                     "audio": [row for row in tracks if row["file"] not in names]}
    if zoom:
        built["zoom"] = zoom
    if edit.motion.master:
        built["master"] = {"lufs": -14}
    return built, plan | {"files": files, "missing": missing}


# ---------------------------------------------------------------- rendering

def composition(spec):
    """Studio-authored HyperFrames HTML; text is escaped and the CSP blocks every network request."""
    words = html.escape(spec["text"]).split()
    w, h, seconds = spec["width"], spec["height"], spec["seconds"]
    out = max(.05, seconds - .3)
    if spec["kind"] == "heading":
        size = int(min(h * .34, w * 1.7 / max(8, len(spec["text"]) * .62)))
        body = " ".join(f'<span class="word" style="animation-delay:{i * .12:.2f}s">{word}</span>' for i, word in enumerate(words))
        style = (f"#text {{ font-size: {size}px; font-weight: 900; color: {spec['color']}; line-height: 1.05; padding: 0 6%;"
                 f" -webkit-text-stroke: {max(2, size // 22)}px {spec['outline']}; }}"
                 ".word { display: inline-block; animation: rise .45s cubic-bezier(.2,.9,.3,1.25) both; }"
                 "@keyframes rise { from { transform: translateY(40%) scale(.6); opacity: 0; } to { transform: none; opacity: 1; } }")
    else:
        size = int(min(h * .5, w * 1.5 / max(6, len(spec["text"]) * .7)))
        body = f'<span class="card">{" ".join(words)}</span>'
        style = (f".card {{ display: inline-block; font-size: {size}px; font-weight: 900; color: {spec['outline']};"
                 f" background: {spec['highlight']}; padding: .08em .4em; border-radius: .25em;"
                 " animation: pop .3s cubic-bezier(.2,.9,.3,1.4) both; }"
                 "@keyframes pop { from { transform: scale(.3) rotate(-4deg); opacity: 0; } to { transform: none; opacity: 1; } }")
    return f"""<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{local_engines.CSP}">
<style>
html, body {{ margin: 0; background: transparent; }}
#stage {{ position: relative; width: {w}px; height: {h}px; overflow: hidden; font-family: Arial, sans-serif; }}
#text {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; text-align: center;
        flex-wrap: wrap; gap: 0 .25em; animation: leave .3s ease-in {out:.2f}s both; }}
@keyframes leave {{ from {{ opacity: 1; }} to {{ opacity: 0; }} }}
{style}
</style></head>
<body>
<div id="stage" data-composition-id="studio-{spec['kind']}" data-no-timeline data-start="0" data-duration="{seconds}" data-width="{w}" data-height="{h}">
  <div id="text" class="clip" data-start="0" data-duration="{seconds}" data-track-index="0">{body}</div>
</div>
</body></html>
"""


def render(project, params, out, progress):
    """Queue worker: render missing graphics and sound cues into the project's source folder."""
    folder = studio.directory(studio.existing(project), "source")
    report = {"version": 1, "kind": "auto-motion", "rendered": [], "reused": []}
    files = params["files"]
    for index, spec in enumerate(files):
        target = production.local_file(folder, spec["name"])
        if target.is_file():
            report["reused"].append(spec["name"])
            continue
        progress(index, len(files), "Rendering " + spec["name"])
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            if spec["name"].endswith(".wav"):
                temp, timing = work / "cue.wav", None
                v9_media.sound([{"kind": spec["kind"], "at": 0, "duration": spec["seconds"], "pan": 0, "gain": .8}],
                               spec["seconds"] + .05, 7, temp)
            else:
                (work / "index.html").write_text(composition(spec), encoding="utf-8")
                temp = work / "graphic.webm"
                timing = local_engines.hyperframes_render(work, temp, fmt="webm", fps=30)
            if target.exists():
                continue
            shutil.move(str(temp), str(target))
        report["rendered"].append({"name": spec["name"], **({"render": timing} if timing else {})})
    with out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
