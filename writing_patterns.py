"""Find and remove common AI-writing patterns without changing what the text claims.

The pattern list is adapted from blader/humanizer (MIT, commit a32f2440), which describes 26 patterns; the ones below
are those a regular expression can find reliably. A rewrite comes from the approved local writing model and is checked
in code: it may not add numbers, names or promotional claims that the original did not contain. This is an editing aid
for clearer writing. It does not score text against AI detectors and is not meant to hide authorship.
"""
import re

PATTERNS = [  # (id, name, regex, advice)
    ("not-x-but-y", "Not X but Y", r"\bnot (?:just|only|merely|simply) [^.!?]{1,60}?,? but\b|\b(?:isn't|is not|wasn't|was not) (?:just |only )?about [^.!?]{1,50}[.;,—-] ?(?:it's|it is|it was)\b",
     "State the point directly instead of staging it against something nobody said."),
    ("ai-words", "Overused AI words", r"\b(?:delve[sd]?|tapestry|testament|pivotal|realm|seamless(?:ly)?|robust|leverag(?:e|es|ed|ing)|elevate[sd]?|unlock(?:s|ed)?|harness(?:es|ed)?|vibrant|intricate|multifaceted|underscore[sd]?|showcas(?:e|es|ed|ing)|foster(?:s|ed|ing)?|embark(?:s|ed)?|ever-evolving|game-chang(?:er|ing)|cutting-edge|navigat(?:e|ing) the complexities)\b",
     "Use the plain word you would say aloud."),
    ("inflated", "Inflated significance", r"\b(?:plays? an? (?:crucial|vital|pivotal|key|significant) role|stands? as an? (?:testament|reminder)|serves? as an? (?:reminder|testament)|marks? an? (?:significant|pivotal) (?:moment|shift|milestone)|underscores? the importance)\b",
     "Say what happened or what it does; let the reader judge its importance."),
    ("ing-tail", "Shallow -ing phrase", r", (?:highlighting|underscoring|showcasing|emphasizing|emphasising|reflecting|symbolizing|ensuring|fostering|contributing to) [^.!?]{3,}",
     "Cut the trailing commentary or make it its own sentence with a subject."),
    ("sales", "Sales language", r"\b(?:revolutionary|world-class|unparalleled|best-in-class|must-have|next-level|transform your|supercharge|effortless(?:ly)?|unleash)\b",
     "Replace the adjective with the specific fact that would justify it, or remove it."),
    ("authority", "Borrowed authority", r"\b(?:experts (?:say|agree|believe)|studies (?:show|have shown|suggest)|research (?:shows|suggests|has shown)|it is widely (?:known|accepted)|many believe)\b",
     "Name the source or drop the appeal."),
    ("residue", "Chatbot residue", r"(?:\bI hope this helps\b|^\s*Certainly[!,.]|\bGreat question\b|\bAs an AI\b|\bLet me know if\b|\bFeel free to\b|\bHere(?:'s| is) (?:a|an|the|your) (?:revised|rewritten|polished|improved)\b)",
     "Remove conversation leftovers from the finished text."),
    ("knowledge-limit", "Knowledge-limit disclaimer", r"\b(?:as of my (?:last|latest) (?:update|training)|my knowledge cutoff|I don't have (?:access to )?real-time)\b",
     "Remove the disclaimer; check the fact instead."),
    ("about-document", "Writing about the document", r"\b(?:In this (?:article|post|guide|video|document)|This (?:article|post|guide|document) (?:will )?(?:explores?|discuss(?:es)?|delves?|covers?|aims))\b",
     "Start with the subject, not with what the text is about to do."),
    ("hedges", "Stacked qualifiers", r"\b(?:arguably|potentially|perhaps|possibly|somewhat|relatively|fairly|quite|rather|generally)\W+(?:\w+\W+)?(?:arguably|potentially|perhaps|possibly|somewhat|relatively|fairly|quite|rather|generally|may|might|could)\b",
     "Keep one qualifier, where the uncertainty actually is."),
    ("curly-quotes", "Curly quotation marks", r"[“”‘’]", "Use straight quotation marks."),
    ("bold", "Bold as decoration", r"\*\*[^*\n]{1,80}\*\*", "Keep bold for the one thing a skimming reader must not miss."),
]
COMPILED = [(pid, name, re.compile(rx, re.I | re.M), advice) for pid, name, rx, advice in PATTERNS]
CLAIMS = re.compile(r"\b(?:guarantee[sd]?|proven|best|#1|number one|fastest|cheapest|leading|only|first|always|never|certified|award-winning|"
                    r"scientifically|clinically|risk-free|free)\b", re.I)
