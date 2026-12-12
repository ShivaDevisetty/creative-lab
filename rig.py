"""2D character rigs: parts on joints, keyframed poses, cycles, ground contacts and spring follow-through.

A rig is a validated document. evaluate() turns it into world transforms for every frame, deterministically:
tracks give each part's local pose (angle, offset, scale and, for polygons, the drawing itself); springs add
follow-through to parts that hang off a moving parent; contacts pin a point of a part to the ground and move the
whole character instead, so planted feet carry a walk across the frame. The same frames drive the browser preview
and the HyperFrames render (baked CSS keyframes, one per frame), so both show the same motion.
"""
import json, math, re
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

import studio_documents

ID = r"^[a-z][a-z0-9-]{0,23}$"
COLOR = r"^#[0-9a-fA-F]{6}$"
MAX_FRAMES = 30 * 20


class Part(studio_documents.Document):
    """A drawing on a joint. Geometry is in the part's own coordinates, with the joint at 0,0."""
    id: str = Field(pattern=ID)
    parent: str = Field(default="", pattern=r"^$|" + ID[1:])
    x: float = Field(default=0, ge=-2000, le=2000)  # joint position in the parent's coordinates (the canvas for a root)
    y: float = Field(default=0, ge=-2000, le=2000)
    shape: Literal["polygon", "ellipse"] = "polygon"
    points: list[tuple[float, float]] = Field(default_factory=list, max_length=40)  # polygon outline
    rx: float = Field(default=20, gt=0, le=1000)  # ellipse radii and centre
    ry: float = Field(default=20, gt=0, le=1000)
    cx: float = Field(default=0, ge=-1000, le=1000)
    cy: float = Field(default=0, ge=-1000, le=1000)
    color: str = Field(default="#3d5a80", pattern=COLOR)
    z: int = Field(default=0, ge=-50, le=50)

    @model_validator(mode="after")
    def geometry(self):
        if self.shape == "polygon" and len(self.points) < 3:
            raise ValueError(f"Part {self.id} needs at least three outline points")
        return self


class Key(studio_documents.Document):
    t: float = Field(ge=0, le=20)
    angle: float = Field(default=0, ge=-720, le=720)
    dx: float = Field(default=0, ge=-2000, le=2000)
    dy: float = Field(default=0, ge=-2000, le=2000)
    scale: float = Field(default=1, gt=0, le=10)
    points: list[tuple[float, float]] | None = Field(default=None, max_length=40)  # a redrawn outline: inbetweens morph to it
    ease: Literal["linear", "smooth", "hold"] = "smooth"  # from this key to the next


class Track(studio_documents.Document):
    part: str = Field(pattern=ID)
    keys: list[Key] = Field(min_length=1, max_length=60)
    cycle: float | None = Field(default=None, gt=0, le=20)  # repeat every N seconds, wrapping the last key to the first


class Contact(studio_documents.Document):
    """While active, the point (part coordinates) stays where it was when the contact began; the character moves."""
    part: str = Field(pattern=ID)
    x: float = Field(default=0, ge=-1000, le=1000)
    y: float = Field(default=0, ge=-1000, le=1000)
    start: float = Field(ge=0, le=20)
    end: float = Field(gt=0, le=20)
    every: float | None = Field(default=None, gt=0, le=20)  # repeat the window every N seconds (a cycle's plants)


class Spring(studio_documents.Document):
    """Follow-through: the part lags its parent's turning and settles, like hair, a tail or a loose sleeve."""
    part: str = Field(pattern=ID)
    stiffness: float = Field(default=80, ge=1, le=1000)
    damping: float = Field(default=6, ge=0, le=100)
    limit: float = Field(default=45, gt=0, le=180)


