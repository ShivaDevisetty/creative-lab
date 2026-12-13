"""Logo vector export: a generated raster mark becomes a transparent PNG and real SVG paths (VTracer, MIT OR Apache-2.0),
with colour variants and an editable lockup that sets the brand name as SVG text.

Every SVG is checked to contain vector paths and no embedded raster image, and is rendered back (resvg) to measure how
closely the tracing follows the mark."""
import re
import struct
import subprocess
import tempfile
import zlib
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

import execution

FILL = re.compile(r'fill="(#[0-9A-Fa-f]{6})"')
RASTERIZE = Path(__file__).resolve().parent / "studio-web" / "rasterize-design.mjs"


def available():
    try:
        import vtracer  # noqa: F401
        return True
    except ImportError:
        return False


def rgba(path):
    """Raw RGBA pixels and size of an image, decoded by FFmpeg."""
    info = next(s for s in execution.probe(path)["streams"] if s["codec_type"] == "video")
    width, height = int(info["width"]), int(info["height"])
    data = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *execution.media_input(Path(path)), "-frames:v", "1", "-f", "rawvideo",
                           "-pix_fmt", "rgba", "pipe:1"], capture_output=True, check=True, timeout=120).stdout
    return bytearray(data), width, height


def png(pixels, width, height):
    """An RGBA PNG from raw pixels: standard library only."""
    rows = b"".join(b"\0" + bytes(pixels[y * width * 4:(y + 1) * width * 4]) for y in range(height))
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


def background(pixels, width, height):
    """The most common colour along the image border (generated marks sit on a plain background), quantized to 8 levels."""
    border = [y * width + x for x in range(0, width, 4) for y in (0, 1, height - 2, height - 1)] + \
             [y * width + x for y in range(0, height, 4) for x in (0, 1, width - 2, width - 1)]
    counts = Counter(tuple(c // 8 * 8 + 4 for c in pixels[i * 4:i * 4 + 3]) for i in border)
    return counts.most_common(1)[0][0]


def key_out(pixels, color, near=34, soft=30):
    """Make the background colour transparent, with a soft edge so anti-aliased outlines stay smooth."""
    r0, g0, b0 = color
    for i in range(0, len(pixels), 4):
        d = abs(pixels[i] - r0) + abs(pixels[i + 1] - g0) + abs(pixels[i + 2] - b0)
        if d < near:
            pixels[i + 3] = 0
        elif d < near + soft:
            pixels[i + 3] = min(pixels[i + 3], round(255 * (d - near) / soft))
    return pixels


def trace(pixels, width, height, colors=8, palette=None, hierarchical="stacked"):
    """stacked: shapes painted over each other (best colour fidelity); cutout: non-overlapping shapes, so a shape can be
    dropped to leave a see-through knockout (needed for one-colour versions)."""
    import vtracer
    config = vtracer.Config(clustering="color-cluster", hierarchical=hierarchical, mode="spline", filter_speckle=12, color_precision=6,
                            layer_difference=24, corner_threshold=60, length_threshold=4.0, splice_threshold=45, path_precision=2,
                            max_colors=colors)
    if palette:
        config.palette = palette
    return config.convert_pixels(bytes(pixels), width, height)


def body(svg):
    """The drawing inside an <svg> element."""
    return svg[svg.index(">", svg.index("<svg")) + 1:svg.rindex("</svg>")].strip()


def verify(svg):
    """Real vectors only: at least one path, no embedded or linked raster image."""
    paths = len(re.findall(r"<path\b", svg))
    raster = bool(re.search(r"<image\b|data:image|xlink:href|href=", svg))
    return {"paths": paths, "colors": sorted(set(FILL.findall(svg))), "raster_inside": raster, "vector": paths > 0 and not raster,
            "bytes": len(svg.encode())}


def recolor(svg, mapping):
    return FILL.sub(lambda m: f'fill="{mapping(m[1])}"', svg)


def luminance(value):
    r, g, b = (int(value[i:i + 2], 16) for i in (1, 3, 5))
    return .2126 * r + .7152 * g + .0722 * b


def one_color(svg, color):
    """A one-colour version: shapes darker than the midpoint between the mark's darkest and lightest colours take the
    colour, lighter shapes are removed (knocked out), as a printed or embossed logo would be."""
    values = [luminance(c) for c in set(FILL.findall(svg))]
    middle = (min(values) + max(values)) / 2 if values else 128
    kept = re.sub(r'<path\b[^>]*fill="(#[0-9A-Fa-f]{6})"[^>]*/>', lambda m: m[0] if luminance(m[1]) <= middle else "", svg)
    return recolor(kept, lambda _: color)


def fit_canvas(svg_text, out, pad=24):
    """Shrink an SVG's canvas to what it actually draws (measured on its resvg rendering), then render it to out."""
    render(svg_text, out)
    pixels, width, height = rgba(out)
    xs, ys = [], []
    for y in range(0, height, 2):
        row = pixels[y * width * 4:(y + 1) * width * 4]
        for x in range(0, width, 2):
            if row[x * 4 + 3] > 8:
                xs.append(x)
                ys.append(y)
    if not xs:
        return svg_text
    x0, y0 = max(0, min(xs) - pad), max(0, min(ys) - pad)
    w, h = min(width, max(xs) + pad) - x0, min(height, max(ys) + pad) - y0
    svg_text = re.sub(r'width="[\d.]+" height="[\d.]+" viewBox="[^"]+"', f'width="{w}" height="{h}" viewBox="{x0} {y0} {w} {h}"', svg_text, count=1)
    render(svg_text, out)
    return svg_text


def nearest(colors):
    def pick(value):
        r, g, b = (int(value[i:i + 2], 16) for i in (1, 3, 5))
        return min(colors, key=lambda c: (int(c[1:3], 16) - r) ** 2 + (int(c[3:5], 16) - g) ** 2 + (int(c[5:7], 16) - b) ** 2)
    return pick


def lockup(mark_svg, width, height, name, *, font="Inter", weight=700, size=0.0, spacing=0.0, color="#111111",
           layout="horizontal", case="as written"):
    """The mark with the brand name as editable SVG text beside it (horizontal) or below it (stacked)."""
    text = {"upper": name.upper(), "title": name.title()}.get(case, name)
    size = size or height * (.34 if layout == "horizontal" else .2)
    # A generous width (bold capitals run ~.75 em) so nothing is clipped; fit_canvas then trims to what renders.
    advance = len(text) * size * (1 + spacing)
    family = escape(f"{font}, Arial, sans-serif", {'"': "&quot;"})
    label = (f'<text x="{{x}}" y="{{y}}" font-family="{family}" font-weight="{int(weight)}" font-size="{size:.1f}" '
             f'letter-spacing="{size * spacing:.1f}" fill="{color}"{{anchor}}>{escape(text)}</text>')
    if layout == "stacked":
        total_w, total_h = max(width, advance + size), height + size * 1.6
        inner = (f'<g transform="translate({(total_w - width) / 2:.1f},0)">{body(mark_svg)}</g>'
                 + label.format(x=f"{total_w / 2:.1f}", y=f"{height + size * 1.2:.1f}", anchor=' text-anchor="middle"'))
    else:
        total_w, total_h = width + size * .5 + advance, height
        inner = body(mark_svg) + label.format(x=f"{width + size * .5:.1f}", y=f"{height / 2 + size * .35:.1f}", anchor="")
    return (f'<svg version="1.1" xmlns="http://www.w3.org/2000/svg" width="{total_w:.0f}" height="{total_h:.0f}" '
            f'viewBox="0 0 {total_w:.0f} {total_h:.0f}">{inner}</svg>')


def render(svg_text, out):
    """Rasterize an SVG with resvg (transparent background)."""
    with tempfile.TemporaryDirectory() as scratch:
        source = Path(scratch) / "logo.svg"
        source.write_text(svg_text, encoding="utf-8")
        out.unlink(missing_ok=True)
        execution.run(["node", RASTERIZE, source, out], timeout=60)


def fidelity(original_png, svg_text):
    """SSIM between the keyed raster mark and the rendered SVG, both flattened on white."""
    with tempfile.TemporaryDirectory() as scratch:
        drawn = Path(scratch) / "drawn.png"
        render(svg_text, drawn)
        info = next(s for s in execution.probe(original_png)["streams"] if s["codec_type"] == "video")
        w, h = info["width"], info["height"]
        graph = (f"color=white:s={w}x{h}[b0];color=white:s={w}x{h}[b1];[b0][0:v]overlay=format=auto:shortest=1,format=yuv420p[f0];"
                 f"[1:v]scale={w}:{h}[s];[b1][s]overlay=format=auto:shortest=1,format=yuv420p[f1];[f0][f1]ssim")
        log = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(original_png), "-i", str(drawn), "-filter_complex", graph,
                              "-f", "null", "-"], capture_output=True, text=True, timeout=120).stderr
        found = re.search(r"All:([\d.]+)", log)
        return round(float(found[1]), 4) if found else None


