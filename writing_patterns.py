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


UNITS = "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
WORD_NUMBER = re.compile(r"\b(?:(" + "|".join(TENS) + r")(?:[- ](one|" + "|".join(UNITS[:8]) + r"))?|(" + "|".join(UNITS) + r"))\b", re.I)


def word_numbers(text):
    """Written-out numbers from two to ninety-nine ("eighty" -> 80); "one" is left out because it is usually a pronoun."""
    found = set()
    for tens, unit, small in WORD_NUMBER.findall(text):
        if small:
            found.add(str(UNITS.index(small.lower()) + 2))
        else:
            found.add(str((TENS.index(tens.lower()) + 2) * 10 + (0 if not unit else 1 if unit.lower() == "one" else UNITS.index(unit.lower()) + 2)))
    return found


def tokens(text):
    # Thousands separators and decimals stay inside one number; "14, 2025" is two numbers.
    numbers = {n.replace(",", "") for n in re.findall(r"\d+(?:[.,]\d+)*", text)} | word_numbers(text)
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


# ---------------------------------------------------------------- factual preservation

PROTECTED = [  # (kind, regex): spans a rewrite must keep verbatim
    ("url", r"\bhttps?://[^\s)>\]\"']+[^\s)>\]\"'.,;:!?]|\bwww\.[^\s)>\]]+[^\s)>\].,;:!?]"),
    ("email", r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b"),
    ("code", r"`[^`\n]+`"),
    ("command", r"(?m)^\s*(?:\$|>|PS>)\s*\S.*$|\b(?:npm|npx|pip|python|py|git|docker|kubectl|curl|ffmpeg|yarn|brew|apt|winget|cargo|go)"
                r"(?:\s+(?!(?:and|then|or|to|in|on|with|before|after|from|first|next|again)\b)(?:--?[\w=./:-]*\w|[\w./:@=-]*\w)){1,6}"),
    ("citation", r"\[\d+(?:\s*[,–-]\s*\d+)*\]|\((?:[A-Z][A-Za-z'-]+(?: et al\.)?(?: (?:and|&) [A-Z][A-Za-z'-]+)?),? (?:19|20)\d{2}[a-z]?\)"
                 r"|\bdoi:\s*\S+[^\s.,;]"),
    ("version", r"\bv?\d+\.\d+(?:\.\d+)+\b"),
    ("source", r"(?i)\b(?:according to [^,.;]+|(?:research|studies|data|evidence|surveys?|tests?|experts?) (?:shows?|suggests?|found|indicates?)|"
               r"(?:study|survey|report|review|trial) (?:shows|suggests|found|reported))\b"),
    ("term", r"\b(?:[A-Z]{2,}[A-Za-z0-9]*s?|[a-z]+[A-Z][A-Za-z0-9]*|[A-Z][a-z]+[A-Z][A-Za-z0-9]*|[a-z0-9]+(?:_[a-z0-9]+)+)\b"),
]
PROTECTED_RX = [(kind, re.compile(rx)) for kind, rx in PROTECTED]
NEGATION = re.compile(r"\b(?:not|no|never|none|nobody|nothing|neither|nor|without|cannot|can't|won't|don't|doesn't|didn't|isn't|aren't|wasn't|weren't)\b|n't\b", re.I)
HEDGE = re.compile(r"\b(?:may|might|could|possibly|probably|likely|perhaps|suggests?|appears?|seems?|about|around|approximately|roughly|"
                   r"up to|some|often|usually|typically|generally|normally|can)\b", re.I)
STRONG = re.compile(r"\b(?:will|always|definitely|certainly|exactly|precisely|guarantee[sd]?|proves?|proven|must|all|every|each|"
                    r"never fails|ensures?)\b", re.I)
SAME = {"each": "every", "all": "every"}  # universal quantifiers count as one word
IMPLICIT = re.compile(r"\b(?:optional|absent|missing|lacks?|lacking|fails?|failed|refuses?|rejects?|rejected|unable|unless|except|avoids?|"
                      r"prevents?|forbid\w*|prohibit\w*|declines?|unsupported|unavailable|unlikely|unknown|unclear|unchanged|"
                      r"unnecessary|optional|free of|\w+less)\b", re.I)
STOP = set("a an the and or but if of to in on at for with by from as is are was were be been being it its this that these those "
           "we you they he she i our your their his her them us there here so than then into about over under up down out not no".split())


def protected(text):
    """Facts a rewrite must keep: numbers, URLs, e-mail, code, commands, citations, versions, terms and names."""
    found = {}
    for kind, rx in PROTECTED_RX:
        for m in rx.finditer(text):
            found.setdefault(m.group(0).strip(), kind)
    numbers, _, names = tokens(text)
    for n in numbers:
        found.setdefault(n, "number")
    for n in names:
        found.setdefault(n, "name")
    return found


def kept(item, kind, revised, revised_numbers, revised_words):
    if kind == "source":  # who says so must survive, though the verb may change ("research shows" -> "research suggests")
        return item.split()[0].lower() in revised.lower() and bool(PROTECTED_RX[[k for k, _ in PROTECTED_RX].index("source")][1].search(revised))
    if kind == "number":
        return item in revised_numbers
    if kind == "name":
        return item.lower() in revised_words
    return item in revised or (kind == "term" and item.lower() in revised.lower())


def sentences(text):
    return [s.strip() for s in SENTENCE.split(text.replace("\n", " ")) if s.strip()]


def content(sentence):
    return {re.sub(r"(?:'s|s)$", "", w) for w in (x.lower() for x in re.findall(r"[A-Za-z0-9][\w'.-]*[A-Za-z0-9]|\w", sentence))
            if w not in STOP}


def similarity(a, b):
    x, y = content(a), content(b)
    return len(x & y) / len(x | y) if x | y else 1.0


def compare(source, revised, threshold=.3):
    """Before/after check of a rewrite. Flags removed or added facts, negation and certainty shifts, and sentences whose
    wording no longer matches any source sentence. A clean result means none of these checks fired, not that the meaning
    is unchanged: read the comparison."""
    changes = []
    source_facts, revised_facts = protected(source), protected(revised)
    numbers, words, _ = tokens(revised)
    for item, kind in source_facts.items():
        if not kept(item, kind, revised, numbers, words):
            changes.append({"kind": "removed", "severity": "block" if kind != "term" else "review", "fact": kind, "detail": item})
    src_numbers, src_words, _ = tokens(source)
    for item, kind in revised_facts.items():
        if kind in {"url", "email", "code", "command", "citation", "version"} and item not in source:
            changes.append({"kind": "added", "severity": "block", "fact": kind, "detail": item})
    changes += [{"kind": "added", "severity": "block", "fact": a.split(" ", 1)[0].replace("claim", "claim"), "detail": a} for a in added(source, revised)]
    src, new = sentences(source), sentences(revised)
    pairs, used = [], set()
    for s in src:
        best = max(((similarity(s, r), k) for k, r in enumerate(new)), default=(0, None))
        pairs.append({"source": s, "revised": new[best[1]] if best[1] is not None and best[0] >= threshold else None,
                      "similarity": round(best[0], 2)})
        if best[1] is not None and best[0] >= threshold:
            used.add(best[1])
            r = new[best[1]]
            if len(NEGATION.findall(s)) % 2 != len(NEGATION.findall(r)) % 2:
                # A negation added or dropped is a flip, unless a word that carries negation by itself ("optional",
                # "unsupported") appears on one side only: then the rewording may say the same thing.
                implied = {w.lower() for w in IMPLICIT.findall(s)} ^ {w.lower() for w in IMPLICIT.findall(r)}
                staged = any(pid == "not-x-but-y" and rx.search(s) for pid, _, rx, _ in COMPILED)  # removing it is the point
                flip = not implied and not staged
                changes.append({"kind": "negation", "severity": "block" if flip else "review", "source": s, "revised": r,
                                "detail": "Negation differs: the statement may now say the opposite" if flip
                                else "Negation is worded differently: check the statement still says the same thing"})
            strong = lambda text: {SAME.get(g.lower(), g.lower()) for g in STRONG.findall(text)}
            lost = {h.lower() for h in HEDGE.findall(s)} - {h.lower() for h in HEDGE.findall(r)}
            gained = strong(r) - strong(s)
            if gained and (lost or not HEDGE.search(r)):
                changes.append({"kind": "certainty", "severity": "block", "source": s, "revised": r,
                                "detail": f"More certain: adds {', '.join(sorted(gained))}" + (f", drops {', '.join(sorted(lost))}" if lost else "")})
            elif lost and not HEDGE.search(r):  # "could" -> "may" keeps the hedge
                changes.append({"kind": "certainty", "severity": "review", "source": s, "revised": r,
                                "detail": f"Qualifier removed: {', '.join(sorted(lost))}"})
        else:
            changes.append({"kind": "dropped", "severity": "block" if protected(s) else "review", "source": s,
                            "detail": "No sentence in the draft matches this one"})
    for k, r in enumerate(new):
        if k not in used and max((similarity(s, r) for s in src), default=0) < threshold:
            pairs.append({"source": None, "revised": r, "similarity": None})
            changes.append({"kind": "new", "severity": "review", "revised": r, "detail": "This sentence has no counterpart in your text"})
    return {"changes": changes, "pairs": pairs, "safe": not any(c["severity"] == "block" for c in changes),
            "protected": len(source_facts), "kept": len(source_facts) - sum(1 for c in changes if c["kind"] == "removed"),
            "note": "Fewer writing patterns is not evidence of accuracy. Read every flagged change before using the draft."}


def humanize(chat, model, text, *, config, project):
    """Rewrite with the local model, guided by the patterns found; the result is checked, never trusted."""
    before = check(text)
    if not before:  # nothing to fix: no model call, so nothing can be corrupted
        return {"text": text, "before": [], "after": [], "added": [], "dropped_numbers": [], "model": None, "metrics": None,
                "comparison": compare(text, text), "unchanged": True, "source": "Patterns adapted from blader/humanizer (MIT)"}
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
                     "comparison": compare(text, draft), "source": "Patterns adapted from blader/humanizer (MIT)"}


if __name__ == "__main__":
    sample = ("In this article, we delve into editing. Editing isn't just about cutting, it's about rhythm — and rhythm — matters. "
              "It plays a crucial role, showcasing your voice. I hope this helps!")
    kinds = {row["pattern"] for row in check(sample)}
    assert {"about-document", "ai-words", "not-x-but-y", "inflated", "ing-tail", "residue", "dashes"} <= kinds, kinds
    assert added("We cut 3 clips for Maya.", "We cut 4 clips for Maya and Sam, guaranteed.") == ["number 4", "name Sam", "claim word 'guaranteed'"]
    assert added("We cut 3 clips for Maya.", "For Maya, we cut 3 clips.") == []
    print("ok")
