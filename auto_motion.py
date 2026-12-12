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
import motion_components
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
                         "fit": b.fit, "layout": b.layout, "transition": b.transition, "first": b.first, "last": b.last, "reason": f'B-roll {b.file} over "{" ".join(w["word"].strip() for w in covered)[:80]}" '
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


def caption_band(edit):
    """The part of the output frame (top, bottom as 0-1) where captions are drawn, or None."""
    c, height = edit.settings.captions, edit.settings.height
    if c.mode == "off":
        return None
    if c.position == "lower":
        return max(0, (height - c.margin - 2.5 * c.size) / height), min(1, (height - c.margin + .5 * c.size) / height)
    if c.position == "upper":
        return max(0, (c.margin - .5 * c.size) / height), min(1, (c.margin + 2.5 * c.size) / height)
    return .5 - 1.5 * c.size / height, .5 + 1.5 * c.size / height


def presenter_cells(matte, start, end, edit, camera=None):
    """Grid cells of the output frame as (x, y, presenter) over a source-time window. A cell counts as presenter when
    the matte covers at least 30 % of it in any sampled frame of the window, so a hand passing through counts."""
    rows = [f for f in matte["frames"] if start - .1 <= f["t"] <= end + .1 and f.get("grid")]
    if not rows:
        return []
    n = matte["grid"]
    rows = rows[::max(1, len(rows) // 40)]
    peak = [max(int(f["grid"][k]) for f in rows) for k in range(n * n)]
    cam = auto_vision.at(camera, (start + end) / 2) if camera else None
    cells = []
    for k, share in enumerate(peak):
        r, c = divmod(k, n)
        x, y = auto_vision.to_output(((c + .5) / n, (r + .5) / n), matte["display"], edit.settings, cam)
        if 0 < x < 1 and 0 < y < 1:  # cells cropped out of the output frame are clamped to its edge
            cells.append((x, y, share >= 3))
    return cells


def covered_share(cells, box):
    x, y, w, h = box
    inside = [p for cx, cy, p in cells if x <= cx <= x + w and y <= cy <= y + h]
    return sum(inside) / len(inside) if inside else 0.


def place(edit, graphic, face, body=None):
    """Where a graphic goes: your box, or its default box moved off the presenter's face, body and hands and the captions.
    face is the presenter's centre in the output frame (0-1) or None; body is presenter_cells() for the graphic's window
    when the edit has a presenter matte. Returns (box, note)."""
    if graphic.box:
        return list(graphic.box), "placed by you" + (", behind the presenter" if graphic.behind else "")
    x, y, w, h = motion_components.BOXES[graphic.component.kind]
    if (w, h) == (1, 1) or graphic.behind:
        return [x, y, w, h], "behind the presenter" if graphic.behind else "full frame"
    blocked = []
    if face:  # a generous face box: in a vertical crop a face spans roughly a fifth of the width
        blocked.append((face[1] - .14, face[1] + .14, f"the face at {face[0]:.0%}, {face[1]:.0%}"))
    band = caption_band(edit)
    if band:
        blocked.append((band[0], band[1], "the captions"))
    def hits(top):
        found = [why for a, b, why in blocked if top < b and top + h > a]
        if body and covered_share(body, (x, top, w, h)) > .05:
            found.append("the presenter's body and hands (matte)")
        return found
    if body:
        blocked.append((-1, -1, "the presenter's body and hands (matte)"))  # named in the note even when clear
    if not hits(y):
        return [x, y, w, h], "default place, clear of " + (" and ".join(why for _, _, why in blocked) or "nothing to avoid")
    for top in sorted((t / 100 for t in range(2, int((1 - h) * 100) + 1)), key=lambda t: abs(t - y)):
        if not hits(top):
            return [x, round(top, 3), w, h], f"moved to {top:.0%} from the top to keep clear of " + " and ".join(hits(y))
    # No room at full size: shrink it (keeping its shape, down to 60%) into the largest clear gap.
    edges = sorted([(.02, .02)] + [(max(.02, a), min(.98, b)) for a, b, _ in blocked] + [(.98, .98)])
    gaps, reach = [], .02
    for a, b in edges:
        if a - reach > 0:
            gaps.append((reach, a))
        reach = max(reach, b)
    top, bottom = max(gaps, key=lambda g: g[1] - g[0], default=(0, 0))
    scale = min(1, (bottom - top - .02) / h)
    nw, nh = round(w * scale, 3), round(h * scale, 3)
    if scale >= .6 and not (body and covered_share(body, (x + (w - nw) / 2, top + .01, nw, nh)) > .05):
        return ([round(x + (w - nw) / 2, 3), round(top + .01, 3), nw, nh],
                f"shrunk to {scale:.0%} at {top + .01:.0%} from the top to keep clear of " + " and ".join(hits(y)))
    if body:  # the least covered place when nothing is clear
        # Anywhere in the frame, then smaller (to 60 %, same shape): clear of face and captions first, then least body.
        best = None
        for scale in (1, .9, .8, .7, .6):
            sw, sh = round(w * scale, 3), round(h * scale, 3)
            bands = lambda t: any(t < b and t + sh > a for a, b, _ in blocked)
            spots = [(i / 100, t / 100) for i in range(2, max(3, int((1 - sw) * 100)), 2) for t in range(2, int((1 - sh) * 100) + 1, 2)]
            left, top = min(spots, key=lambda q: (bands(q[1]), round(covered_share(body, (q[0], q[1], sw, sh)), 2),
                                                  abs(q[1] - y) + abs(q[0] - x)))
            share = covered_share(body, (left, top, sw, sh))
            best = best or ([left, round(top, 3), sw, sh], share)
            if share <= .05 and not bands(top):
                size = "" if scale == 1 else f", shrunk to {scale:.0%}"
                return [left, round(top, 3), sw, sh], f"moved to {left:.0%}, {top:.0%}{size} to keep clear of the presenter's body and hands"
        return best[0], f"least overlap with the presenter at {best[0][0]:.0%}, {best[0][1]:.0%} ({best[1]:.0%} of the box)"
    return [x, y, w, h], "no clear place; overlaps " + " and ".join(hits(y))


SLIDE = .4  # seconds for a B-roll or split-screen slide in and out


def events(edit, analysis, result, tracking=None, camera=None, matte=None):
    m = edit.motion
    subject = (m.subject_x, m.subject_y) if m.subject_x is not None and m.subject_y is not None else None
    removed = set(result["removed_words"])
    source = {w["i"]: w for w in analysis["words"]}
    kept = auto_editor.remap([w for w in analysis["words"] if w["i"] not in removed], result["keeps"])
    after = {a["i"]: b for a, b in zip(kept, kept[1:])}
    total = result["output_seconds"]
    heading_end = min(m.heading_seconds, total) if m.heading.strip() else 0
    broll = windows(edit, kept, total, heading_end)
    band = caption_band(edit)
    for row in broll:
        if row["layout"] == "split":  # the presenter half sits away from the captions, centred on the tracked face
            row["presenter"] = "top" if not band or band[0] >= .5 else "bottom"
            spot = auto_vision.anchor(tracking, source[row["first"]]["start"], source.get(row["last"], source[row["first"]])["end"],
                                      edit.settings, camera, subject) if tracking and row["first"] in source else None
            row["face_y"] = round(spot["anchor_y"] if spot else m.anchor_y, 3)
            row["reason"] += (f'; split screen, presenter in the {row["presenter"]} half centred at {row["face_y"]:.0%}'
                              + (f' ({spot["tracked"]})' if spot else " (manual subject point)"))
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
    graphics, warnings = [], []
    for number, g in enumerate(m.graphics):
        w = next((k for k in kept if k["i"] >= g.first), None)
        if not w or source.get(g.first) is None or w["start"] >= total - .3:
            warnings.append(f"Graphic {g.component.kind} at word {g.first} is after the end of the edit")
            continue
        seconds = round(min(g.seconds, total - w["start"]), 3)
        spot = auto_vision.anchor(tracking, source[w["i"]]["start"], source[w["i"]]["start"] + seconds, edit.settings, camera, subject) \
            if tracking else None
        body = presenter_cells(matte, source[w["i"]]["start"], source[w["i"]]["start"] + seconds, edit, camera) if matte else None
        box, note = place(edit, g, (spot["anchor_x"], spot["anchor_y"]) if spot else None, body)
        graphics.append({"index": number, "component": g.component.model_dump(), "start": w["start"], "seconds": seconds, "box": box, "behind": g.behind,
                         "reason": f'{g.component.kind} on "{text(w)}" at {w["start"]:.2f}s (source {source[w["i"]]["start"]:.2f}s)'
                                   + ("" if w["i"] == g.first else f"; word {g.first} was cut, so it starts on the next spoken word") + "; " + note})
    sounds += [{"kind": "pop", "at": row["start"], "reason": f'Graphic {row["component"]["kind"]} at {row["start"]:.2f}s'}
               for row in graphics if row["component"]["kind"] != "waves"]
    spaced = []
    for row in sorted(sounds, key=lambda row: row["at"]):  # cues closer than 0.35 s would smear together
        if not spaced or row["at"] - spaced[-1]["at"] >= .35:
            spaced.append(row)
    sounds = spaced[:MAX_SOUNDS] if m.sfx else []
    return {"zooms": zooms, "cards": cards, "heading": heading, "sounds": sounds, "broll": broll, "total": total,
            "graphics": graphics, "graphic_warnings": warnings}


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
        tracks.append({"file": name, "offset": round(row["at"], 3), "gain": .35, "bus": "effects"})
    for row in plan.get("graphics", []):
        bx, by, bw, bh = row["box"]
        width, height = max(2, round(w * bw / 2) * 2), max(2, round(h * bh / 2) * 2)
        spec = {"kind": "component", "component": row["component"], "seconds": row["seconds"], "width": width, "height": height}
        name = asset_name("motion-graphic", spec) + ".webm"
        graphics.append(spec | {"name": name})
        overlays.append({"file": name, "x": round(w * bx), "y": round(h * by), "width": width, "height": height,
                         "offset": row["start"], "duration": max(.2, row["seconds"]), "opacity": 1, **({"behind": True} if row.get("behind") else {})})
    unique = list({row["name"]: row for row in graphics}.values())
    for row in plan["broll"]:
        split = row.get("layout") == "split"
        half = h // 2 // 2 * 2
        overlays.append({"file": row["file"], "x": 0, "y": (h - half if row.get("presenter") == "top" else 0) if split else 0, "width": w,
                         "height": half if split else h, "offset": row["start"], "duration": max(.2, row["seconds"]), "opacity": 1,
                         "fit": row["fit"], **({"slide": SLIDE} if row.get("transition") == "slide" else {})})
    zoom = {"anchor_x": m.anchor_x, "anchor_y": m.anchor_y, "events": plan["zooms"]} if plan["zooms"] else None
    return unique, overlays, tracks, zoom


def on_beat(plan, beat, minimum):
    """Start zooms, cards, B-roll, graphics and their sound cues on the nearest music beat, up to 0.25 s early or 0.1 s late."""
    import beats
    total, moved = plan["total"], 0
    for key in ("zooms", "cards", "broll", "graphics"):
        for row in plan[key]:
            target = beats.snap(beat, row["start"], minimum=minimum)
            shift = round(max(-row["start"], min(target - row["start"], total - row.get("end", row["start"] + row.get("seconds", 0)))), 3)
            if shift:
                row["start"] = round(row["start"] + shift, 3)
                if "end" in row:
                    row["end"] = round(row["end"] + shift, 3)
                if "reason" in row:
                    row["reason"] += f"; on the beat ({shift:+.2f} s)"
                moved += 1
    for row in plan["sounds"]:
        row["at"] = round(beats.snap(beat, row["at"], minimum=minimum), 3)
    return moved


def apply(project, edit, analysis, result, built):
    """Add the motion layers whose files exist; report the rest as missing."""
    tracking = None
    if edit.tracking:
        tracking = auto_editor.read_analysis(project, edit.tracking, kind="auto-track")
        if tracking["source"] != edit.source:
            tracking = None
    matte = None
    if edit.matte:
        matte = auto_editor.read_analysis(project, edit.matte, kind="auto-matte")
        if matte["source"] != edit.source:
            matte = None
    path, plan_camera = framing(edit, tracking)
    plan = events(edit, analysis, result, tracking, path, matte)
    plan["camera"] = plan_camera
    if result.get("beat") and result["beat"]["confidence"] >= edit.motion.beat_min:
        result["beat"]["effects"] = on_beat(plan, auto_editor.music_beat(project, edit), edit.motion.beat_min)
    if path and edit.settings.framing == "fill":
        display = tracking["display"] if tracking else analysis["orientation"]["display"]
        built = built | {"clips": [clip | {"follow": auto_vision.crop_path(path, display, edit.settings, clip["start"], clip["duration"])}
                                   for clip in built["clips"]]}
    folder = studio.directory(studio.existing(project), "source")
    absent = [row["file"] for row in plan["broll"] if not production.local_file(folder, row["file"]).is_file()]
    plan["broll"] = [row for row in plan["broll"] if row["file"] not in absent]
    for row in list(plan["graphics"]):
        lost = [name for name in motion_components.IMAGES(auto_editor.Graphic.model_validate({"component": row["component"], "first": 0}).component)
                if not production.local_file(folder, name).is_file()]
        if lost:
            plan["graphics"].remove(row)
            plan["graphic_warnings"].append(f"Graphic {row['component']['kind']} left out: {', '.join(lost)} is not in the project")
    if any(row["behind"] for row in plan["graphics"]):
        if matte:  # the timeline cuts this matte like the footage and lays the presenter back over the graphic
            name = Path(edit.matte).stem + ".matte.mkv"
            target = production.local_file(folder, name)
            if not target.is_file():
                shutil.copyfile(production.local_file(studio.directory(studio.existing(project), "exports"), edit.matte + ".matte.mkv"), target)
            built = built | {"clips": [clip | {"matte": name} if clip["file"] == edit.source else clip for clip in built["clips"]]}
        else:
            for row in plan["graphics"]:
                if row["behind"]:
                    row["behind"] = False
                    plan["graphic_warnings"].append(f"Graphic {row['component']['kind']} is drawn in front: find the presenter matte "
                                                    "to put it behind the presenter")
    files, overlays, tracks, zoom = layout(edit, plan)
    missing = [row for row in files if not production.local_file(folder, row["name"]).is_file()]
    names = {row["name"] for row in missing}
    plan["warnings"] = [f"B-roll file {name} is no longer in the project" for name in absent] + plan.pop("graphic_warnings", [])
    # B-roll first so text graphics draw above it.
    order = sorted(overlays, key=lambda row: "fit" not in row)
    built = built | {"overlays": [row for row in order if row["file"] not in names][:16],
                     "audio": [row for row in tracks if row["file"] not in names]}
    if zoom:
        built["zoom"] = zoom
    splits = [{"start": row["start"], "end": row["end"], "face_y": row["face_y"], "presenter": row["presenter"],
               **({"slide": SLIDE} if row.get("transition") == "slide" else {})}
              for row in plan["broll"] if row.get("layout") == "split"]
    if splits:
        built["splits"] = splits
    m = edit.motion
    if m.music:
        if production.local_file(folder, m.music).is_file():
            built["audio"] = built["audio"] + [{"file": m.music, "offset": 0, "gain": 1, "bus": "music", "fade_in": 1, "fade_out": 2}]
        else:
            plan["warnings"].append(f"Music file {m.music} is not in the project")
    built["mix"] = {"voice_db": 0, "music_db": m.music_db, "effects_db": m.effects_db, "clean_voice": m.clean_voice, "duck": m.duck,
                    "stems": m.stems}
    if m.master:
        built["master"] = {"lufs": m.lufs, "true_peak": m.true_peak}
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
            elif spec["kind"] == "component":
                parsed = auto_editor.Graphic.model_validate({"component": spec["component"], "first": 0}).component
                for image in motion_components.IMAGES(parsed):  # only project files, copied beside the composition
                    shutil.copy(production.local_file(folder, image), work / image)
                font = motion_components.FONTS[parsed.font]
                if font:
                    shutil.copy(Path(__file__).resolve().parent / "assets" / "fonts" / font, work / font)
                (work / "index.html").write_text(motion_components.composition(parsed, spec["width"], spec["height"], spec["seconds"]),
                                                 encoding="utf-8")
                temp = work / "graphic.webm"
                timing = local_engines.hyperframes_render(work, temp, fmt="webm", fps=30)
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
