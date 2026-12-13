"""Versioned Studio documents and safe SVG exports."""
import base64
import html
import io
import json
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from typing import Literal
import zipfile

from pydantic import BaseModel, ConfigDict, Field, model_validator

import execution

HEX = r"^#[0-9A-Fa-f]{6}$"
OUTPUTS = Path(__file__).resolve().parent / "studio-web"


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Layer(Document):
    kind: Literal["text", "rect", "ellipse", "image"]
    x: float = Field(default=30, ge=-4096, le=8192)
    y: float = Field(default=30, ge=-4096, le=8192)
    width: float = Field(default=180, ge=1, le=4096)
    height: float = Field(default=100, ge=1, le=4096)
    rotation: float = Field(default=0, ge=-360, le=360)
    opacity: float = Field(default=1, ge=0, le=1)
    fill: str = Field(default="#A991FA", pattern=HEX)
    text: str = Field(default="", max_length=300)
    font_size: int = Field(default=48, ge=8, le=384)
    font: Literal["sans-serif", "serif", "monospace"] = "sans-serif"
    file: str = Field(default="", max_length=128)


class Graphic(Document):
    version: Literal[1] = 1
    width: int = Field(default=1080, ge=64, le=4096)
    height: int = Field(default=1080, ge=64, le=4096)
    background: str = Field(default="#16151D", pattern=HEX)
    layers: list[Layer] = Field(default_factory=list, max_length=80)


class Scene(Document):
    title: str = Field(min_length=1, max_length=100)
    notes: str = Field(default="", max_length=1000)
    duration: float = Field(default=3, ge=.2, le=120)
    image: str = Field(default="", max_length=128)


class Storyboard(Document):
    version: Literal[1] = 1
    title: str = Field(default="Storyboard", max_length=100)
    scenes: list[Scene] = Field(default_factory=list, max_length=30)


class Datum(Document):
    label: str = Field(min_length=1, max_length=40)
    value: float = Field(ge=0, le=1e12)


class Chart(Document):
    version: Literal[1] = 1
    title: str = Field(default="Data chart", max_length=100)
    kind: Literal["bar", "line", "donut"] = "bar"
    color: str = Field(default="#A991FA", pattern=HEX)
    data: list[Datum] = Field(default_factory=list, max_length=24)


class Cue(Document):
    kind: Literal["click", "pop", "whoosh", "impact", "riser", "ambience"]
    at: float = Field(ge=0, le=30)
    duration: float = Field(ge=.01, le=10)
    gain: float = Field(default=.7, ge=0, le=1)
    pan: float = Field(default=0, ge=-1, le=1)


class Cues(Document):
    version: Literal[1] = 1
    duration: float = Field(default=5, ge=.2, le=30)
    seed: int = Field(default=0, ge=0, le=2**31 - 1)
    cues: list[Cue] = Field(default_factory=list, max_length=48)

    @model_validator(mode="after")
    def check_duration(self):
        if any(cue.at + cue.duration > self.duration + 1e-8 for cue in self.cues):
            raise ValueError("Cues must fit within the audio duration")
        return self


class GraphPosition(Document):
    x: float = Field(ge=-10000, le=10000)
    y: float = Field(ge=-10000, le=10000)


class WorkflowNode(Document):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,31}$")
    operation: Literal["analyze", "waveform", "text"]
    depends_on: list[str] = Field(default_factory=list, max_length=8)
    config: dict[str, str] = Field(max_length=3)
    position: GraphPosition | None = None

    @model_validator(mode="after")
    def check_configuration(self):
        expected = {"provider", "model", "prompt"} if self.operation == "text" else {"file"}
        if set(self.config) != expected or any(not item.strip() or len(item) > (12000 if key == "prompt" else 128)
                                              for key, item in self.config.items()):
            raise ValueError("Invalid configuration for this operation")
        if self.operation == "text" and self.config["provider"] not in {"ollama", "llama"}:
            raise ValueError("Text generation requires a supported loopback provider")
        return self


class Workflow(Document):
    version: Literal[1] = 1
    nodes: list[WorkflowNode] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def check_graph(self):
        self.ordered()
        return self

    def ordered(self):
        pending = {node.id: node for node in self.nodes}
        if len(pending) != len(self.nodes):
            raise ValueError("Workflow node names must be unique")
        done = {}
        while pending:
            ready = [node for node in pending.values() if set(node.depends_on).issubset(done)]
            if not ready:
                raise ValueError("Workflow contains a cycle or missing dependency")
            for node in ready:
                done[node.id] = pending.pop(node.id)
        return list(done.values())


