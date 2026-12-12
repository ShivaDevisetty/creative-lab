"""Local evaluation of B-roll retrieval on real transcripts: keyword-only, embedding-only and hybrid.

Not run in CI. Needs the real-footage acceptance projects (their transcripts), the 20 licensed Wikimedia Commons stills in
.local-runtime/fixtures/real/broll and broll2 (provenance.json beside them), approved gemma3:4b and nomic-embed-text:v1.5,
and STUDIO_LOCAL_INFERENCE=1.

Every clip sees the same 20-image library under neutral names (asset-01.jpg ...), so only the vision model's description
can carry a match. Labels below were written before the hybrid matcher first ran. Thresholds are set with --sweep on the
development clips only; the held-out clips are scored with those fixed thresholds, and their first result is kept apart.

    python tests/acceptance_broll_retrieval.py            # score every method on both splits
    python tests/acceptance_broll_retrieval.py --sweep    # choose thresholds on the development clips only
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
CLIPS = {"navy": "navy-commander", "afn": "afn-radio-interview", "niosh": "niosh-liz", "wikimania": "wikimania-free-knowledge"}
SPLIT = {"navy": "development", "niosh": "development", "afn": "held-out", "wikimania": "held-out"}
# image -> transcript phrase numbers (auto_editor.phrases over the whole transcript) where placing it is correct.
LABELS = {
    "navy": {"wrestling.jpg": [5, 6], "baseball.jpg": [7, 8], "spring-festival.jpg": [12, 16], "festival-food.jpg": [14],
             "ship.jpg": [15]},
    "niosh": {"lab.jpg": [3, 11, 40, 41], "respirator.jpg": [6, 36, 37, 38, 39], "classroom.jpg": [14, 17, 19, 22, 23],
              "chart.jpg": [18, 21], "graduation.jpg": [29, 31, 32], "family-sports.jpg": [46]},
    "afn": {"valentine.jpg": [1], "couple.jpg": [2, 3, 4, 5, 11, 12], "high-school.jpg": [8]},
    "wikimania": {"laptop.jpg": [6, 8], "books.jpg": [11, 12, 13, 14], "classroom.jpg": [4, 6, 8], "globe.jpg": [10]},
}
LABELS_SHA = hashlib.sha256(json.dumps(LABELS, sort_keys=True).encode()).hexdigest()


def stills():
    names = sorted(p.name for folder in ("broll", "broll2") for p in (REAL / folder).glob("*.jpg"))
    return {name: f"asset-{n + 1:02d}.jpg" for n, name in enumerate(names)}


def folder_of(name):
    return REAL / ("broll" if (REAL / "broll" / name).exists() else "broll2") / name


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
        shutil.copy(ROOT / "projects" / ("real-acceptance-" + name.split("-")[0]) / "exports" / analysis, project / "exports" / analysis)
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
    reviewed = {real[row["file"]] for row in report["review"]
                if index.get(row["first"]) in labels.get(real[row["file"]], [])}
    return {"clip": clip, "split": SPLIT[clip], "method": method, "placed": len(placed), "correct": len(correct),
            "expected": len(labels), "found": len(found), "expected_in_review": sorted(reviewed - found),
            "missed": sorted(set(labels) - found), "wrong": [f"{f} over “{t}”" for f, n, t in placed if (f, n) not in correct],
            "seconds": round(seconds, 2), "embedding": report.get("embedding")}


def totals(rows):
    placed, correct = sum(r["placed"] for r in rows), sum(r["correct"] for r in rows)
    expected, found = sum(r["expected"] for r in rows), sum(r["found"] for r in rows)
    offered = found + sum(len(r["expected_in_review"]) for r in rows)
    return {"placed": placed, "correct": correct, "precision": round(correct / placed, 3) if placed else None,
            "expected": expected, "found": found, "recall": round(found / expected, 3),
            "found_or_offered_for_review": offered, "recall_with_review": round(offered / expected, 3)}


def sweep(neutral):
    """Grid-search the hybrid thresholds on the development clips only; prints the best settings by F0.5 (precision first)."""
    best = []
    grid = itertools.product([.52, .54, .56, .58, .60, .62], [.0, .01, .02, .03, .04], [.0, .03, .05], [.0, .03], [0, 1.0])
    for place, margin, lift, keyword, prefer in grid:
        auto_broll.HYBRID.update(place=place, margin=margin, lift=lift, keyword=keyword, review=place - .06, prefer_margin=prefer)
        t = totals([score(c, "hybrid", neutral) for c in CLIPS if SPLIT[c] == "development"])
        p, r = t["precision"] or 0, t["recall"]
        f = 1.25 * p * r / (.25 * p + r) if p + r else 0
        best.append((round(f, 3), p, r, place, margin, lift, keyword, prefer))
    for row in sorted(best, reverse=True)[:10]:
        print("F0.5 %.3f precision %.2f recall %.2f | place %.2f margin %.2f lift %.2f keyword %.2f prefer_margin %.1f" % row)


def main():
    neutral, notes = prepare()
    if "--sweep" in sys.argv:
        return sweep(neutral)
    results = [score(clip, method, neutral) for method in ("keyword", "embedding", "hybrid") for clip in CLIPS]
    summary = {f"{method} / {split}": totals([r for r in results if r["method"] == method and r["split"] == split])
               for method in ("keyword", "embedding", "hybrid") for split in ("development", "held-out")}
    evidence = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "labels_sha256": LABELS_SHA, "thresholds": dict(auto_broll.HYBRID),
                "library": {alias: {"original": original, "description": notes[alias]["description"], "label": notes[alias]["label"]}
                            for original, alias in neutral.items()},
                "summary": summary, "results": results}
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    production.save(EVIDENCE / "broll-retrieval.json", evidence)
    first = EVIDENCE / "broll-retrieval-held-out-first-run.json"
    if not first.exists():  # the independent result: the first time the held-out clips were scored
        production.save(first, evidence)
    for key, value in summary.items():
        print(f"{key:28s} precision {value['precision']} ({value['correct']}/{value['placed']})  recall {value['recall']} ({value['found']}/{value['expected']})  with review {value['recall_with_review']}")
    for r in results:
        if r["method"] == "hybrid":
            print(r["clip"], "missed", r["missed"], "wrong", r["wrong"], "in review", r["expected_in_review"])


if __name__ == "__main__":
    main()
