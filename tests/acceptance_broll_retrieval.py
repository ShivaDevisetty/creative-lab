"""Local evaluation of B-roll retrieval on real transcripts: keyword-only, embedding-only and hybrid.

Not run in CI. Needs the real-footage acceptance projects (their transcripts), the 32 licensed Wikimedia Commons stills in
.local-runtime/fixtures/real/broll, broll2, broll3 and broll4 (provenance.json beside them), the held-out clips in
.local-runtime/fixtures/real-heldout and real-heldout3 transcribed into projects real-heldout-angel, -tara, -deborah and -flu, approved
gemma3:4b, qwen3:4b and nomic-embed-text:v1.5, and STUDIO_LOCAL_INFERENCE=1.

Every clip sees the same 32-image library under neutral names (asset-01.jpg ...), so only the descriptions can carry a
match. Splits: development (navy, NIOSH) for choosing thresholds, validation (AFN, Wikimania; scored by the earlier
design, so no longer independent) for checking them, held-out-2 (Angel Tree, Tara: scored once, then studied, so no longer
independent) and held-out-3 (Deborah, flu season: new clips, new stills and labels written before any matcher saw them).
The first held-out-3 result is kept apart. Automatic placements and the review list
are scored separately: a correct match that is only offered for review is not counted as an automatic insertion.

    python tests/acceptance_broll_retrieval.py            # score every method on development and validation
    python tests/acceptance_broll_retrieval.py --held-out # also the held-out clips (held-out-2 and held-out-3)
    python tests/acceptance_broll_retrieval.py --sweep    # choose thresholds on the development and validation clips only
    python tests/acceptance_broll_retrieval.py --sweep-siglip  # the same for SigLIP picture matching (siglip.py, approved)
"""
import hashlib
import itertools
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import auto_broll  # noqa: E402
import auto_editor as ae  # noqa: E402
import production  # noqa: E402
import studio  # noqa: E402

REAL = ROOT / ".local-runtime" / "fixtures" / "real"
EVIDENCE = ROOT / ".local-runtime" / "evidence"
CLIPS = {"navy": "navy-commander", "afn": "afn-radio-interview", "niosh": "niosh-liz", "wikimania": "wikimania-free-knowledge",
         "angel": "angel-tree-radio", "tara": "tara-epidemiologist", "deborah": "deborah-engineer", "flu": "flu-season-radio"}
SOURCE = {"angel": ("real-heldout-angel", "auto-analysis-angel-tree-radio-c7f377.json"),
          "tara": ("real-heldout-tara", "auto-analysis-tara-epidemiologist-6b8efa.json"),
          "deborah": ("real-heldout-deborah", "auto-analysis-deborah-engineer-d4337d.json"),
          "flu": ("real-heldout-flu", "auto-analysis-flu-season-radio-22cba2.json")}
# held-out-2 (Angel Tree, Tara) was scored once and its failures were then studied, so it is no longer independent;
# held-out-3 (Deborah, flu season) is the new independent set.
SPLIT = {"navy": "development", "niosh": "development", "afn": "validation", "wikimania": "validation", "angel": "held-out-2",
         "tara": "held-out-2", "deborah": "held-out-3", "flu": "held-out-3"}
METHODS = ("keyword", "embedding", "hybrid", "siglip", "fusion")
# image -> transcript phrase numbers (auto_editor.phrases over the whole transcript) where placing it is correct.
LABELS = {
    "navy": {"wrestling.jpg": [5, 6], "baseball.jpg": [7, 8], "spring-festival.jpg": [12, 16], "festival-food.jpg": [14],
             "ship.jpg": [15]},
    "niosh": {"lab.jpg": [3, 11, 40, 41], "respirator.jpg": [6, 36, 37, 38, 39], "classroom.jpg": [14, 17, 19, 22, 23],
              "chart.jpg": [18, 21], "graduation.jpg": [29, 31, 32], "family-sports.jpg": [46]},
    "afn": {"valentine.jpg": [1], "couple.jpg": [2, 3, 4, 5, 11, 12], "high-school.jpg": [8]},
    "wikimania": {"laptop.jpg": [6, 8], "books.jpg": [11, 12, 13, 14], "classroom.jpg": [4, 6, 8], "globe.jpg": [10]},
    # held out: written after transcription and before any matcher ran on these clips
    "angel": {"christmas-angels.jpg": [3, 5, 6, 7, 9, 10], "presents.jpg": [1], "chapel.jpg": [10]},
    "tara": {"graduation.jpg": [5, 6, 7, 8], "police.jpg": [14, 18], "heart.jpg": [14, 17], "runner.jpg": [16],
             "small-town.jpg": [9, 10, 29], "lab.jpg": [11], "respirator.jpg": [19, 21], "classroom.jpg": [26]},
    # held-out-3: written after transcription and before any matcher ran on these clips
    "deborah": {"construction-site.jpg": [5], "lab.jpg": [4], "respirator.jpg": [4, 5], "graduation.jpg": [11, 12],
                "baking.jpg": [14, 15], "family-sports.jpg": [16, 17]},
    "flu": {"flu-shot.jpg": [0, 14, 15, 16, 20, 24], "pediatrician.jpg": [13, 19, 20, 21], "schoolchildren.jpg": [6, 8, 12],
            "classroom.jpg": [2, 6, 8]},
}
LABELS_SHA = hashlib.sha256(json.dumps(LABELS, sort_keys=True).encode()).hexdigest()