class Style(Document):
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    title: str = Field(min_length=1, max_length=100)
    version: str = Field(min_length=1, max_length=32)
    license: str = Field(min_length=1, max_length=200)
    provenance: str = Field(min_length=1, max_length=400)
    description: str = Field(default="", max_length=2000)
    enabled: bool = False


DOCUMENTS = {"graphic": Graphic, "storyboard": Storyboard, "chart": Chart, "cues": Cues, "workflow": Workflow}
VISUALS = {"graphic", "storyboard", "chart"}
IMAGE_TYPES = {".png": ("png", b"\x89PNG\r\n\x1a\n"), ".jpg": ("jpeg", b"\xff\xd8\xff"),
               ".jpeg": ("jpeg", b"\xff\xd8\xff"), ".webp": ("webp", b"RIFF")}


def read_style(raw):
    if len(raw) > 256 * 1024:
        raise ValueError("Editing style ZIP exceeds 256 KiB")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = set()
            for entry in archive.infolist():
                if (entry.filename not in {"manifest.json", "STYLE.md", "LICENSE.txt"} or entry.filename in names
                        or entry.file_size > 64 * 1024 or entry.flag_bits & 1
                        or stat.S_ISLNK(entry.external_attr >> 16)):
                    raise ValueError("Style bundles allow only a manifest and plain-text style or license notes")
                names.add(entry.filename)
            manifest = Style.model_validate_json(archive.read("manifest.json"))
            notes = archive.read("STYLE.md").decode("utf-8") if "STYLE.md" in names else ""
            license_text = archive.read("LICENSE.txt").decode("utf-8") if "LICENSE.txt" in names else ""
            return {**manifest.model_dump(), "enabled": False, "notes": notes, "license_text": license_text}
    except (zipfile.BadZipFile, KeyError, RuntimeError, UnicodeError):
        raise ValueError("Invalid style ZIP. Supply a UTF-8 manifest.json and optional text notes.") from None


def image_data(project, name, cache):
    if name in cache:
        return cache[name]
    path = execution.src(project, name)
    if path.suffix.lower() not in IMAGE_TYPES:
        raise ValueError("Canvas and storyboard images must be PNG, JPEG or WebP")
    codec, signature = IMAGE_TYPES[path.suffix.lower()]
    with path.open("rb") as stream:
        raw = stream.read(2 * 1024 * 1024 + 1)
    if not raw.startswith(signature) or len(raw) > 2 * 1024 * 1024:
        raise ValueError("Embedded art must be a supported image no larger than 2 MiB")
    if codec == "webp" and raw[8:12] != b"WEBP":
        raise ValueError("Invalid WebP asset")
    if len(cache) >= 6:
        raise ValueError("Use at most six distinct images in one design export")
    cache[name] = f"data:image/{codec};base64," + base64.b64encode(raw).decode("ascii")
    return cache[name]


def escape(value):
    return html.escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value), quote=True)


# Named faces first: resvg ignores generic-family settings and would draw every generic name in one fallback face.
FONTS = {"sans-serif": "Arial, Helvetica, Liberation Sans, sans-serif", "serif": "Georgia, Times New Roman, Liberation Serif, serif",
         "monospace": "Consolas, Courier New, Liberation Mono, monospace"}


def canvas_svg(project, doc):
    parts = [f'<rect width="100%" height="100%" fill="{doc.background}"/>']
    cache = {}
    for layer in doc.layers:
        x, y, w, h = layer.x, layer.y, layer.width, layer.height
        position = f'x="{x}" y="{y}" width="{w}" height="{h}"'
        if layer.kind == "text":
            shape = f'<text x="{x}" y="{y + layer.font_size}" font-family="{FONTS[layer.font]}" font-size="{layer.font_size}" fill="{layer.fill}">{escape(layer.text)}</text>'
        elif layer.kind == "ellipse":
            shape = f'<ellipse cx="{x + w / 2}" cy="{y + h / 2}" rx="{w / 2}" ry="{h / 2}" fill="{layer.fill}"/>'
        elif layer.kind == "image":
            data = image_data(project, layer.file, cache)
            shape = f'<image {position} href="{data}" preserveAspectRatio="xMidYMid meet"/>'
        else:
            shape = f'<rect {position} fill="{layer.fill}"/>'
        parts.append(f'<g opacity="{layer.opacity}" transform="rotate({layer.rotation} {x + w / 2} {y + h / 2})">{shape}</g>')
    return svg(doc.width, doc.height, parts)


