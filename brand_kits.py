"""Reusable brand kits: logos, colours, fonts, typography, visual style, captions, watermark, narration, reference media
and platform templates, applied to image, logo, video, animation and reel generation.

Kits live beside the Studio database (never in Git or project metadata), one folder per kit: kit.json plus its files."""
import hashlib
import re
import shutil
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

import execution
import production

ROOT = Path(__file__).resolve().parent
KITS = ROOT / ".local-runtime" / "brand-kits"
HEX = r"^#[0-9A-Fa-f]{6}$"
FONT = r"^[A-Za-z0-9 ]{1,40}$"
FILE = r"^[A-Za-z0-9][A-Za-z0-9 ._()-]{0,127}$"
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
VIDEOS = {".mp4", ".mov", ".webm", ".mkv"}
MAX_FILE = 64 * 1024 * 1024
PLATFORMS = {"instagram-reel": ("9:16", 30), "tiktok": ("9:16", 30), "youtube-short": ("9:16", 45), "youtube": ("16:9", 60),
             "linkedin": ("1:1", 30), "instagram-post": ("4:5", 15)}


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Colors(Model):
    primary: str = Field(default="#8B5CF6", pattern=HEX)
    secondary: str = Field(default="#3B82F6", pattern=HEX)
    accent: str = Field(default="#F59E0B", pattern=HEX)
    background: str = Field(default="#0D0F1A", pattern=HEX)
    text: str = Field(default="#F5F7FF", pattern=HEX)


class Typography(Model):
    heading_font: str = Field(default="Inter", pattern=FONT)
    body_font: str = Field(default="Inter", pattern=FONT)
    family: Literal["sans-serif", "serif", "monospace"] = "sans-serif"  # for drawn cards and SVG
    heading_case: Literal["as written", "upper", "title"] = "as written"
    scale: float = Field(default=1.0, ge=.7, le=1.5)  # multiplies card text sizes


class Captions(Model):
    font: str = Field(default="Arial", pattern=FONT)
    color: str = Field(default="#FFFFFF", pattern=HEX)
    highlight: str = Field(default="#FFD400", pattern=HEX)
    outline: str = Field(default="#000000", pattern=HEX)
    position: Literal["lower", "middle", "upper"] = "lower"
    size: float = Field(default=1.0, ge=.6, le=1.6)  # multiplies the default caption size


class Watermark(Model):
    enabled: bool = False
    logo: str = Field(default="", pattern=r"^$|" + FILE)
    position: Literal["top-left", "top-right", "bottom-left", "bottom-right"] = "top-right"
    opacity: float = Field(default=.8, ge=.1, le=1)
    scale: float = Field(default=.12, ge=.04, le=.3)  # logo width as a share of the frame width


class Narration(Model):
    voice: str = Field(default="af_heart", pattern=r"^[ab][fm]_[a-z]{2,20}$")
    speed: float = Field(default=1.0, ge=.85, le=1.15)
    tone: str = Field(default="", max_length=200)


class Template(Model):
    aspect: Literal["9:16", "16:9", "1:1", "4:5"]
    seconds: int = Field(ge=5, le=120)
    captions: bool = True


class BrandKit(Model):
    name: str = Field(min_length=1, max_length=60)
    colors: Colors = Field(default_factory=Colors)
    typography: Typography = Field(default_factory=Typography)
    style: str = Field(default="", max_length=300, description="visual style added to image and video prompts")
    avoid: str = Field(default="", max_length=300, description="things generated images should not contain")
    captions: Captions = Field(default_factory=Captions)
    watermark: Watermark = Field(default_factory=Watermark)
    narration: Narration = Field(default_factory=Narration)
    logos: list[str] = Field(default_factory=list, max_length=12)
    references: list[str] = Field(default_factory=list, max_length=24)
    templates: dict[str, Template] = Field(default_factory=lambda: {k: Template(aspect=a, seconds=s) for k, (a, s) in PLATFORMS.items()},
                                           max_length=12)


def use_database(database):
    global KITS
    KITS = Path(database).resolve().with_name("brand-kits")


def slugify(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    if not slug:
        raise ValueError("Give the brand kit a name with letters or numbers")
    return slug


def folder(slug):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", slug or ""):
        raise ValueError("Invalid brand kit")
    return KITS / slug


def load(slug):
    path = folder(slug) / "kit.json"
    if not path.is_file():
        raise HTTPException(404, "No such brand kit")
    return BrandKit.model_validate(production.read(path, {}))


def file_path(slug, name):
    if not re.fullmatch(FILE, name or "") or name in {".", ".."}:
        raise ValueError("Invalid file name")
    path = folder(slug) / "files" / name
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"The brand kit has no file {name!r}")
    return path


def save(slug, kit: BrandKit):
    missing = [n for n in [*kit.logos, *kit.references, *([kit.watermark.logo] if kit.watermark.logo else [])]
               if not (folder(slug) / "files" / n).is_file()]
    if missing:
        raise ValueError("Upload these files to the kit first: " + ", ".join(missing))
    if kit.watermark.enabled and not kit.watermark.logo:
        raise ValueError("Choose the logo to use as the watermark")
    folder(slug).mkdir(parents=True, exist_ok=True)
    production.save(folder(slug) / "kit.json", kit.model_dump())
    return {"slug": slug, **kit.model_dump()}