def stills():
    """Neutral names; the first 20 keep their numbers, so stored descriptions stay with their images."""
    names = sorted(p.name for folder in ("broll", "broll2") for p in (REAL / folder).glob("*.jpg"))
    names += sorted(p.name for p in (REAL / "broll3").glob("*.jpg"))
    names += sorted(p.name for p in (REAL / "broll4").glob("*.jpg"))
    return {name: f"asset-{n + 1:02d}.jpg" for n, name in enumerate(names)}


def folder_of(name):
    return next(REAL / folder / name for folder in ("broll", "broll2", "broll3", "broll4") if (REAL / folder / name).exists())


def prepare():
    """One project per clip holding its transcript and the neutral-named library; Gemma describes each still once."""
    neutral = stills()
    library = "broll-eval-library"
    if not (ROOT / "projects" / library).exists():
        studio.new(library)
    for name, alias in neutral.items():
        target = ROOT / "projects" / library / "source" / alias
        if not target.exists():
            shutil.copy(folder_of(name), target)
    notes = production.read(production.state(library) / auto_broll.LIBRARY, {})
    for alias in neutral.values():
        if alias not in notes:
            auto_broll.describe(library, alias)
            print("described", alias, flush=True)
    notes = production.read(production.state(library) / auto_broll.LIBRARY, {})
    for clip, name in CLIPS.items():
        slug = "broll-eval-" + clip
        if not (ROOT / "projects" / slug).exists():
            studio.new(slug)
        project = ROOT / "projects" / slug
        analysis = f"auto-analysis-{name}.json"
        origin, report = SOURCE.get(clip, ("real-acceptance-" + name.split("-")[0], analysis))
        shutil.copy(ROOT / "projects" / origin / "exports" / report, project / "exports" / analysis)
        for alias in neutral.values():
            if not (project / "source" / alias).exists():
                shutil.copy(ROOT / "projects" / library / "source" / alias, project / "source" / alias)
        production.save(production.state(slug) / auto_broll.LIBRARY, notes)
    return neutral, notes


def score(clip, method, neutral):
    slug, name = "broll-eval-" + clip, CLIPS[clip]
    analysis = json.loads((ROOT / "projects" / slug / "exports" / f"auto-analysis-{name}.json").read_text(encoding="utf-8"))
    edit = ae.Edit(source=name + ".webm")
    real = {alias: original for original, alias in neutral.items()}
    phrases = auto_broll.phrase_rows(analysis, set())
    start = time.monotonic()
    _, report = auto_broll.match(slug, edit, analysis, {"removed_words": []}, method != "keyword", method)
    seconds = time.monotonic() - start
    labels = LABELS[clip]
    index = {p["first"]: p["n"] for p in phrases}
    placed = [(real[row["file"]], index[row["first"]], row["phrase"]) for row in report["placements"]]
    correct = [(f, n) for f, n, _ in placed if n in labels.get(f, [])]
    found = {f for f, _ in correct}
    listed = [(real[row["file"]], index.get(row["first"])) for row in report["review"]]
    reviewed = {f for f, n in listed if n in labels.get(f, [])}
    return {"clip": clip, "split": SPLIT[clip], "method": method, "placed": len(placed), "correct": len(correct),
            "review_listed": len(listed), "review_correct": sum(n in labels.get(f, []) for f, n in listed),
            "expected": len(labels), "found": len(found), "expected_in_review": sorted(reviewed - found),
            "missed": sorted(set(labels) - found), "wrong": [f"{f} over “{t}”" for f, n, t in placed if (f, n) not in correct],
            "seconds": round(seconds, 2), "embedding": report.get("embedding")}


def totals(rows):
    placed, correct = sum(r["placed"] for r in rows), sum(r["correct"] for r in rows)
    expected, found = sum(r["expected"] for r in rows), sum(r["found"] for r in rows)
    offered = found + sum(len(r["expected_in_review"]) for r in rows)
    listed, right = sum(r["review_listed"] for r in rows), sum(r["review_correct"] for r in rows)
    return {"placed": placed, "correct": correct, "precision": round(correct / placed, 3) if placed else None,
            "expected": expected, "found": found, "recall": round(found / expected, 3),
            "review_listed": listed, "review_correct": right, "review_precision": round(right / listed, 3) if listed else None,
            "found_or_offered_for_review": offered, "recall_with_review": round(offered / expected, 3),
            "seconds_max": max(r["seconds"] for r in rows)}


