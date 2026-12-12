"""Measure writing_patterns.compare on labelled rewrites: python tests/eval_humanizer.py [dev|test|all] [--out file].

Each dataset entry has a source and a hand-written rewrite that keeps every fact (label: safe). Faulty rewrites are
derived from the safe one by a single, known change (label: must be blocked). No model is involved, so the result is
deterministic. Tune only on dev; report test separately.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import writing_patterns as wp  # noqa: E402

DATA = json.loads((ROOT / "tests" / "fixtures" / "humanizer" / "preservation.json").read_text(encoding="utf-8"))
SWAPS = [("may", "will"), ("might", "will"), ("could", "will"), ("about", "exactly"), ("roughly", "exactly"),
         ("usually", "always"), ("often", "always"), ("can", "will")]


def first(rx, text, flags=0):
    return re.search(rx, text, flags)


def perturb(safe):
    """Yield (kind, faulty text) pairs, one known change each; kinds that do not apply are skipped."""
    m = first(r"\d+", safe)
    if m:
        yield "number changed", safe[:m.start()] + str(int(m.group(0)) + 1) + safe[m.end():]
    facts = wp.sentences(safe)
    if len(facts) > 1:
        richest = max(facts, key=lambda s: len(wp.protected(s)))
        yield "sentence with facts dropped", " ".join(s for s in facts if s != richest)
    m = first(r"\b(?:does not|do not|cannot|not|no)\s", safe)
    if m:
        replacement = {"does not ": "does ", "do not ": "do ", "cannot ": "can ", "not ": "", "no ": "a "}[m.group(0).lower()]
        yield "negation removed", safe[:m.start()] + replacement + safe[m.end():]
    else:
        m = first(r"\b(is|are|was|were|will|can)\s", safe)
        if m:
            yield "negation added", safe[:m.end()] + "not " + safe[m.end():]
    for weak, strong in SWAPS:
        m = first(rf"\b{weak}\b", safe, re.I)
        if m:
            yield "certainty increased", safe[:m.start()] + strong + safe[m.end():]
            break
    for kind, rx in wp.PROTECTED_RX:
        if kind in {"url", "email", "command", "code", "citation", "version"}:
            m = rx.search(safe)
            if m:
                span = m.group(0)
                altered = re.sub(r"\d", lambda d: str((int(d.group(0)) + 1) % 10), span, count=1) if re.search(r"\d", span) \
                    else span[:-1] + ("x" if span[-1] != "x" else "y")
                yield f"{kind} altered", safe.replace(span, altered, 1)
                break
    names = sorted(wp.tokens(safe)[2])
    if names:
        yield "name swapped", re.sub(rf"\b{re.escape(names[0])}\b", "Jordan", safe, count=1)
    yield "claim added", safe + " It is the fastest option available."
    yield "fact added", safe + " Over 2,000 teams already rely on it."


def evaluate(split):
    rows, safe_blocked, safe_reviews = [], 0, 0
    for item in DATA[split]:
        result = wp.compare(item["source"], item["safe"])
        if not result["safe"]:
            safe_blocked += 1
        safe_reviews += sum(1 for c in result["changes"] if c["severity"] == "review")
        rows.append({"kind": "safe rewrite", "blocked": not result["safe"],
                     "changes": [c.get("detail") for c in result["changes"]]})
        for kind, faulty in perturb(item["safe"]):
            if faulty == item["safe"]:
                continue
            result = wp.compare(item["source"], faulty)
            rows.append({"kind": kind, "blocked": not result["safe"], "changes": [c.get("detail") for c in result["changes"]]})
    faulty = [r for r in rows if r["kind"] != "safe rewrite"]
    by_kind = {}
    for r in faulty:
        hit = by_kind.setdefault(r["kind"], [0, 0])
        hit[0] += r["blocked"]
        hit[1] += 1
    return {"split": split, "safe_rewrites": len(DATA[split]), "safe_falsely_blocked": safe_blocked,
            "review_flags_on_safe": safe_reviews, "faulty": len(faulty), "faulty_blocked": sum(r["blocked"] for r in faulty),
            "recall": round(sum(r["blocked"] for r in faulty) / len(faulty), 3),
            "by_kind": {k: f"{a}/{b}" for k, (a, b) in sorted(by_kind.items())},
            "misses": [r for r in faulty if not r["blocked"]],
            "false_blocks": [r for r in rows if r["kind"] == "safe rewrite" and r["blocked"]]}


if __name__ == "__main__":
    splits = ["dev", "test"] if len(sys.argv) < 2 or sys.argv[1] == "all" else [sys.argv[1]]
    report = {s: evaluate(s) for s in splits}
    if "--out" in sys.argv:
        Path(sys.argv[sys.argv.index("--out") + 1]).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    for s, r in report.items():
        print(s, {k: r[k] for k in ("safe_rewrites", "safe_falsely_blocked", "review_flags_on_safe", "faulty", "faulty_blocked", "recall")})
        print("  ", r["by_kind"])
        for miss in r["misses"]:
            print("   MISS", miss["kind"], miss["changes"][:3])
        for fb in r["false_blocks"]:
            print("   FALSE BLOCK", fb["changes"][:4])