# ---- applying a kit --------------------------------------------------------------------------------------------------

def prompt(kit: BrandKit | None, text):
    """An image or video prompt with the kit's visual style appended."""
    return f"{text}. {kit.style}" if kit and kit.style else text


def negative(kit: BrandKit | None, base):
    return f"{kit.avoid}, {base}" if kit and kit.avoid else base


def color_words(kit: BrandKit):
    return f"{kit.colors.primary}, {kit.colors.secondary} and {kit.colors.accent}"


def palette(kit: BrandKit | None, default):
    """The reel card palette in the kit's colours."""
    if not kit:
        return default
    c = kit.colors
    return {**default, "background": c.background, "accent": c.primary, "accent2": c.secondary, "text": c.text, "muted": c.text}


def caption_options(kit: BrandKit | None, height):
    base = {"size": round(height * .036), "margin": round(height * .14), "position": "lower"}
    if not kit:
        return base
    c = kit.captions
    return {**base, "size": round(height * .036 * c.size), "position": c.position, "font": c.font, "color": c.color,
            "highlight": c.highlight, "outline": c.outline}


def watermark(slug, kit: BrandKit | None, width, height, seconds):
    """A timeline overlay for the kit's watermark, and the file it needs; (None, None) when the kit has none."""
    if not kit or not kit.watermark.enabled:
        return None, None
    mark = kit.watermark
    path = file_path(slug, mark.logo)
    info = next(s for s in execution.probe(path)["streams"] if s["codec_type"] == "video")
    w = max(16, round(width * mark.scale))
    h = max(16, round(w * int(info["height"]) / int(info["width"])))
    pad = round(width * .04)
    x = pad if mark.position.endswith("left") else width - w - pad
    y = pad if mark.position.startswith("top") else height - h - pad
    name = "watermark" + path.suffix.lower()
    return {"file": name, "x": x, "y": y, "width": w, "height": h, "offset": 0, "duration": seconds, "opacity": mark.opacity,
            "fit": "contain"}, (name, path)


def heading(kit: BrandKit | None, text):
    if not kit:
        return text
    return {"upper": text.upper(), "title": text.title()}.get(kit.typography.heading_case, text)


# ---- API -------------------------------------------------------------------------------------------------------------

def register(app, database):
    use_database(database)

    @app.get("/api/brand-kits")
    def list_kits():
        rows = []
        for path in sorted(KITS.glob("*/kit.json")) if KITS.is_dir() else []:
            kit = BrandKit.model_validate(production.read(path, {}))
            rows.append({"slug": path.parent.name, **kit.model_dump()})
        return rows

    @app.post("/api/brand-kits", status_code=201)
    def create_kit(kit: BrandKit):
        slug = slugify(kit.name)
        if folder(slug).exists():
            raise ValueError("A brand kit with this name already exists")
        return save(slug, kit)

    @app.get("/api/brand-kits/{slug}")
    def get_kit(slug: str):
        return {"slug": slug, **load(slug).model_dump()}

    @app.put("/api/brand-kits/{slug}")
    def update_kit(slug: str, kit: BrandKit):
        load(slug)
        return save(slug, kit)

    @app.delete("/api/brand-kits/{slug}")
    def delete_kit(slug: str):
        load(slug)
        shutil.rmtree(folder(slug))
        return {"deleted": slug}

    @app.post("/api/brand-kits/{slug}/files", status_code=201)
    def upload(slug: str, file: UploadFile):
        load(slug)
        name = Path(file.filename or "").name
        if not re.fullmatch(FILE, name) or Path(name).suffix.lower() not in IMAGES | VIDEOS:
            raise ValueError("Upload a PNG, JPEG, WebP image or an MP4, MOV, WebM or MKV video")
        if not file.size or file.size > MAX_FILE:
            raise ValueError("Brand kit files can be up to 64 MiB")
        target = folder(slug) / "files" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
            temporary = Path(scratch) / name
            with temporary.open("xb") as handle:
                for chunk in iter(lambda: file.file.read(1024 * 1024), b""):
                    handle.write(chunk)
                    digest.update(chunk)
            streams = execution.probe(temporary).get("streams", [])
            if not any(s.get("codec_type") == "video" for s in streams):
                raise ValueError("That file is not a readable image or video")
            temporary.replace(target)
        return {"name": name, "bytes": file.size, "sha256": digest.hexdigest()}

    @app.get("/api/brand-kits/{slug}/files/{name}")
    def download(slug: str, name: str):
        return FileResponse(file_path(slug, name))

    @app.delete("/api/brand-kits/{slug}/files/{name}")
    def remove(slug: str, name: str):
        kit = load(slug)
        if name in [*kit.logos, *kit.references, kit.watermark.logo]:
            raise ValueError("Remove the file from the kit's logos, references and watermark first")
        file_path(slug, name).unlink()
        return {"deleted": name}
