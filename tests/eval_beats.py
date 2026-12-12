"""Score beats.py on synthetic beds with known beat times, and on beds with no pulse.

python tests/eval_beats.py [extra.wav ...] [folder ...]   # FFmpeg on PATH
Extra files are reported without a reference. A folder with provenance.json ({"tracks": [{"file", "bpm", ...}]})
is scored against each track's catalogue tempo: exact (within 4%) and within a metrical octave (x1/2, x2, x1/3, x3).

Beds are generated with FFmpeg: a kick on every beat, hats on the off-beats, optional snare on 2 and 4,
a held chord and noise, at several tempos and start offsets, some with swing and tempo drift.
A beat counts as found within 70 ms of a reference beat (the usual MIREX tolerance).
"""
import json, math, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import beats  # noqa: E402

TOLERANCE = .07


def bed(path, bpm, offset, seconds=30, snare=False, hats=.25, noise=.05, drift=0., kick=1.):
    p = 60 / bpm
    # local beat phase with a slow linear tempo drift: period p*(1+drift*t/seconds)
    phase = f"(t-{offset})/{p}" if not drift else f"(t-{offset})/{p}/(1+{drift}*t/{2 * seconds})"
    pos = f"mod({phase}+64,1)*{p}"  # seconds since the last beat
    two = f"mod(floor({phase}+64),2)"  # 1 on beats 2 and 4
    expr = (f"{kick}*0.8*sin(2*PI*55*t)*exp(-{pos}*28)*gte(t,{offset})"
            f"+{hats}*(random(0)*2-1)*exp(-mod({phase}*2+64,1)*{p / 2}*90)*gte(t,{offset})"
            + (f"+0.5*(random(1)*2-1)*exp(-{pos}*22)*{two}*gte(t,{offset})" if snare else "")
            + f"+0.12*(sin(2*PI*220*t)+sin(2*PI*277*t)+sin(2*PI*330*t))+{noise}*(random(2)*2-1)")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d={seconds}",
                    "-ac", "1", str(path)], check=True)
    times, k = [], 0
    while True:
        # invert the drifted phase: beat k at t where phase == k
        t = offset + k * p if not drift else _solve(k, p, offset, drift, seconds)
        if t >= seconds - .05:
            return times
        times.append(t)
        k += 1


def _solve(k, p, offset, drift, seconds):
    lo, hi = offset, offset + 4 * seconds
    for _ in range(60):
        mid = (lo + hi) / 2
        if (mid - offset) / p / (1 + drift * mid / (2 * seconds)) < k:
            lo = mid
        else:
            hi = mid
    return lo


def f_measure(found, reference):
    used, hits = set(), 0
    for t in found:
        match = next((i for i, r in enumerate(reference) if i not in used and abs(r - t) <= TOLERANCE), None)
        if match is not None:
            used.add(match)
            hits += 1
    precision, recall = hits / max(1, len(found)), hits / max(1, len(reference))
    return round(2 * precision * recall / max(1e-9, precision + recall), 3)


CASES = [  # name, bpm, offset, options
    ("80 plain", 80, .31, {}), ("96 snare", 96, .12, {"snare": True}), ("110 sparse hats", 110, .5, {"hats": .1}),
    ("120 snare", 120, .05, {"snare": True}), ("128 noisy", 128, .27, {"noise": .2}), ("140 snare", 140, .4, {"snare": True}),
    ("150 plain", 150, .2, {}), ("100 drift 4%", 100, .1, {"drift": .04}), ("72 soft kick", 72, .6, {"kick": .5, "snare": True}),
    ("170 fast", 170, .15, {"hats": .15}),
]
NEGATIVE = [("held chord", "aevalsrc='0.2*(sin(2*PI*220*t)+sin(2*PI*277*t)+sin(2*PI*330*t))':s=44100:d=30"),
            ("white noise", "anoisesrc=d=30:c=white:a=0.3"), ("pink noise", "anoisesrc=d=30:c=pink:a=0.4")]


def main():
    rows = []
    with tempfile.TemporaryDirectory() as work:
        for name, bpm, offset, options in CASES:
            path = Path(work) / f"{bpm}.wav"
            reference = bed(path, bpm, offset, **options)
            out = beats.track(path)
            found = [t for t, _ in out["beats"]]
            octave = out["bpm"] and min(abs(out["bpm"] / bpm - r) for r in (.5, 1, 2)) < .04
            rows.append({"case": name, "bpm": bpm, "found_bpm": out["bpm"], "tempo_ok": abs(out["bpm"] - bpm) / bpm < .04 if out["bpm"] else False,
                         "octave_ok": bool(octave), "confidence": out["confidence"], "f_measure": f_measure(found, reference),
                         "snap": out["confidence"] >= beats.SNAP_CONFIDENCE})
        for name, source in NEGATIVE:
            path = Path(work) / "negative.wav"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", source, "-ac", "1", str(path)], check=True)
            out = beats.track(path)
            rows.append({"case": name, "bpm": None, "found_bpm": out["bpm"], "confidence": out["confidence"],
                         "snap": out["confidence"] >= beats.SNAP_CONFIDENCE})
    real = []
    for folder in [Path(a) for a in sys.argv[1:] if (Path(a) / "provenance.json").is_file()]:
        for t in json.loads((folder / "provenance.json").read_text(encoding="utf-8"))["tracks"]:
            out = beats.track(folder / t["file"])
            ratio = out["bpm"] / t["bpm"] if out["bpm"] else 0
            real.append({"case": t["piece"], "bpm": t["bpm"], "drums": "Drum" in t["instruments"], "found_bpm": out["bpm"],
                         "confidence": out["confidence"], "tempo_ok": abs(ratio - 1) < .04,
                         "octave_ok": any(abs(ratio / m - 1) < .04 for m in (1, .5, 2, 1 / 3, 3)),
                         "snap": out["confidence"] >= beats.SNAP_CONFIDENCE})
    for extra in [a for a in sys.argv[1:] if not (Path(a) / "provenance.json").is_file()]:
        out = beats.track(extra)
        gaps = [b[0] - a[0] for a, b in zip(out["beats"], out["beats"][1:])]
        mean = sum(gaps) / max(1, len(gaps))
        rows.append({"case": Path(extra).name, "bpm": None, "found_bpm": out["bpm"], "confidence": out["confidence"],
                     "snap": out["confidence"] >= beats.SNAP_CONFIDENCE, "beats": len(out["beats"]),
                     "interval_sd_ms": round(1000 * math.sqrt(sum((g - mean) ** 2 for g in gaps) / max(1, len(gaps))), 1)})
    positive = [r for r in rows if r["bpm"]]
    summary = {"tempo_correct": sum(r["tempo_ok"] for r in positive), "tempo_within_octave": sum(r["octave_ok"] for r in positive),
               "positives": len(positive), "mean_f_measure": round(sum(r["f_measure"] for r in positive) / len(positive), 3),
               "positives_snapped": sum(r["snap"] for r in positive),
               "negatives_snapped": sum(r["snap"] for r in rows if not r["bpm"] and r["case"] in {n for n, _ in NEGATIVE})}
    if real:
        snapped = [r for r in real if r["snap"]]
        summary["real"] = {"tracks": len(real), "tempo_correct": sum(r["tempo_ok"] for r in real),
                           "tempo_within_octave": sum(r["octave_ok"] for r in real), "snapped": len(snapped),
                           "snapped_within_octave": sum(r["octave_ok"] for r in snapped)}
    print(json.dumps({"rows": rows + real, "summary": summary}, indent=1))


if __name__ == "__main__":
    main()