class Rig(studio_documents.Document):
    name: str = Field(default="character", pattern=ID)
    width: int = Field(default=720, ge=64, le=1920)
    height: int = Field(default=720, ge=64, le=1920)
    seconds: float = Field(default=2, gt=0, le=20)
    fps: int = Field(default=30, ge=6, le=30)
    background: str = Field(default="", pattern=r"^$|^#[0-9a-fA-F]{6}$")  # empty: transparent
    parts: list[Part] = Field(min_length=1, max_length=30)
    tracks: list[Track] = Field(default_factory=list, max_length=30)
    contacts: list[Contact] = Field(default_factory=list, max_length=20)
    springs: list[Spring] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def joined(self):
        ids = [p.id for p in self.parts]
        if len(set(ids)) != len(ids):
            raise ValueError("Part names must be unique")
        known = set(ids)
        for p in self.parts:
            seen, at = {p.id}, p
            while at.parent:
                if at.parent not in known:
                    raise ValueError(f"Part {at.id} hangs from {at.parent}, which is not in the rig")
                if at.parent in seen:
                    raise ValueError(f"Part {p.id} is in a loop of parents")
                seen.add(at.parent)
                at = next(q for q in self.parts if q.id == at.parent)
        for row in [*self.tracks, *self.contacts, *self.springs]:
            if row.part not in known:
                raise ValueError(f"{type(row).__name__} names {row.part}, which is not in the rig")
        for track in self.tracks:
            part = next(p for p in self.parts if p.id == track.part)
            for key in track.keys:
                if key.points is not None and (part.shape != "polygon" or len(key.points) != len(part.points)):
                    raise ValueError(f"A redrawn {part.id} must keep its {len(part.points)} outline points")
            if track.cycle and any(k.t > track.cycle for k in track.keys):
                raise ValueError(f"Keys of {track.part} must fall inside its {track.cycle} s cycle")
        if len({t.part for t in self.tracks}) != len(self.tracks):
            raise ValueError("Use one track per part")
        if any(c.end <= c.start for c in self.contacts):
            raise ValueError("A contact must end after it starts")
        if self.seconds * self.fps > MAX_FRAMES:
            raise ValueError(f"Keep the rig within {MAX_FRAMES} frames")
        return self


def ease(kind, u):
    return 0. if kind == "hold" else u * u * (3 - 2 * u) if kind == "smooth" else u


def sample(track, t):
    """The local pose of a track at time t: angle, dx, dy, scale and outline (or None)."""
    keys = sorted(track.keys, key=lambda k: k.t)
    if track.cycle:
        t %= track.cycle
        keys = keys + [keys[0].model_copy(update={"t": keys[0].t + track.cycle})]  # wrap to the first key
        if t < keys[0].t:
            t += track.cycle
    if t <= keys[0].t or len(keys) == 1:
        a = b = keys[0]
        u = 0.
    elif t >= keys[-1].t:
        a = b = keys[-1]
        u = 0.
    else:
        k = max(i for i, key in enumerate(keys) if key.t <= t)
        a, b = keys[k], keys[k + 1]
        u = ease(a.ease, (t - a.t) / (b.t - a.t))
    mix = lambda p, q: p + (q - p) * u
    points = None
    if a.points is not None or b.points is not None:
        pa, pb = a.points or b.points, b.points or a.points
        points = [(mix(x0, x1), mix(y0, y1)) for (x0, y0), (x1, y1) in zip(pa, pb)]
    return mix(a.angle, b.angle), mix(a.dx, b.dx), mix(a.dy, b.dy), mix(a.scale, b.scale), points


def matrix(x, y, angle, scale):
    c, s = math.cos(math.radians(angle)) * scale, math.sin(math.radians(angle)) * scale
    return (c, s, -s, c, x, y)


def multiply(m, n):
    a, b, c, d, e, f = m
    p, q, r, s, t, u = n
    return (a * p + c * q, b * p + d * q, a * r + c * s, b * r + d * s, a * t + c * u + e, b * t + d * u + f)


