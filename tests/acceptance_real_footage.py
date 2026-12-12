"""Local acceptance for the Auto Video Editor on licensed real talking-head footage.

Not run in CI. Needs: the four Wikimedia Commons clips and six stills listed in
.local-runtime/fixtures/real/provenance.json and .local-runtime/fixtures/real/broll/provenance.json (public domain,
CC0 or CC BY), the approved Faster Whisper model, the approved YuNet model, Ollama with qwen3:4b and gemma3:4b
(STUDIO_LOCAL_INFERENCE=1), HyperFrames, and FFmpeg. Projects real-acceptance-<clip> are created by
the preparation step (transcription and tracking) and reused here.

Every expectation is written down before the run and recorded as passed or failed; nothing is asserted away. Results go
to .local-runtime/evidence/auto-editor-real.json, outside Git.
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import auto_ai  # noqa: E402
import auto_broll  # noqa: E402
import auto_editor as ae  # noqa: E402
import auto_motion  # noqa: E402
import auto_styles  # noqa: E402
import auto_vision as av  # noqa: E402
import execution  # noqa: E402
import local_engines  # noqa: E402
import studio_api  # noqa: E402

REAL = ROOT / ".local-runtime" / "fixtures" / "real"
DB = ROOT / ".local-runtime" / "e2e" / "real.sqlite3"
EVIDENCE = ROOT / ".local-runtime" / "evidence" / "auto-editor-real.json"
CLIPS = {"navy": "navy-commander", "afn": "afn-radio-interview", "niosh": "niosh-liz", "wikimania": "wikimania-free-knowledge"}
STILLS = {"navy": ["ship.jpg", "spring-festival.jpg", "lab.jpg", "chart.jpg", "beach.jpg", "classroom.jpg"],
          "niosh": ["ship.jpg", "spring-festival.jpg", "lab.jpg", "chart.jpg", "beach.jpg", "classroom.jpg"]}
LOG = []


def keep(evidence):
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text(json.dumps(evidence, indent=1, ensure_ascii=False), encoding="utf-8")


def note(*parts):
    line = time.strftime("%H:%M:%S ") + " ".join(str(p) for p in parts)
    LOG.append(line)
    print(line, flush=True)


def timed(fn):
    started = time.perf_counter()
    value = fn()
    return value, round(time.perf_counter() - started, 2)


def finished(client, response, timeout=1800):
    """Wait for a job queued through a route; returns its report path in exports and the seconds it took."""
    assert response.status_code == 201, response.text
    job, started = response.json()["id"], time.perf_counter()
    while time.perf_counter() - started < timeout:
        row = next(j for j in client.get("/api/jobs").json() if j["id"] == job)
        if row["status"] in {"done", "failed", "cancelled"}:
            assert row["status"] == "done", row.get("error")
            return Path(row["output"]), round(time.perf_counter() - started, 2)
        time.sleep(1)
    raise TimeoutError(job)


class Clip:
    def __init__(self, client, key):
        self.client, self.key, self.name = client, key, CLIPS[key]
        self.slug = "real-acceptance-" + self.name.split("-")[0]
        self.project = ROOT / "projects" / self.slug
        self.url = f"/api/projects/{self.slug}/auto-editor"
        self.analysis = json.loads((self.project / "exports" / f"auto-analysis-{self.name}.json").read_text(encoding="utf-8"))
        self.rows = auto_ai.sentence_rows(self.analysis["words"])
        self.words = {w["i"]: w for w in self.analysis["words"]}
        stored = client.get(self.url).json()
        base = ae.Edit(source=self.name + ".webm", analysis=f"auto-analysis-{self.name}.json", tracking=f"auto-track-{self.name}.json",
                       settings=ae.Settings(width=1080, height=1920), motion=ae.Motion(cards=True, sfx=True))
        self.stored = self.save(base.model_dump(), stored["revision"])
        self.base = self.stored

    def save(self, edit, revision=None):
        response = self.client.put(self.url, json={"revision": self.stored["revision"] if revision is None else revision, "edit": edit})
        assert response.status_code == 200, response.text
        self.stored = response.json()
        return self.stored

    def sentence(self, n):
        return self.rows[n]

    def plan(self):
        return self.client.post(self.url + "/plan", json=self.stored).json()

    def output_time(self, source_t):
        offset = 0.0
        for a, b in self.plan()["plan"]["keeps"]:
            if a <= source_t <= b:
                return offset + source_t - a
            offset += b - a
        raise ValueError(f"{source_t} is cut from the edit")


# ---------------------------------------------------------------- checks on a proposal

def covers(ranges, a, b, slack=.35):
    return any(r["start"] <= a + slack and r["end"] >= b - slack for r in ranges)


def emphasized(clip, out, *texts):
    words = [clip.words[i]["word"].lower() for i in out["edit"]["motion"]["emphasis"]]
    return any(t in w for w in words for t in texts)


def emphasized_between(clip, out, a, b):
    return any(a - .1 <= clip.words[i]["start"] <= b + .1 for i in out["edit"]["motion"]["emphasis"])


def broll_over(clip, out, file, *texts):
    for row in out["edit"]["broll"]:
        spoken = " ".join(clip.words[i]["word"].lower() for i in range(row["first"], row["last"] + 1) if i in clip.words)
        if row["file"] == file and any(t in spoken for t in texts):
            return True
    return False


def clause_status(out, part):
    row = next((c for c in out["coverage"] if part.lower() in c["clause"].lower()), None)
    return row["status"] if row else "missing"


def requirement_cases(clips):
    n, a, ni, w = clips["navy"], clips["afn"], clips["niosh"], clips["wikimania"]
    s = lambda clip, k: (clip.sentence(k)["start"], clip.sentence(k)["end"])
    return [
        (n, "Fast pace with yellow uppercase captions at the bottom. Remove the sentence about the meet and greet. Zoom on the spring festival.", [
            ("pace fast", lambda o: o["edit"]["settings"]["pause_threshold"] == .35),
            ("yellow uppercase lower captions", lambda o: (o["edit"]["settings"]["captions"]["color"], o["edit"]["settings"]["captions"]["uppercase"],
                                                           o["edit"]["settings"]["captions"]["position"]) == ("#FFD400", True, "lower")),
            ("meet-and-greet sentence S2 cut", lambda o: covers(o["edit"]["manual_cuts"], *s(n, 2))),
            ("zoom on spring/festival", lambda o: emphasized(n, o, "spring", "festival"))]),
        (n, "Remove the footage between 0:00 and 0:07. Keep the sentence about ship tours. Show the ship photo when ship tours are mentioned.", [
            ("0-7 s removed", lambda o: covers(o["edit"]["manual_cuts"], 0, 7)),
            ("ship-tours sentence S6 kept", lambda o: covers(o["edit"]["protected"], *s(n, 6))),
            ("ship.jpg over the ship phrase", lambda o: broll_over(n, o, "ship.jpg", "ship"))]),
        (n, "Relaxed pacing, captions in the middle with a white highlight, and an opening heading from the first question.", [
            ("pace natural", lambda o: o["edit"]["settings"]["pause_threshold"] == .8),
            ("middle captions", lambda o: o["edit"]["settings"]["captions"]["position"] == "middle"),
            ("white highlight", lambda o: o["edit"]["settings"]["captions"]["highlight"] == "#FFFFFF"),
            ("heading from the speaker's words", lambda o: bool(o["edit"]["motion"]["heading"])
             and not auto_motion.hook_check(o["edit"]["motion"]["heading"], n.analysis["words"]))]),
        (a, "Tight cut. Remove the question about other events. Emphasize Valentine's Day.", [
            ("pace tight", lambda o: o["edit"]["settings"]["pause_threshold"] == .5),
            ("question S2 cut", lambda o: covers(o["edit"]["manual_cuts"], *s(a, 2))),
            ("Valentine emphasized", lambda o: emphasized(a, o, "valentine"))]),
        (a, "Zoom in at 0:40, remove 0:31 to 0:34 and turn the captions off.", [
            ("zoom near 40 s", lambda o: emphasized_between(a, o, 37, 43)),
            ("31-34 s removed", lambda o: covers(o["edit"]["manual_cuts"], 31.4, 33.9)),
            ("captions off", lambda o: o["edit"]["settings"]["captions"]["mode"] == "off")]),
        (ni, "Remove the sentence about mother-daughter day. Keep the sentence where they required statistics. "
             "Show the laboratory picture when research is mentioned.", [
            ("mother-daughter sentence S8 cut", lambda o: covers(o["edit"]["manual_cuts"], *s(ni, 8))),
            ("statistics sentence S15 kept", lambda o: covers(o["edit"]["protected"], *s(ni, 15))),
            ("lab.jpg over research", lambda o: broll_over(ni, o, "lab.jpg", "research"))]),
        (ni, "Fast pace with captions at the top in uppercase. Add a punch-in zoom on the sentence about protecting workers. "
             "Make the background music louder.", [
            ("pace fast", lambda o: o["edit"]["settings"]["pause_threshold"] == .35),
            ("upper uppercase", lambda o: (o["edit"]["settings"]["captions"]["position"], o["edit"]["settings"]["captions"]["uppercase"]) == ("upper", True)),
            ("zoom inside S30", lambda o: emphasized_between(ni, o, *s(ni, 30))),
            ("music request reported, not applied", lambda o: clause_status(o, "music") in ("rejected", "not interpreted"))]),
        (ni, "Cut from 1:00 to 1:10 in the edit. Emphasize statistics.", [
            ("a 10 s cut mapped from edit time", lambda o: any(9 <= r["end"] - r["start"] <= 11 for r in o["edit"]["manual_cuts"])),
            ("statistics emphasized", lambda o: emphasized(ni, o, "statistic"))]),
        (w, "Remove the opening question. Keep the sentence about misinformation. Green captions.", [
            ("opening question S0 cut", lambda o: covers(o["edit"]["manual_cuts"], *s(w, 0))),
            ("misinformation sentence S7 kept", lambda o: covers(o["edit"]["protected"], *s(w, 7))),
            ("green captions", lambda o: o["edit"]["settings"]["captions"]["color"] == "#43A047")]),
        (w, "Show the Wikipedia screenshot when Wikipedia is mentioned and zoom on misinformation.", [
            ("screenshot over Wikipedia", lambda o: any(broll_over(w, o, f, "wikipedia") for f in {b["file"] for b in o["edit"]["broll"]})),
            ("misinformation emphasized", lambda o: emphasized(w, o, "misinformation"))]),
    ]


def revision_cases(clips):
    n, a, ni, w = clips["navy"], clips["afn"], clips["niosh"], clips["wikimania"]
    mid = lambda clip, k: (clip.sentence(k)["start"] + clip.sentence(k)["end"]) / 2
    return [
        (n, {"at": "edit", "sentence": 6}, "Cut this sentence", ("cut", 6)),
        (n, {"quote": "So please come on out."}, "Remove this", ("cut", 8)),
        (n, {"at": 40.0}, "Emphasize the spring festival here", ("emphasize", 4)),
        (a, {"at": 20.0}, "Emphasize Valentine's Day here", ("emphasize", 1)),
        (a, {"at": "edit", "sentence": 4}, "Cut this sentence", ("cut", 4)),
        (a, {"at": 45.0}, "Move the captions to the top", ("captions", "upper")),
        (ni, {"quote": "She got me through that course."}, "Cut this sentence", ("cut", 17)),
        (ni, {"at": mid(ni, 30)}, "Emphasize the word workers", ("emphasize", 30)),
        (ni, {"at": "edit", "sentence": 36}, "Cut only the word hate", ("cut-word", 36)),
        (w, {"quote": "That is very important."}, "Cut it", ("cut", 6)),
        (w, {"at": mid(w, 9)}, "Restore this sentence", ("no-cut", 9)),
        (w, {"at": "edit", "sentence": 1}, "Change the heading to free knowledge", ("heading", "free knowledge")),
    ]


def held_out_cases(clips):
    """Written after the cases above were used for fixes, and run without further changes: different wording, new operations."""
    n, a, ni, w = clips["navy"], clips["afn"], clips["niosh"], clips["wikimania"]
    s = lambda clip, k: (clip.sentence(k)["start"], clip.sentence(k)["end"])
    caps = lambda o: o["edit"]["settings"]["captions"]
    return [
        (n, "Snappy pacing. Drop the line about the open base event. Put the spring festival photo on screen when spring is mentioned. "
            "Captions in blue.", [
            ("pace fast", lambda o: o["edit"]["settings"]["pause_threshold"] == .35),
            ("open-base sentence S6 cut", lambda o: covers(o["edit"]["manual_cuts"], *s(n, 6))),
            ("spring-festival.jpg over spring", lambda o: broll_over(n, o, "spring-festival.jpg", "spring")),
            ("blue captions", lambda o: caps(o)["color"] == "#1E88E5")]),
        (ni, "Preserve the sentence where she got me through that course. Delete 2:30 to 2:40. Highlight the word epidemiologist. "
             "Make captions smaller.", [
            ("course sentence S17 kept", lambda o: covers(o["edit"]["protected"], *s(ni, 17))),
            ("150-160 s removed (whole words)", lambda o: any(149.5 <= r["start"] and r["end"] <= 160.5 and r["end"] - r["start"] >= 7
                                                              for r in o["edit"]["manual_cuts"])),
            ("epidemiologist emphasized", lambda o: emphasized(ni, o, "epidemiolog")),
            ("captions smaller", lambda o: caps(o)["size"] < 72)]),
        (a, "Use a balanced pace. Keep the line about the high school. Uppercase captions in the middle. "
            "Add a keyword card on the sentence about Valentine's Day.", [
            ("pace balanced", lambda o: o["edit"]["settings"]["pause_threshold"] == .6),
            ("high-school sentence S4 kept", lambda o: covers(o["edit"]["protected"], *s(a, 4))),
            ("middle uppercase", lambda o: (caps(o)["position"], caps(o)["uppercase"]) == ("middle", True)),
            ("card inside S1", lambda o: emphasized_between(a, o, *s(a, 1)))]),
        (w, "Cut the sentence that says that is very important. Zoom in at 0:30. Orange highlight.", [
            ("S6 cut", lambda o: covers(o["edit"]["manual_cuts"], *s(w, 6))),
            ("zoom near 30 s", lambda o: emphasized_between(w, o, 27, 33)),
            ("orange highlight", lambda o: caps(o)["highlight"] == "#FB8C00")]),
        (ni, "Keep the first sentence. Add slow motion to the sentence about the honors program. Relaxed pace.", [
            ("first sentence S0 kept", lambda o: covers(o["edit"]["protected"], *s(ni, 0))),
            ("slow motion reported, not applied", lambda o: clause_status(o, "slow motion") in ("rejected", "not interpreted")),
            ("pace natural", lambda o: o["edit"]["settings"]["pause_threshold"] == .8)]),
        (n, "Make the opening heading from the first question. Show the ship photo whenever ships are mentioned. "
            "Remove the sentence about the dinosaurs.", [
            ("heading from the speaker's words", lambda o: bool(o["edit"]["motion"]["heading"])
             and not auto_motion.hook_check(o["edit"]["motion"]["heading"], n.analysis["words"])),
            ("ship.jpg over ship", lambda o: broll_over(n, o, "ship.jpg", "ship")),
            ("dinosaur clause rejected, nothing cut", lambda o: clause_status(o, "dinosaurs") == "rejected" and not o["edit"]["manual_cuts"])]),
    ]


def held_out_revisions(clips):
    n, a, ni, w = clips["navy"], clips["afn"], clips["niosh"], clips["wikimania"]
    mid = lambda clip, k: (clip.sentence(k)["start"] + clip.sentence(k)["end"]) / 2
    return [
        (n, {"quote": "Thank you."}, "Delete this", ("cut", 1)),
        (ni, {"at": mid(ni, 15)}, "Emphasize statistics here", ("emphasize", 15)),
        (ni, {"at": "edit", "sentence": 24}, "Remove this line", ("cut", 24)),
        (w, {"at": mid(w, 3)}, "Put the captions in the middle", ("captions", "middle")),
        (a, {"quote": "It's also going to be at the high school."}, "Emphasize high school", ("emphasize", 4)),
        (ni, {"at": mid(ni, 30)}, "Cut only the words we wanna make sure", ("cut-word", 30)),
    ]


def second_held_out_cases(clips):
    """Written after the fixes prompted by the first held-out set, and run without changes after it."""
    n, a, ni, w = clips["navy"], clips["afn"], clips["niosh"], clips["wikimania"]
    s = lambda clip, k: (clip.sentence(k)["start"], clip.sentence(k)["end"])
    caps = lambda o: o["edit"]["settings"]["captions"]
    return [
        (a, "Make it punchy. Get rid of the sentence about the education piece. Zoom on the high school.", [
            ("pace fast", lambda o: o["edit"]["settings"]["pause_threshold"] == .35),
            ("education sentence S3 cut", lambda o: covers(o["edit"]["manual_cuts"], *s(a, 3))),
            ("high school emphasized", lambda o: emphasized(a, o, "school", "high"))]),
        (ni, "Remove everything between 4:30 and 4:43. Keep the sentence about the honors program. Purple captions at the top.", [
            ("270-283 s removed", lambda o: any(r["start"] <= 278 and r["end"] >= 281.5 for r in o["edit"]["manual_cuts"])),
            ("honors sentence S19 kept", lambda o: covers(o["edit"]["protected"], *s(ni, 19))),
            ("purple upper captions", lambda o: (caps(o)["color"], caps(o)["position"]) == ("#8E24AA", "upper"))]),
        (w, "Fast pace. Show the Wikipedia screenshot when free knowledge is mentioned. Cut the last sentence.", [
            ("pace fast", lambda o: o["edit"]["settings"]["pause_threshold"] == .35),
            ("screenshot over free knowledge", lambda o: any(broll_over(w, o, f, "free", "knowledge") for f in {b["file"] for b in o["edit"]["broll"]})),
            ("last sentence S10 cut", lambda o: covers(o["edit"]["manual_cuts"], *s(w, 10)))]),
        (n, "Keep the sentence about the meet and greet. Add a keyword card to the sentence about Randy Johnson. Make the captions bigger.", [
            ("meet-and-greet sentence S2 kept", lambda o: covers(o["edit"]["protected"], *s(n, 2))),
            ("card inside S2", lambda o: emphasized_between(n, o, *s(n, 2))),
            ("captions bigger", lambda o: caps(o)["size"] > 72)]),
        (ni, "Add a zoom to the sentence where she says she couldn't afford to go. Remove the sentence about mother-daughter day. "
             "Add background music.", [
            ("zoom inside S12", lambda o: emphasized_between(ni, o, *s(ni, 12))),
            ("mother-daughter sentence S8 cut", lambda o: covers(o["edit"]["manual_cuts"], *s(ni, 8))),
            ("music reported, not applied", lambda o: clause_status(o, "music") in ("rejected", "not interpreted"))]),
    ]


def second_held_out_revisions(clips):
    n, a, ni, w = clips["navy"], clips["afn"], clips["niosh"], clips["wikimania"]
    mid = lambda clip, k: (clip.sentence(k)["start"] + clip.sentence(k)["end"]) / 2
    return [
        (n, {"at": mid(n, 7)}, "Cut this", ("cut", 7)),
        (w, {"quote": "We can learn freely, and we can use the knowledge freely."}, "Emphasize learn", ("emphasize", 4)),
        (ni, {"at": "edit", "sentence": 23}, "Delete this sentence", ("cut", 23)),
        (a, {"at": mid(a, 5)}, "Move captions to the bottom", ("captions", "lower")),
    ]


def check_revision(clip, out, expect, before):
    kind, value = expect
    new_cuts = [r for r in out["edit"]["manual_cuts"] if r not in before["manual_cuts"]]
    target = out["target"]
    inside = all(target["start"] - .05 <= r["start"] and r["end"] <= target["end"] + .05 for r in new_cuts)
    if kind == "cut":
        row = clip.sentence(value)
        ok = len(new_cuts) == 1 and covers(new_cuts, row["start"], row["end"], .2)
    elif kind == "cut-word":
        row = clip.sentence(value)
        ok = len(new_cuts) == 1 and new_cuts[0]["end"] - new_cuts[0]["start"] < 1.5 and inside and target["first"] == row["first"]
    elif kind == "emphasize":
        row = clip.sentence(value)
        added = set(out["edit"]["motion"]["emphasis"]) - set(before["motion"]["emphasis"])
        ok = bool(added) and all(row["first"] - 30 <= i <= row["last"] + 30 for i in added) and any(row["first"] <= i <= row["last"] for i in added)
    elif kind == "captions":
        ok = out["edit"]["settings"]["captions"]["position"] == value
    elif kind == "no-cut":
        ok = not new_cuts
    else:
        ok = out["edit"]["motion"]["heading"].lower().strip(" .") == value
    return ok, inside


def probe(path):
    data = execution.probe(path)
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    return {"width": video["width"], "height": video["height"], "video": video["codec_name"], "audio": audio and audio["codec_name"],
            "seconds": round(float(data["format"]["duration"]), 3)}


def frame_difference(a, b, at):
    """Mean absolute luma difference (0-255) between the same output moment in two renders."""
    raw = []
    for path in (a, b):
        raw.append(subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{at:.3f}", "-i", str(path), "-frames:v", "1",
                                   "-vf", "scale=180:320,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout)
    return round(sum(abs(x - y) for x, y in zip(*raw)) / max(1, len(raw[0])), 2)


def loudness(path):
    """Integrated loudness and true peak (dBTP) of an export."""
    out = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return {"lufs": float(out.rsplit("I:", 1)[1].split("LUFS")[0]),
            "true_peak": float(out.rsplit("Peak:", 1)[1].split("dBFS")[0])}


def faces_in(path, seconds):
    out = execution.run([local_engines.whisper_python(), "-I", av.RUNNER, local_engines.face_model(), shutil.which("ffmpeg"), path,
                         "--width", "360", "--height", "640", "--fps", "2", "--seconds", str(seconds)], timeout=900).stdout
    samples = json.loads(out)["samples"]
    found = [s for s in samples if s["faces"]]
    centred = [s for s in found if .25 <= av.centre(av.biggest(s["faces"]))[0] <= .75]
    return {"samples": len(samples), "with_face": len(found), "face_in_middle_half": len(centred)}


# ---------------------------------------------------------------- run

def main():
    evidence = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "footage": json.loads((REAL / "provenance.json").read_text(encoding="utf-8")),
                "stills": json.loads((REAL / "broll" / "provenance.json").read_text(encoding="utf-8")), "personal_footage": "not used"}
    with TestClient(studio_api.create_app(DB), base_url="http://127.0.0.1:8765") as client:
        client.get("/")
        client.headers.update({"X-Studio-Request": "1"})
        clips = {key: Clip(client, key) for key in CLIPS}
        for key, names in STILLS.items():
            for name in names:
                target = clips[key].project / "source" / name
                if not target.exists():
                    shutil.copy(REAL / "broll" / name, target)

        # Every still is described by the local vision model first (labelled inferred); requirements and matching use these.
        described = {}
        for key, names in STILLS.items():
            for name in names:
                seen, seconds = timed(lambda: auto_broll.describe(clips[key].slug, name))
                described.setdefault(key, {})[name] = {"description": seen["description"], "label": seen["label"], "seconds": seconds}
        note("described", sum(len(v) for v in described.values()), "stills")

        # 1. Tracking and framing evidence per clip.
        evidence["tracking"] = {}
        for key, clip in clips.items():
            report = json.loads((clip.project / "exports" / clip.base["edit"]["tracking"]).read_text(encoding="utf-8"))
            evidence["tracking"][key] = report["summary"] | {"display": report["display"]}
        note("tracking", {k: v["camera"]["camera_cuts"] for k, v in evidence["tracking"].items()})

        # 2. A screenshot with provenance for the Wikimania project (the requirement below refers to it).
        shot = {"url": "https://en.wikipedia.org/wiki/Main_Page", "kind": "website", "rights": "creative-commons", "platform_terms": True,
                "note": "Wikipedia text is CC BY-SA 4.0; used as an illustrative screenshot in local acceptance only.",
                "name": "screenshot-wikipedia-main.png", "width": 1280, "height": 800}
        if not (clips["wikimania"].project / "source" / shot["name"]).exists():
            _, seconds = timed(lambda: auto_broll.capture(clips["wikimania"].slug, shot, clips["wikimania"].project / "exports" /
                                                         f"shot-{int(time.time())}.json", lambda *a: None))
            note("screenshot", seconds)
        record = json.loads((clips["wikimania"].project / "source" / (shot["name"] + ".provenance.json")).read_text(encoding="utf-8"))
        evidence["screenshot"] = {k: record[k] for k in ("final_url", "title", "http_status", "rights", "sha256", "requests")} | {
            "blocked": len(record["blocked_requests"])}

        # 3. Requirements -> resolved operations, each expectation recorded.
        evidence["requirements"] = []
        cases = ([(case, False) for case in requirement_cases(clips)] + [(case, True) for case in held_out_cases(clips)]
                 + [(case, 2) for case in second_held_out_cases(clips)])
        for (clip, text, checks), held in cases:
            clip.save(clip.base["edit"] | {"requirement": text})
            response, seconds = timed(lambda: client.post(clip.url + "/direct", json={"revision": clip.stored["revision"]}))
            if response.status_code != 200:
                evidence["requirements"].append({"clip": clip.key, "requirement": text, "error": response.text})
                note("requirement error", clip.key, response.text[:200])
                continue
            out = response.json()
            results = {}
            for name, check in checks:
                try:
                    results[name] = bool(check(out))
                except Exception as error:  # a check that cannot be evaluated counts as failed
                    results[name] = False
                    note("check error", name, error)
            evidence["requirements"].append({"clip": clip.key, "requirement": text, "held_out": held, "seconds": seconds, "model": out["model"],
                                             "checks": results, "coverage": out["coverage"], "rejected": out["rejected"],
                                             "operations": out["operations"], "output_seconds": out["output_seconds"]})
            note("requirement", {False: "tuned", True: "held-out-1", 2: "held-out-2"}[held], clip.key, f"{sum(results.values())}/{len(results)}", seconds, "s")

        keep(evidence)
        # 4. Timestamp and quote revisions against the base edit of each clip.
        evidence["revisions"] = []
        for clip in clips.values():
            clip.save(clip.base["edit"])
        revisions = ([(c, False) for c in revision_cases(clips)] + [(c, True) for c in held_out_revisions(clips)]
                     + [(c, 2) for c in second_held_out_revisions(clips)])
        for (clip, where, instruction, expect), held in revisions:
            body = {"revision": clip.stored["revision"], "instruction": instruction}
            if "quote" in where:
                body["quote"] = where["quote"]
            elif where["at"] == "edit":
                row = clip.sentence(where["sentence"])
                body |= {"at": round(clip.output_time((row["start"] + row["end"]) / 2), 3), "timeline": "edit"}
            else:
                body |= {"at": where["at"], "timeline": "source"}
            response, seconds = timed(lambda: client.post(clip.url + "/revise", json=body))
            if response.status_code != 200:
                evidence["revisions"].append({"clip": clip.key, "instruction": instruction, "where": where, "error": response.text})
                note("revision error", clip.key, response.text[:200])
                continue
            out = response.json()
            ok, inside = check_revision(clip, out, expect, clip.stored["edit"])
            evidence["revisions"].append({"clip": clip.key, "instruction": instruction, "held_out": held, "where": body, "expected": expect, "passed": ok,
                                          "cuts_inside_target": inside, "target": out["target"]["sentence"], "changes": out["changes"],
                                          "rejected": out["rejected"], "seconds": seconds})
            note("revision", {False: "tuned", True: "held-out-1", 2: "held-out-2"}[held], clip.key, instruction, "pass" if ok else "FAIL", seconds, "s")

        keep(evidence)
        # 5. Undo: apply a revision, then roll back.
        navy = clips["navy"]
        before = navy.stored
        body = {"revision": before["revision"], "quote": "So please come on out.", "instruction": "Cut this sentence"}
        proposal = client.post(navy.url + "/revise", json=body).json()
        applied = navy.save(proposal["edit"])
        undone = client.post(navy.url + "/rollback", json={"revision": applied["revision"], "to": before["revision"]}).json()
        navy.stored = undone
        evidence["undo"] = {"applied_cuts": len(applied["edit"]["manual_cuts"]), "after_undo_cuts": len(undone["edit"]["manual_cuts"]),
                            "restored_from": undone["restored_from"], "equal_to_before": undone["edit"] == before["edit"] | {"approved_revision": None}}
        note("undo", evidence["undo"])

        # 6. Semantic B-roll: Gemma descriptions (inferred), then Qwen ratings with confidence; and shared words.
        expected = {"navy": {"ship.jpg": ("ship",), "spring-festival.jpg": ("spring", "festival")},
                    "niosh": {"lab.jpg": ("research", "epidemiolog", "hygienist", "science"), "chart.jpg": ("statistic", "evidence", "math"),
                              "classroom.jpg": ("teach", "school", "course", "class", "honors")}}
        evidence["broll"] = {}
        for key in ("navy", "niosh"):
            clip = clips[key]
            rows = {}
            for model in (True, False):
                response, seconds = timed(lambda: client.post(clip.url + "/broll/match", json={"revision": clip.stored["revision"], "model": model}))
                out = response.json()
                placed = [(b["file"], " ".join(clip.words[i]["word"].strip() for i in range(b["first"], b["last"] + 1))) for b in out["edit"]["broll"]]
                good = [(f, p) for f, p in placed if f in expected[key] and any(t in p.lower() for t in expected[key][f])]
                distractors = [f for f, _ in placed if f not in expected[key]]
                rows["model" if model else "shared words"] = {
                    "seconds": seconds, "placed": placed, "correct": len(good), "precision": round(len(good) / len(placed), 2) if placed else None,
                    "expected_found": sorted({f for f, _ in good}), "expected": sorted(expected[key]), "distractors_placed": distractors,
                    "review": [(r["file"], r["phrase"][:60], r["reason"][:120]) for r in out.get("review", [])],
                    "reasons": [b["reason"] for b in out["edit"]["broll"]]}
                note("broll", key, "model" if model else "words", rows["model" if model else "shared words"]["correct"], "/", len(placed), seconds, "s")
            evidence["broll"][key] = {"descriptions": described[key], **rows}

        # 7. Style learned from real burned-in captions, reused in two projects, then feedback reused.
        wiki = clips["wikimania"]
        measured_out = wiki.project / "exports" / f"style-measure-real-{int(time.time())}.json"
        _, seconds = timed(lambda: auto_styles.measure(wiki.slug, {"references": [wiki.name + ".webm"], "rights": "creative-commons",
                                                                    "vision": None, "ollama": None}, measured_out, lambda *a: None))
        name = f"Real interview captions {int(time.time()) % 100000}"
        style = client.post("/api/auto-styles", json={"name": name, "project": wiki.slug, "measurement": measured_out.name}).json()
        reference = json.loads(measured_out.read_text(encoding="utf-8"))["references"][wiki.name + ".webm"]
        evidence["style"] = {"measure_seconds": seconds, "slug": style["slug"], "captions_measured": reference["captions"],
                             "pauses": reference["pauses"], "params": {k: style["params"][k] for k in ("pause_threshold", "keep_pause")} | {
                                 "captions": {k: style["params"]["captions"][k] for k in ("position", "margin")}}}
        for key in ("navy", "niosh"):
            clip = clips[key]
            clip.save(clip.base["edit"])
            used = client.post(clip.url + "/style", json={"revision": clip.stored["revision"], "style": style["slug"]}).json()
            clip.stored = used
            evidence["style"][key] = {"captions": {k: used["edit"]["settings"]["captions"][k] for k in ("position", "margin")},
                                      "pause_threshold": used["edit"]["settings"]["pause_threshold"], "grade": used["edit"]["grade"]}
        # Approve navy with a bigger caption size, send that back to the style, and reuse it in niosh.
        edit = navy.stored["edit"]
        edit["settings"]["captions"]["size"] = 84
        navy.save(edit | {"approved_revision": navy.stored["revision"] + 1})
        profile = client.get(f"/api/auto-styles/{style['slug']}").json()
        fed = client.post(navy.url + "/feedback", json={"revision": navy.stored["revision"], "style": style["slug"],
                                                        "style_revision": profile["revision"], "note": "Bigger captions for real interviews"}).json()
        niosh = clips["niosh"]
        reused = client.post(niosh.url + "/style", json={"revision": niosh.stored["revision"], "style": style["slug"]}).json()
        niosh.stored = reused
        evidence["style"]["feedback"] = {"style_revision": fed["revision"], "niosh_caption_size": reused["edit"]["settings"]["captions"]["size"]}
        note("style", evidence["style"]["params"], evidence["style"]["feedback"])

        keep(evidence)
        # 8. Full production on the navy clip: requirement, tracking, motion, snapshots, revision, selective snapshots,
        #    preview, approval, export; framing compared with a centred crop.
        navy.save(clips["navy"].base["edit"] | {"requirement": "Fast pace with yellow uppercase captions at the bottom. Remove the footage "
                                                                "between 0:00 and 0:07. Show the ship photo when ship tours are mentioned."})
        out = client.post(navy.url + "/direct", json={"revision": navy.stored["revision"]}).json()
        edit = out["edit"]
        suggested = client.post(navy.url + "/emphasis", json={"revision": navy.stored["revision"]}).json()["words"]
        edit["motion"]["emphasis"] = sorted(set(edit["motion"]["emphasis"]) | {w["i"] for w in suggested[:4]})
        edit["motion"]["heading"] = auto_motion.suggest_hook([w for w in navy.analysis["words"] if w["start"] >= 7])
        navy.save(edit)
        built = navy.plan()
        production = {"requirement": out["operations"], "camera": built["plan"]["motion"]["camera"],
                      "zooms": [z["reason"] for z in built["plan"]["motion"]["zooms"]], "cards": len(built["plan"]["motion"]["cards"]),
                      "sounds": len(built["plan"]["motion"]["sounds"]), "broll": [b["reason"] for b in built["plan"]["motion"]["broll"]],
                      "output_seconds": built["plan"]["output_seconds"]}
        missing = built["plan"]["motion"]["missing"]
        if missing:
            _, production["motion_render_seconds"] = timed(lambda: auto_motion.render(navy.slug, {"files": missing},
                                                                                      navy.project / "exports" / f"motion-{int(time.time())}.json", lambda *a: None))
        response = client.post(navy.url + "/snapshots", json={"revision": navy.stored["revision"], "output": f"real-snaps-{int(time.time())}.json"})
        report, production["snapshot_seconds"] = finished(client, response)
        report = report if report.is_absolute() else navy.project / "exports" / report.name
        production["snapshots"] = [f["reason"][:80] for f in json.loads(report.read_text(encoding="utf-8"))["frames"]]
        # a timestamp revision, then snapshots only around it
        row = navy.sentence(4)
        at = round(navy.output_time((row["start"] + row["end"]) / 2), 2)
        proposal = client.post(navy.url + "/revise", json={"revision": navy.stored["revision"], "at": at, "timeline": "edit",
                                                            "instruction": "Emphasize the spring festival here"}).json()
        navy.save(proposal["edit"])
        built = navy.plan()
        if built["plan"]["motion"]["missing"]:
            auto_motion.render(navy.slug, {"files": built["plan"]["motion"]["missing"]}, navy.project / "exports" / f"motion-r-{int(time.time())}.json",
                               lambda *a: None)
        response = client.post(navy.url + "/snapshots", json={"revision": navy.stored["revision"], "output": f"real-near-{int(time.time())}.json", "around": at})
        near, production["selective_snapshot_seconds"] = finished(client, response)
        near = near if near.is_absolute() else navy.project / "exports" / near.name
        production["revision"] = {"at": at, "changes": proposal["changes"], "snapshots_around": len(json.loads(near.read_text(encoding="utf-8"))["frames"])}
        # preview and final from the same timeline
        built = navy.plan()
        final_name, preview_name = f"real-final-{int(time.time())}.mp4", f"real-preview-{int(time.time())}.mp4"
        navy.save(navy.stored["edit"] | {"approved_revision": navy.stored["revision"] + 1})
        built = navy.plan()
        _, production["preview_seconds"] = timed(lambda: execution.timeline(navy.slug, built["timeline"], preview_name, frame_range=(0, 8 * 30)))
        _, production["final_seconds"] = timed(lambda: execution.timeline(navy.slug, built["timeline"], final_name))
        final, preview = navy.project / "exports" / final_name, navy.project / "exports" / preview_name
        production["final"] = probe(final)
        production["preview"] = probe(preview)
        production["preview_vs_final_luma_difference"] = [frame_difference(preview, final, t) for t in (1.0, 4.0, 7.0)]
        production["lufs"] = loudness(final)
        centred = navy.project / "exports" / f"real-centred-{int(time.time())}.mp4"
        flat = json.loads(json.dumps(built["timeline"]))
        flat["clips"] = [{k: v for k, v in c.items() if k != "follow"} for c in flat["clips"]]
        execution.timeline(navy.slug, flat, centred.name)
        production["faces_follow"] = faces_in(final, production["final"]["seconds"])
        production["faces_centred"] = faces_in(centred, production["final"]["seconds"])
        evidence["production"] = production
        note("production", production["final"], production["preview_vs_final_luma_difference"], production["lufs"],
             production["faces_follow"], production["faces_centred"])

        # 9. Caption position measured from real footage (Wikimania has burned-in word captions at ~70-72 % height).
        evidence["captions_real"] = {key: av.caption_position(clip.project / "source" / (clip.name + ".webm"), clip.analysis["duration"])
                                     for key, clip in clips.items()}

    evidence["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    evidence["log"] = LOG
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text(json.dumps(evidence, indent=1, ensure_ascii=False), encoding="utf-8")
    for held, name in ((False, "tuned"), (True, "held-out-1 (fixed against after its first run)"), (2, "held-out-2")):
        same = lambda r: repr(r.get("held_out")) == repr(held)  # False, True and 2 are distinct groups
        req = [c for r in evidence["requirements"] if same(r) for c in r.get("checks", {}).values()]
        rev = [r.get("passed", False) for r in evidence["revisions"] if same(r)]
        print(f"{name}: requirements {sum(req)}/{len(req)} checks; revisions {sum(rev)}/{len(rev)}")
    print(f"evidence {EVIDENCE}")


if __name__ == "__main__":
    main()