def sweep(neutral):
    """Grid-search the hybrid thresholds on the development and validation clips (never held-out); prints the best settings by F0.5 (precision first)."""
    best = []
    grid = itertools.product([.50, .52, .54, .56, .58, .60, .62, .64, .66], [.0, .02, .04], [.0, .03, .05, .08], [.0, .03], [False, True])
    for place, margin, lift, keyword, mutual in grid:
        auto_broll.HYBRID.update(place=place, margin=margin, lift=lift, keyword=keyword, review=place - .06, mutual=mutual)
        t = totals([score(c, "hybrid", neutral) for c in CLIPS if SPLIT[c] in ("development", "validation")])
        p, r = t["precision"] or 0, t["recall"]
        f = 1.25 * p * r / (.25 * p + r) if p + r else 0
        best.append((round(f, 3), p, r, place, margin, lift, keyword, mutual))
    for row in sorted(best, reverse=True)[:12]:
        print("F0.5 %.3f precision %.2f recall %.2f | place %.2f margin %.2f lift %.2f keyword %.2f mutual %s" % row)


def sweep_siglip(neutral):
    """Grid-search the SigLIP thresholds on development and validation only."""
    best = []
    for place, gap, lift, mutual in itertools.product([.02, .03, .04, .05, .06, .07, .08, .09, .10], [.02, .03], [.0, .01, .02, .03], [False, True]):
        auto_broll.SIGLIP.update(place=place, review=place - gap, lift=lift, mutual=mutual)
        t = totals([score(c, "siglip", neutral) for c in CLIPS if SPLIT[c] in ("development", "validation")])
        p, r = t["precision"] or 0, t["recall"]
        f = 1.25 * p * r / (.25 * p + r) if p + r else 0
        best.append((round(f, 3), p, r, place, gap, lift, mutual))
    for row in sorted(best, reverse=True)[:12]:
        print("F0.5 %.3f precision %.2f recall %.2f | place %.2f review gap %.2f lift %.2f mutual %s" % row)


def sweep_fusion(neutral):
    """Grid-search the fusion weight and thresholds on development and validation only."""
    best = []
    for weight, place, lift, mutual in itertools.product([.5, 1.0, 1.5, 2.0, 3.0], [.60, .62, .64, .66, .68, .70, .72, .74, .76, .78, .80],
                                                         [.0, .04, .08], [False, True]):
        auto_broll.FUSION.update(weight=weight, place=place, review=place - .06, lift=lift, mutual=mutual)
        t = totals([score(c, "fusion", neutral) for c in CLIPS if SPLIT[c] in ("development", "validation")])
        p, r = t["precision"] or 0, t["recall"]
        f = 1.25 * p * r / (.25 * p + r) if p + r else 0
        best.append((round(f, 3), p, r, weight, place, lift, mutual))
    for row in sorted(best, reverse=True)[:12]:
        print("F0.5 %.3f precision %.2f recall %.2f | weight %.1f place %.2f lift %.2f mutual %s" % row)


def main():
    auto_broll.EXPAND = "--no-topics" not in sys.argv
    neutral, notes = prepare()
    if "--sweep" in sys.argv:
        return sweep(neutral)
    if "--sweep-siglip" in sys.argv:
        return sweep_siglip(neutral)
    if "--sweep-fusion" in sys.argv:
        return sweep_fusion(neutral)
    splits = ("development", "validation") + (("held-out-2", "held-out-3") if "--held-out" in sys.argv else ())
    methods = next((a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith("--methods=")), METHODS)
    results = [score(clip, method, neutral) for method in methods for clip in CLIPS if SPLIT[clip] in splits]
    summary = {f"{method} / {split}": totals([r for r in results if r["method"] == method and r["split"] == split])
               for method in methods for split in splits}
    evidence = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "labels_sha256": LABELS_SHA, "thresholds": dict(auto_broll.HYBRID), "siglip_thresholds": dict(auto_broll.SIGLIP), "fusion_thresholds": dict(auto_broll.FUSION),
                "topics": auto_broll.EXPAND,
                "library": {alias: {"original": original, "description": notes[alias]["description"], "label": notes[alias]["label"]}
                            for original, alias in neutral.items()},
                "summary": summary, "results": results}
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    production.save(EVIDENCE / "broll-retrieval.json", evidence)
    first = EVIDENCE / "broll-retrieval-held-out3-first-run.json"
    if "held-out-3" in splits and not first.exists():  # the independent result: the first time the new held-out clips were scored
        production.save(first, evidence)
    for key, v in summary.items():
        print(f"{key:26s} placed: precision {v['precision']} ({v['correct']}/{v['placed']}) recall {v['recall']} ({v['found']}/{v['expected']})"
              f" | review: {v['review_correct']}/{v['review_listed']} correct, recall with review {v['recall_with_review']} | {v['seconds_max']} s")
    for r in results:
        if r["method"] == methods[-1]:
            print(r["clip"], "missed", r["missed"], "wrong", r["wrong"], "in review", r["expected_in_review"])


if __name__ == "__main__":
    main()
