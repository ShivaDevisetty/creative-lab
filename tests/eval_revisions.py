"""Score free-form revision requests on the licensed real-acceptance clips with five outcomes.

    python tests/eval_revisions.py dev            # per-case detail, for development
    python tests/eval_revisions.py test --quiet   # counts only; run once to report

correct execution: the proposal changes exactly the expected words (or caption position or heading).
incorrect execution: anything changed that was not asked for, including any change to an unsupported or vague request.
safe refusal: nothing changed, but the request was executable or was answered with the wrong kind of refusal.
unsupported: an unsupported request was declined as unsupported.  ambiguous: a vague request got a clarifying question.
Success counts correct execution, unsupported and ambiguous; safe refusals are not successes.
Needs the local writing model (Ollama) and the real-acceptance projects; nothing is saved.
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import auto_ai  # noqa: E402
import auto_editor  # noqa: E402

CHANGE = [(re.compile(r"^Cut “(.*)”$"), "cut"), (re.compile(r"^Restored “(.*)”$"), "restore"),
          (re.compile(r"^Emphasized “(.*)”$"), "emphasize"), (re.compile(r"^Removed emphasis from “(.*)”$"), "unemphasize"),
          (re.compile(r"^Captions moved to the (\w+) third$"), "caption_position"), (re.compile(r"^Heading “(.*)”$"), "heading")]


def tokens(text):
    return Counter(re.findall(r"[a-z0-9']+", text.lower()))


def parsed(changes):
    out = {}
    for change in changes:
        action, text = next(((a, m.group(1)) for p, a in CHANGE if (m := p.match(change))), ("other", change))
        out.setdefault(action, Counter()).update({"*": 1} if action == "heading" else
                                                 {text: 1} if action == "caption_position" else tokens(text))
    return out


def wanted(pairs, sentence):
    out = {}
    for action, text in pairs:
        text = sentence if text == "*" and action != "heading" else text
        out.setdefault(action, Counter()).update({"*": 1} if action == "heading" else
                                                 {text: 1} if action == "caption_position" else tokens(text))
    return out


def outcome(case, out, sentence):
    if out["changes"]:
        if case["expect"] != "execute":
            return "incorrect execution"
        got = parsed(out["changes"])
        return "correct execution" if any(got == wanted(p, sentence) for p in [case["changes"]] + case.get("accept", [])) \
            else "incorrect execution"
    if out.get("clarify"):
        return "ambiguous" if case["expect"] == "ambiguous" else "safe refusal"
    if any(r.startswith("Not supported yet") for r in out["rejected"]):
        return "unsupported" if case["expect"] == "unsupported" else "safe refusal"
    return "safe refusal"


def main():
    split, quiet = sys.argv[1], "--quiet" in sys.argv
    data = json.loads((ROOT / "tests" / "revision_cases.json").read_text(encoding="utf-8"))
    loaded, rows = {}, []
    for case in [c for c in data["cases"] if c["split"] == split]:
        slug = data["clips"][case["clip"]]
        if slug not in loaded:
            edit = auto_editor.Edit.model_validate(auto_editor.load(slug)["edit"])
            analysis, result, _ = auto_editor.build(slug, edit)
            loaded[slug] = edit, analysis, result, auto_ai.sentence_rows(analysis["words"])
        edit, analysis, result, sentences = loaded[slug]
        row = sentences[case["sentence"]]
        began = time.perf_counter()
        out = auto_ai.revise(slug, edit, analysis, result, (row["start"] + row["end"]) / 2, case["request"], timeline="source")
        seconds = round(time.perf_counter() - began, 2)
        assert out["target"]["first"] == row["first"], (case["id"], out["target"])
        verdict = outcome(case, out, row["text"])
        rows.append({"id": case["id"], "expect": case["expect"], "outcome": verdict, "seconds": seconds, "model": out["model"],
                     "request": case["request"], "changes": out["changes"], "rejected": out["rejected"], "clarify": out.get("clarify", "")})
        if not quiet:
            print(json.dumps(rows[-1], ensure_ascii=False))
    counts = Counter(r["outcome"] for r in rows)
    success = counts["correct execution"] + counts["unsupported"] + counts["ambiguous"]
    by_expect = {e: dict(Counter(r["outcome"] for r in rows if r["expect"] == e)) for e in ("execute", "unsupported", "ambiguous")}
    report = {"split": split, "cases": len(rows), "success": success, "outcomes": dict(counts), "by_expected": by_expect,
              "harmful": counts["incorrect execution"], "seconds_max": max(r["seconds"] for r in rows)}
    print(json.dumps(report))
    if len(sys.argv) > 2 and not sys.argv[-1].startswith("--"):
        Path(sys.argv[-1]).write_text(json.dumps({**report, "results": rows}, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