def svg(width, height, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">' + "".join(body) + "</svg>"


def storyboard_svg(project, doc):
    cache = {}
    body = [f'<rect width="100%" height="100%" fill="#16151d"/><text x="32" y="54" fill="#ffffff" font-size="28">{escape(doc.title)}</text>']
    for index, scene in enumerate(doc.scenes):
        y = 82 + index * 145
        body.append(f'<rect x="32" y="{y}" width="896" height="130" rx="8" fill="#25232f"/>')
        if scene.image:
            data = image_data(project, scene.image, cache)
            body.append(f'<image x="42" y="{y+10}" width="196" height="110" href="{data}"/>')
        body.append(f'<text x="255" y="{y+32}" fill="#fff" font-size="20">{index+1}. {escape(scene.title[:56])} · {scene.duration:g}s</text>')
        import textwrap
        for line, text in enumerate(textwrap.wrap(scene.notes, width=77, max_lines=3, placeholder="…")):
            body.append(f'<text x="255" y="{y+58+line*20}" fill="#dedbe8" font-size="15">{escape(text)}</text>')
    return svg(960, max(150, 100 + len(doc.scenes) * 145), body)


def chart_svg(doc):
    import math

    width, height = 960, 600
    body = [f'<rect width="100%" height="100%" fill="#16151d"/><text x="36" y="60" fill="#ffffff" font-size="30">{escape(doc.title)}</text>']
    values = doc.data
    if not values or not any(row.value for row in values):
        return svg(width, height, body + ['<text x="36" y="105" fill="#ffffff">No nonzero data</text>'])
    if doc.kind == "donut":
        total = sum(row.value for row in values)
        colors = [doc.color, "#64C7B6", "#F5AF72", "#EB8EAD", "#71AAFC", "#EDDC90"]
        radius, offset = 151, 0
        circumference = 2 * math.pi * radius
        for index, row in enumerate(values):
            arc = circumference * row.value / total
            color = colors[index % len(colors)]
            body.append(f'<circle cx="268" cy="325" r="{radius}" fill="none" stroke="{color}" stroke-width="82" stroke-dasharray="{arc} {circumference}" stroke-dashoffset="{-offset}" transform="rotate(-90 268 325)"/>')
            body.append(f'<text x="510" y="{106 + index * 19}" fill="{color}" font-size="14">{escape(row.label)} · {row.value:g}</text>')
            offset += arc
    else:
        step = 850 / len(values)
        maximum = max(row.value for row in values)
        points = []
        body.append('<path d="M40 493H920" stroke="#7d788b"/>')
        for index, row in enumerate(values):
            x = 48 + step * index
            h = row.value / maximum * 340
            middle = x + step * .33
            points.append(f"{middle},{493-h}")
            if doc.kind == "bar":
                body.append(f'<rect x="{x}" y="{493-h}" width="{step*.66}" height="{h}" fill="{doc.color}"/>')
            else:
                body.append(f'<circle cx="{middle}" cy="{493-h}" r="5" fill="{doc.color}"/>')
            body.append(f'<text x="{middle}" y="517" fill="#fff" font-size="12" transform="rotate(45 {middle} 517)">{escape(row.label[:12])}</text>')
            body.append(f'<text x="{middle}" y="{max(95, 486-h)}" fill="#fff" font-size="12" text-anchor="middle">{row.value:g}</text>')
        if doc.kind == "line":
            body.append(f'<polyline points="{" ".join(points)}" stroke="{doc.color}" stroke-width="3" fill="none"/>')
    return svg(width, height, body)


def visual(project, kind, data):
    doc = DOCUMENTS[kind].model_validate(data)
    if kind == "graphic":
        return canvas_svg(project, doc)
    if kind == "storyboard":
        return storyboard_svg(project, doc)
    return chart_svg(doc)


def render_visual(project, kind, doc, out):
    body = visual(project, kind, doc)
    if out.suffix.lower() == ".svg":
        with out.open("x", encoding="utf-8") as handle:
            handle.write(body)
        return
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "input.svg"
        png = Path(directory) / "render.png"
        source.write_text(body, encoding="utf-8")
        execution.run(["node", OUTPUTS / "rasterize-design.mjs", source, png], timeout=40)
        if out.suffix.lower() == ".png":
            execution.publish(png, out)
        else:
            execution.ff([*execution.media_input(png), "-frames:v", "1", "-threads", "1", out])