def apply(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def evaluate(rig):
    """World transforms per frame: {"fps", "frames": [{part: {"m": [a..f], "points"?}}], "travel": [dx, dy]}."""
    parts = {p.id: p for p in rig.parts}
    order, placed = [], set()
    while len(order) < len(rig.parts):  # parents before children
        for p in rig.parts:
            if p.id not in placed and (not p.parent or p.parent in placed):
                order.append(p)
                placed.add(p.id)
    tracks = {t.part: t for t in rig.tracks}
    springs = {s.part: s for s in rig.springs}
    state = {s.part: [None, 0.] for s in rig.springs}  # lagging angle and its speed
    windows = []
    for c in rig.contacts:
        start = c.start
        while start < rig.seconds:
            windows.append((start, min(c.end + start - c.start, rig.seconds), c))
            if not c.every:
                break
            start += c.every
    offset, anchors, frames = [0., 0.], {}, []
    count = int(round(rig.seconds * rig.fps)) + 1
    for n in range(count):
        t = n / rig.fps
        local, turned, world = {}, {}, {}
        for p in order:
            angle, dx, dy, scale, points = sample(tracks[p.id], t) if p.id in tracks else (0., 0., 0., 1., None)
            parent_turn = turned.get(p.parent, 0.)
            if p.id in springs and p.parent:
                s, lag = springs[p.id], state[p.id]
                if lag[0] is None:
                    lag[0] = parent_turn
                for _ in range(4):  # semi-implicit Euler, four steps a frame
                    step = 1 / rig.fps / 4
                    lag[1] += (s.stiffness * (parent_turn - lag[0]) - s.damping * lag[1]) * step
                    lag[0] += lag[1] * step
                angle += max(-s.limit, min(s.limit, lag[0] - parent_turn))
            turned[p.id] = parent_turn + angle
            local[p.id] = (matrix(p.x + dx, p.y + dy, angle, scale), points)
        for p in order:
            m = local[p.id][0]
            world[p.id] = multiply(world[p.parent], m) if p.parent else m
        active = [w for w in windows if w[0] - 1e-9 <= t < w[1] - 1e-9]
        if active:
            start, end, c = max(active, key=lambda w: w[0])
            px, py = apply(world[c.part], c.x, c.y)
            if (start, id(c)) not in anchors:  # plant where the point is now
                anchors[(start, id(c))] = (px + offset[0], py + offset[1])
            ax, ay = anchors[(start, id(c))]
            offset = [ax - px, ay - py]
        frame = {}
        for p in order:
            a, b, c2, d, e, f = world[p.id]
            frame[p.id] = {"m": [round(a, 5), round(b, 5), round(c2, 5), round(d, 5), round(e + offset[0], 2), round(f + offset[1], 2)]}
            if local[p.id][1] is not None:
                frame[p.id]["points"] = [[round(x, 2), round(y, 2)] for x, y in local[p.id][1]]
        frames.append(frame)
    return {"fps": rig.fps, "seconds": rig.seconds, "frames": frames, "travel": [round(offset[0], 2), round(offset[1], 2)]}


def outline(points):
    return "M " + " L ".join(f"{x:.2f} {y:.2f}" for x, y in points) + " Z"


def composition(rig, motion=None):
    """A self-contained HyperFrames composition: each part's world transform (and redrawn outline) as one keyframe per frame."""
    import local_engines
    motion = motion or evaluate(rig)
    frames, last = motion["frames"], max(1, len(motion["frames"]) - 1)
    shapes, css = [], []
    for p in sorted(rig.parts, key=lambda p: p.z):
        steps = []
        for n, frame in enumerate(frames):
            row = frame[p.id]
            rule = f"transform: matrix({','.join(str(v) for v in row['m'])});"
            if "points" in row:
                rule += f" d: path('{outline(row['points'])}');"
            steps.append(f"{n / last * 100:.4f}% {{ {rule} }}")
        css.append(f"#p-{p.id} {{ transform-box: view-box; transform-origin: 0 0; animation: k-{p.id} {rig.seconds}s linear both; }}\n"
                   f"@keyframes k-{p.id} {{ {' '.join(steps)} }}")
        if p.shape == "polygon":
            shapes.append(f'<path id="p-{p.id}" d="{outline(p.points)}" fill="{p.color}"/>')
        else:
            shapes.append(f'<ellipse id="p-{p.id}" cx="{p.cx}" cy="{p.cy}" rx="{p.rx}" ry="{p.ry}" fill="{p.color}"/>')
    if rig.background:  # drawn in the SVG: HyperFrames captures the stage, not the page behind it
        shapes.insert(0, f'<rect width="{rig.width}" height="{rig.height}" fill="{rig.background}"/>')
    return f"""<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{local_engines.CSP}">
<style>
html, body {{ margin: 0; background: transparent; }}
svg {{ display: block; }}
{chr(10).join(css)}
</style></head>
<body>
<div id="stage" data-composition-id="studio-rig" data-no-timeline data-start="0" data-duration="{rig.seconds}" data-width="{rig.width}" data-height="{rig.height}">
  <svg class="clip" data-start="0" data-duration="{rig.seconds}" data-track-index="0" width="{rig.width}" height="{rig.height}" viewBox="0 0 {rig.width} {rig.height}">
  {chr(10).join(shapes)}
  </svg>
</div>
</body></html>
"""


def walker():
    """A starter rig: a walking figure with a two-step cycle, planted feet and a swinging ponytail."""
    leg = [(-9, 0), (9, 0), (7, 70), (-7, 70)]
    shin = [(-7, 0), (7, 0), (6, 66), (-6, 66)]
    foot = [(-8, -4), (26, -4), (26, 8), (-8, 8)]
    arm = [(-6, 0), (6, 0), (5, 62), (-5, 62)]
    parts = [
        {"id": "hips", "x": 200, "y": 400, "points": [(-26, -10), (26, -10), (22, 14), (-22, 14)], "color": "#293241", "z": 0},
        {"id": "torso", "parent": "hips", "x": 0, "y": -8, "points": [(-28, -120), (28, -120), (24, 0), (-24, 0)], "color": "#3d5a80", "z": 2},
        {"id": "head", "parent": "torso", "x": 0, "y": -122, "shape": "ellipse", "rx": 24, "ry": 28, "cx": 0, "cy": -28, "color": "#e0a98b", "z": 4},
        {"id": "ponytail", "parent": "head", "x": -20, "y": -40, "points": [(0, -6), (6, 0), (-4, 46), (-12, 40)], "color": "#5b3a29", "z": 3},
        {"id": "thigh-l", "parent": "hips", "x": -10, "y": 6, "points": leg, "color": "#1d3557", "z": -1},
        {"id": "shin-l", "parent": "thigh-l", "x": 0, "y": 70, "points": shin, "color": "#1d3557", "z": -1},
        {"id": "foot-l", "parent": "shin-l", "x": 0, "y": 66, "points": foot, "color": "#14213d", "z": -1},
        {"id": "thigh-r", "parent": "hips", "x": 10, "y": 6, "points": leg, "color": "#457b9d", "z": 1},
        {"id": "shin-r", "parent": "thigh-r", "x": 0, "y": 70, "points": shin, "color": "#457b9d", "z": 1},
        {"id": "foot-r", "parent": "shin-r", "x": 0, "y": 66, "points": foot, "color": "#14213d", "z": 1},
        {"id": "arm-l", "parent": "torso", "x": -18, "y": -110, "points": arm, "color": "#98c1d9", "z": 1},
        {"id": "arm-r", "parent": "torso", "x": 18, "y": -110, "points": arm, "color": "#98c1d9", "z": 5},
    ]
    stride = lambda a, b: [{"t": 0, "angle": a}, {"t": .5, "angle": b}]
    tracks = [
        {"part": "thigh-l", "cycle": 1, "keys": stride(20, -20)}, {"part": "thigh-r", "cycle": 1, "keys": stride(-20, 20)},
        # the knee bends while its leg swings forward (off the ground)
        {"part": "shin-l", "cycle": 1, "keys": [{"t": 0, "angle": 0}, {"t": .25, "angle": 35}, {"t": .5, "angle": 0}]},
        {"part": "shin-r", "cycle": 1, "keys": [{"t": 0, "angle": 0}, {"t": .5, "angle": 0}, {"t": .75, "angle": 35}]},
        {"part": "arm-l", "cycle": 1, "keys": stride(-24, 24)}, {"part": "arm-r", "cycle": 1, "keys": stride(24, -24)},
        {"part": "hips", "cycle": .5, "keys": [{"t": 0, "dy": 0}, {"t": .25, "dy": -8}]},
        {"part": "torso", "cycle": 1, "keys": [{"t": 0, "angle": -4, "points": [(-28, -120), (28, -120), (24, 0), (-24, 0)]},
                                                {"t": .5, "angle": -4, "points": [(-30, -116), (30, -116), (24, 0), (-24, 0)]}]},
    ]
    # each foot is planted while its leg sweeps from front to back, so the figure walks forward (right); the heel is the contact
    contacts = [{"part": "foot-r", "x": 0, "y": 8, "start": 0, "end": .5, "every": 1},
                {"part": "foot-l", "x": 0, "y": 8, "start": .5, "end": 1, "every": 1}]
    springs = [{"part": "ponytail", "stiffness": 60, "damping": 4, "limit": 40}]
    return Rig.model_validate({"name": "walker", "width": 960, "height": 540, "seconds": 3, "fps": 30, "background": "#f1faee",
                               "parts": parts, "tracks": tracks, "contacts": contacts, "springs": springs})


def report(rig, motion):
    """Measured checks: contact slip (px) while planted, spring settle, travel."""
    slips = []
    for c in rig.contacts:
        start = c.start
        while start < rig.seconds:
            n0, n1 = int(round(start * rig.fps)), int(round(min(c.end + start - c.start, rig.seconds) * rig.fps)) - 1
            spots = [apply(motion["frames"][n][c.part]["m"], c.x, c.y) for n in range(n0, min(n1, len(motion["frames"]) - 1) + 1)]
            if len(spots) > 1:
                slips.append(max(math.dist(spots[0], s) for s in spots))
            if not c.every:
                break
            start += c.every
    return {"frames": len(motion["frames"]), "travel_px": motion["travel"], "contact_windows": len(slips),
            "max_contact_slip_px": round(max(slips), 3) if slips else None}


def run_job(project, params, out, progress):
    """Queue worker: render a rig with HyperFrames to WebM (alpha) or MP4, and write the measured report beside it."""
    import local_engines, tempfile
    rig = Rig.model_validate(params["rig"])
    motion = evaluate(rig)
    progress(0, 1, "Rendering the rig")
    with tempfile.TemporaryDirectory() as work:
        (Path(work) / "index.html").write_text(composition(rig, motion), encoding="utf-8")
        timing = local_engines.hyperframes_render(work, out, fmt=Path(out).suffix.lstrip("."), fps=rig.fps, workers=2)
    return report(rig, motion) | {"render": timing}


def save_name(name):
    if not re.fullmatch(ID, name):
        raise ValueError("Name the rig with lowercase letters, digits and hyphens")
    return name + ".rig.json"


if __name__ == "__main__":
    r = walker()
    print(json.dumps(report(r, evaluate(r))))