SENTENCE = re.compile(r"(?<=[.!?])\s+")


def check(text):
    """Findings: each pattern match with its position, plus dash overuse (more than one dash per 120 words)."""
    found = []
    for pid, name, rx, advice in COMPILED:
        for m in rx.finditer(text):
            if pid == "bold" and len(re.findall(r"\*\*[^*\n]+\*\*", text)) <= 2:
                break
            found.append({"pattern": pid, "name": name, "start": m.start(), "end": m.end(), "excerpt": m.group(0)[:80], "advice": advice})
    dashes = [m for m in re.finditer(r"—| – | - ", text)]
    if dashes and len(dashes) * 120 > max(1, len(text.split())):
        found += [{"pattern": "dashes", "name": "Dashes as the universal connector", "start": m.start(), "end": m.end(), "excerpt": m.group(0),
                   "advice": "Use a full stop, comma or colon where it fits the sentence."} for m in dashes]
    return sorted(found, key=lambda row: row["start"])


def tokens(text):
    numbers = {re.sub(r"[,\s]", "", n) for n in re.findall(r"\d[\d,.\s]*\d|\d", text)}
    lowered = {w.lower() for w in re.findall(r"[A-Za-z][\w'-]*", text)}
    names = set()
    for sentence in SENTENCE.split(text):
        names |= {w for w in re.findall(r"[A-Za-z][\w'-]*", sentence)[1:] if w[0].isupper() and w.lower() != "i"}
    return numbers, lowered, names


def added(source, revised):
    """What a rewrite introduces that the source does not support: numbers, names and claim words."""
    numbers, words, _ = tokens(source)
    new_numbers, _, new_names = tokens(revised)
    out = [f"number {n}" for n in sorted(new_numbers - numbers)]
    out += [f"name {n}" for n in sorted(new_names) if n.lower() not in words]
    out += [f"claim word '{w}'" for w in sorted({m.group(0).lower() for m in CLAIMS.finditer(revised)}) if w not in words]
    return out


def humanize(chat, model, text, *, config, project):
    """Rewrite with the local model, guided by the patterns found; the result is checked, never trusted."""
    before = check(text)
    fixes = list(dict.fromkeys(f'"{row["excerpt"].strip()}" ({row["name"]}): {row["advice"]}' for row in before))
    directive = ("Edit this text so it reads like a careful human writer. Keep the author's meaning, facts, order and register. "
                 "Do not add numbers, names, examples, claims or praise that are not in the text. Use plain words and straight quotes. "
                 "Return only the edited text in the draft field."
                 + ("\nThe text must change. Rewrite or remove each of these passages; none of them may appear in your draft:\n- "
                    + "\n- ".join(fixes) if fixes else ""))
    result = chat(model, "refinement", directive + "\n\nText:\n" + text, config=config, project=project)
    draft = result["structured"]["draft"].strip()
    after = check(draft)
    dropped = sorted(tokens(text)[0] - tokens(draft)[0])  # a number written out in words also lands here: check it
    return result | {"text": draft, "before": before, "after": after, "added": added(text, draft), "dropped_numbers": dropped,
                     "source": "Patterns adapted from blader/humanizer (MIT)"}


if __name__ == "__main__":
    sample = ("In this article, we delve into editing. Editing isn't just about cutting, it's about rhythm — and rhythm — matters. "
              "It plays a crucial role, showcasing your voice. I hope this helps!")
    kinds = {row["pattern"] for row in check(sample)}
    assert {"about-document", "ai-words", "not-x-but-y", "inflated", "ing-tail", "residue", "dashes"} <= kinds, kinds
    assert added("We cut 3 clips for Maya.", "We cut 4 clips for Maya and Sam, guaranteed.") == ["number 4", "name Sam", "claim word 'guaranteed'"]
    assert added("We cut 3 clips for Maya.", "For Maya, we cut 3 clips.") == []
    print("ok")