def export(source, folder, *, name="", kit=None, colors=8):
    """Write the transparent PNG, traced SVG, colour variants and (with a name) an editable lockup. Returns a report."""
    if not available():
        raise ValueError("Vector export needs VTracer. Install it with: python setup_manager.py install-vtracer")
    folder.mkdir(parents=True, exist_ok=True)
    stem = Path(source).stem
    pixels, width, height = rgba(source)
    bg = background(pixels, width, height)
    key_out(pixels, bg)
    clear = folder / f"{stem}-transparent.png"
    clear.write_bytes(png(pixels, width, height))
    svg = trace(pixels, width, height, colors)
    cutout = trace(pixels, width, height, colors, hierarchical="cutout")
    files = {"transparent_png": clear.name}
    variants = {"original": svg, "dark": one_color(cutout, "#111111"), "light": one_color(cutout, "#FFFFFF")}
    if kit:
        c = kit.colors
        variants["brand"] = recolor(svg, nearest([c.primary, c.secondary, c.accent, c.text]))
    checks = {}
    for label, text in variants.items():
        path = folder / f"{stem}-{label}.svg"
        path.write_text(text, encoding="utf-8")
        files[f"svg_{label}"] = path.name
        checks[label] = verify(text)
    if name:
        t = kit.typography if kit else None
        text_color = kit.colors.text if kit and kit.colors.background.upper() != "#FFFFFF" else "#111111"
        for layout in ("horizontal", "stacked"):
            made = lockup(variants.get("brand", svg), width, height, name, font=t.heading_font if t else "Inter",
                          case=t.heading_case if t else "as written", layout=layout,
                          color=kit.colors.primary if kit else text_color)
            path = folder / f"{stem}-lockup-{layout}.svg"
            made = fit_canvas(made, folder / f"{stem}-lockup-{layout}.png")
            path.write_text(made, encoding="utf-8")
            files[f"lockup_{layout}_svg"], files[f"lockup_{layout}_png"] = path.name, f"{stem}-lockup-{layout}.png"
            checks[f"lockup_{layout}"] = {**verify(made), "editable_text": "<text" in made}
    return {"source": Path(source).name, "background_removed": "#%02X%02X%02X" % bg, "size": [width, height], "files": files,
            "checks": checks, "fidelity_ssim": fidelity(clear, svg), "engine": "VTracer 1.0.0 (MIT OR Apache-2.0)",
            "all_vector": all(c["vector"] for c in checks.values())}
