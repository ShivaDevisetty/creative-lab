"""Beat tracking for a music bed, in pure Python over an FFmpeg decode.

Onset strength is the rise in log energy per 23 ms frame. The tempo is the autocorrelation peak of
that envelope between 60 and 180 BPM, summed over one to four beats and weighted towards 120 BPM to settle octave doubts. The phase is
the offset whose beat grid collects the most onset strength, and each beat then follows the music
within a tenth of a beat. Confidence is how periodic the envelope is at the chosen tempo; a bed with
no steady pulse (speech, noise, a held pad) scores low and is not snapped to.
"""
import functools, math, subprocess
from array import array
from pathlib import Path

RATE, HOP = 11025, 256
FPS = RATE / HOP
MAX_SECONDS = 600
SNAP_CONFIDENCE = .35  # calibrated on synthetic beds, noise, speech and a development set of licensed music; see docs/auto-editor.md
SNAP_WINDOW = (.25, .1)  # seconds an effect may start earlier or later to land on a beat: a little early reads as in time, late does not
CUT_WINDOW = (.3, .3)  # seconds a cut may move inside its pause (the pause bounds it further)
FLOOR = .2  # log-energy rise per 23 ms (about 0.9 dB) below which nothing starts: swells and tremolo are not beats


def envelope(path):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-t", str(MAX_SECONDS), "-ac", "1", "-ar", str(RATE),
                          "-f", "f32le", "-"], capture_output=True, check=True, timeout=120).stdout
    x = array("f")
    x.frombytes(raw[:len(raw) // 4 * 4])
    # a 46 ms window over 23 ms hops averages out the fast ripple of held chords
    energy = [math.log1p(1e4 * math.fsum(v * v for v in x[i:i + 2 * HOP]) / (2 * HOP)) for i in range(0, len(x) - 2 * HOP + 1, HOP)]
    onset = [max(0., b - a - FLOOR) for a, b in zip(energy, energy[1:])]  # the floor ignores the ripple of held tones
    # subtract a 1 s running mean so steady loudness changes do not count as onsets
    half, prefix = int(FPS / 2), [0.]
    for v in onset:
        prefix.append(prefix[-1] + v)
    return [max(0., v - (prefix[min(len(onset), i + half)] - prefix[max(0, i - half)]) / (min(len(onset), i + half) - max(0, i - half)))
            for i, v in enumerate(onset)]


def autocorrelation(o, lag):
    return math.fsum(a * b for a, b in zip(o, o[lag:])) / max(1, len(o) - lag)


def track(path):
    path = Path(path)
    stat = path.stat()
    return _track(str(path), stat.st_size, stat.st_mtime_ns)


@functools.lru_cache(maxsize=8)
def _track(path, size, mtime):
    o = envelope(path)
    seconds = len(o) / FPS
    if seconds < 4 or not any(o):
        return {"bpm": None, "confidence": 0., "beats": [], "seconds": round(seconds, 2)}
    mean = math.fsum(o) / len(o)
    c = [v - mean for v in o]
    for _ in range(2):  # smooth, so a period between two whole frames still correlates
        c = [.25 * a + .5 * b + .25 * d for a, b, d in zip([c[0]] + c, c, c[1:] + [c[-1]])]
    zero = autocorrelation(c, 0) or 1
    lags = range(int(60 * FPS / 180), int(60 * FPS / 60) + 2)
    r = {lag: autocorrelation(c, lag) / zero for lag in range(lags.start - 1, 4 * lags.stop + 2)}
    prior = lambda lag: math.exp(-.5 * (math.log2(60 * FPS / lag / 120) / 1) ** 2)
    # a comb over 1-4 beats: the true beat also repeats at 3 and 4 beats, where a 1.5-beat lag does not
    best = max(lags, key=lambda lag: sum(r[k * lag] / k for k in range(1, 5)) * prior(lag))
    confidence = max(0., min(1., r[best]))
    near = lambda t: max(o[max(0, round(t) - 1):round(t) + 2])
    grid = lambda period, p: math.fsum(near(p + k * period) for k in range(int((len(o) - p - 2) / period))) / ((len(o) - p) / period)
    # period and phase together, to a fiftieth of a frame: a small period error drifts a whole beat over a long bed
    period, phase = max(((best + d / 50, p) for d in range(-60, 61) for p in range(int(best + d / 50))), key=lambda q: grid(*q))
    beats, t, reach = [], float(phase), max(1, round(period * .1))
    while t < len(o) - 1:
        i = max(range(max(0, round(t) - reach), min(len(o), round(t) + reach + 1)), key=lambda j: (o[j], -abs(j - t)))
        if o[i] <= 0:
            i = round(t)
        beats.append(i)
        t = i + period
    top = sorted(o)[int(.95 * (len(o) - 1))] or 1
    return {"bpm": round(60 * FPS / period, 1), "confidence": round(confidence, 3), "seconds": round(seconds, 2),
            "beats": [[round((i + 1) / FPS, 3), round(min(1., o[i] / top), 2)] for i in beats]}


def snap(beat, t, window=SNAP_WINDOW, minimum=SNAP_CONFIDENCE):
    """The time of the nearest beat within the window, or t when the music has no confident pulse there."""
    if not beat or beat["confidence"] < minimum:
        return t
    early, late = window
    near = [b for b, strength in beat["beats"] if -early <= b - t <= late and strength >= .2]
    return min(near, key=lambda b: abs(b - t)) if near else t


if __name__ == "__main__":
    import json, sys
    out = track(sys.argv[1])
    print(json.dumps(out | {"beats": out["beats"][:8], "count": len(out["beats"])}))
