"""Editable talking-head motion components rendered with HyperFrames.

Each component is a validated set of properties turned into Studio-authored HTML with CSS keyframes only: no scripts,
no network, text escaped. HyperFrames renders CSS animations against its own clock, so every frame is a pure function
of time and any frame can be rendered on its own (seek-safe). GSAP is not used: its Standard License prohibits use in
tools that let users build visual animations without code (see integrations/open-source-registry.json).

A Graphic is tied to a transcript word, so it follows the speech through every cut, and is placed away from the
presenter's face and the captions unless you set its box yourself.
"""
import html
import re
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

HEX = r"^#[0-9A-Fa-f]{6}$"
FONTS = {"Inter": "inter-latin.woff2", "Inter Tight": "inter-tight-latin.woff2", "Arial": None, "Georgia": None, "Impact": None}
EASES = {"smooth": "cubic-bezier(.2,.8,.2,1)", "snappy": "cubic-bezier(.2,.9,.3,1.25)", "bounce": "cubic-bezier(.3,1.6,.5,1)",
         "linear": "linear"}
IMAGE = re.compile(r"^[^/\\\\]{1,200}\.(png|jpe?g|webp)$", re.I)


class Props(BaseModel):
    model_config = ConfigDict(extra="forbid")
    font: Literal["Inter", "Inter Tight", "Arial", "Georgia", "Impact"] = "Inter Tight"
    color: str = Field(default="#FFFFFF", pattern=HEX)
    accent: str = Field(default="#FFD400", pattern=HEX)
    ink: str = Field(default="#111111", pattern=HEX)
    ease: Literal["smooth", "snappy", "bounce", "linear"] = "snappy"


class Kinetic(Props):
    kind: Literal["kinetic"] = "kinetic"
    text: str = Field(min_length=1, max_length=80)
    split: Literal["word", "letter"] = "word"
    blur: bool = True
    stagger: float = Field(default=.08, ge=.01, le=.4)
    hold: float = Field(default=0, ge=0, le=8)  # extra seconds the finished text holds before it leaves


class Glitch(Props):
    kind: Literal["glitch"] = "glitch"
    text: str = Field(min_length=1, max_length=60)
    intensity: int = Field(default=2, ge=1, le=3)


class Comment(Props):
    kind: Literal["comment"] = "comment"
    author: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=160)
    likes: int = Field(default=0, ge=0, le=10**9)
    reply_author: str = Field(default="", max_length=40)
    reply: str = Field(default="", max_length=160)


class Counter(Props):
    kind: Literal["counter"] = "counter"
    start: float = Field(default=0, ge=-1e12, le=1e12)
    end: float = Field(ge=-1e12, le=1e12)
    decimals: int = Field(default=0, ge=0, le=3)
    locale: Literal["en-US", "en-GB", "de-DE", "fr-FR", "es-ES", "hi-IN", "ja-JP"] = "en-US"
    prefix: str = Field(default="", max_length=8)
    suffix: str = Field(default="", max_length=12)
    label: str = Field(default="", max_length=40)


class Toggle(Props):
    kind: Literal["toggle"] = "toggle"
    label: str = Field(min_length=1, max_length=60)
    on: bool = True
    note: str = Field(default="", max_length=60)


class Phone(Props):
    kind: Literal["phone"] = "phone"
    image: str = Field(pattern=IMAGE.pattern)
    caption: str = Field(default="", max_length=60)


class Calendar(Props):
    kind: Literal["calendar"] = "calendar"
    year: int = Field(ge=1900, le=2100)
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=31)
    label: str = Field(default="", max_length=40)

    @model_validator(mode="after")
    def real_day(self):
        import calendar
        if self.day > calendar.monthrange(self.year, self.month)[1]:
            raise ValueError("That day is not in the month")
        return self


class Battery(Props):
    kind: Literal["battery"] = "battery"
    start: int = Field(default=10, ge=0, le=100)
    end: int = Field(default=100, ge=0, le=100)
    label: str = Field(default="", max_length=40)


class Orbit(Props):
    kind: Literal["orbit"] = "orbit"
    center: str = Field(default="", max_length=20)
    items: list[Annotated[str, Field(min_length=1, max_length=12)]] = Field(default_factory=list, max_length=6)
    images: list[Annotated[str, Field(pattern=IMAGE.pattern)]] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def something(self):
        if not self.items and not self.images:
            raise ValueError("Add words or images to orbit")
        return self


class BeforeAfter(Props):
    kind: Literal["before_after"] = "before_after"
    before: str = Field(pattern=IMAGE.pattern)
    after: str = Field(pattern=IMAGE.pattern)
    before_label: str = Field(default="Before", max_length=20)
    after_label: str = Field(default="After", max_length=20)


class BarChart(Props):
    kind: Literal["bar_chart"] = "bar_chart"
    title: str = Field(default="", max_length=40)
    labels: list[Annotated[str, Field(min_length=1, max_length=16)]] = Field(min_length=1, max_length=8)
    values: list[float] = Field(min_length=1, max_length=8)
    unit: str = Field(default="", max_length=8)

    @model_validator(mode="after")
    def paired(self):
        if len(self.labels) != len(self.values) or any(v < 0 for v in self.values) or not max(self.values) > 0:
            raise ValueError("Give one non-negative value per label, not all zero")
        return self


class Waves(Props):
    kind: Literal["waves"] = "waves"
    opacity: float = Field(default=.35, ge=.1, le=1)


Component = Annotated[Union[Kinetic, Glitch, Comment, Counter, Toggle, Phone, Calendar, Battery, Orbit, BeforeAfter, BarChart, Waves],
                      Field(discriminator="kind")]
# Default box (x, y, width, height as 0-1 of the frame) for each kind when you do not place it yourself.
BOXES = {"kinetic": (.05, .12, .9, .22), "glitch": (.05, .12, .9, .2), "comment": (.06, .1, .88, .26), "counter": (.15, .12, .7, .2),
         "toggle": (.1, .12, .8, .16), "phone": (.28, .08, .44, .5), "calendar": (.2, .08, .6, .38), "battery": (.2, .12, .6, .18),
         "orbit": (.15, .06, .7, .4), "before_after": (.06, .08, .88, .42), "bar_chart": (.08, .08, .84, .4), "waves": (0, 0, 1, 1)}
IMAGES = lambda c: [getattr(c, k) for k in ("image", "before", "after") if hasattr(c, k)] + list(getattr(c, "images", []))


def number(value, decimals, locale):
    """Locale-aware formatting for the locales offered (grouping and decimal marks; Indian lakh grouping)."""
    sign, value = ("-" if value < 0 else ""), abs(value)
    whole, _, frac = f"{value:.{decimals}f}".partition(".")
    group, point = {"en-US": (",", "."), "en-GB": (",", "."), "ja-JP": (",", "."), "de-DE": (".", ","), "es-ES": (".", ","),
                    "fr-FR": (" ", ","), "hi-IN": (",", ".")}[locale]
    if locale == "hi-IN" and len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = [head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1]
        whole = ",".join(parts + [tail])
    elif not (locale == "es-ES" and len(whole) <= 4):  # Spanish groups only from five digits
        whole = f"{int(whole):,}".replace(",", group)
    return sign + whole + (point + frac if decimals else "")


def esc(text):
    return html.escape(text, quote=True)


def body(c, w, h, seconds):
    """(markup, css) for one component; times are seconds from the component's start."""
    ease = EASES[c.ease]
    fit = lambda n, scale: int(min(h * scale, w * 1.6 / max(6, n * .6)))
    if c.kind == "kinetic":
        size = fit(len(c.text), .55)
        if c.split == "letter":  # letters animate one by one, but each word stays on one line
            spans, i = [], 0
            for word in c.text.split():
                letters = "".join(f'<span class="u" style="animation-delay:{(i + k) * c.stagger:.3f}s">{esc(ch)}</span>' for k, ch in enumerate(word))
                spans.append(f'<span class="wd">{letters}</span>')
                i += len(word) + 1
            spans = " ".join(spans)
        else:
            spans = " ".join(f'<span class="u" style="animation-delay:{i * c.stagger:.3f}s">{esc(u)}</span>' for i, u in enumerate(c.text.split()))
        blur = "filter: blur(12px);" if c.blur else ""
        return (f'<div class="center"><div class="kin">{spans}</div></div>',
                f".kin {{ font-size:{size}px; font-weight:800; color:{c.color}; line-height:1.05; text-align:center; letter-spacing:-.02em;"
                f" -webkit-text-stroke:{max(2, size // 14)}px {c.ink}; }}"
                f".wd {{ display:inline-block; white-space:nowrap; }} .u {{ display:inline-block; white-space:pre; animation: in .5s {ease} both; }}"
                f"@keyframes in {{ from {{ opacity:0; transform: translateY(35%) scale(.8); {blur} }} to {{ opacity:1; transform:none; filter:none; }} }}")
    if c.kind == "glitch":
        size, shift = fit(len(c.text), .6), c.intensity * 4
        t = esc(c.text)
        return (f'<div class="center"><div class="gl"><span class="g r">{t}</span><span class="g b">{t}</span><span class="g m">{t}</span></div></div>',
                f".gl {{ position:relative; font-size:{size}px; font-weight:900; color:{c.color}; text-transform:uppercase; }}"
                ".g { display:block; } .r, .b { position:absolute; inset:0; mix-blend-mode:screen; }"
                f".r {{ color:#ff2a4f; animation: rs .6s steps(6) both; }} .b {{ color:#2ad4ff; animation: bs .6s steps(6) both; }}"
                ".m { animation: reveal .6s steps(5) both; }"
                f"@keyframes rs {{ 0% {{ transform:translate(-{shift * 2}px,0); clip-path:inset(0 0 60% 0); }} 50% {{ transform:translate({shift}px,1px); clip-path:inset(40% 0 20% 0); }} 100% {{ transform:translate(-1px,0); clip-path:inset(0); opacity:.0; }} }}"
                f"@keyframes bs {{ 0% {{ transform:translate({shift * 2}px,0); clip-path:inset(50% 0 0 0); }} 50% {{ transform:translate(-{shift}px,-1px); clip-path:inset(10% 0 50% 0); }} 100% {{ transform:translate(1px,0); clip-path:inset(0); opacity:.0; }} }}"
                "@keyframes reveal { 0% { clip-path:inset(0 100% 0 0); } 60% { clip-path:inset(0 30% 0 0); } 100% { clip-path:inset(0); } }")
    if c.kind == "comment":
        size = int(min(h * .14, w * .045))
        likes = f'<span class="likes">♥ {esc(number(c.likes, 0, "en-US"))}</span>' if c.likes else ""
        reply = (f'<div class="bub reply"><b>{esc(c.reply_author or "Reply")}</b><p>{esc(c.reply)}</p></div>') if c.reply else ""
        return (f'<div class="col"><div class="bub main"><b>{esc(c.author)}</b><p>{esc(c.text)}</p>{likes}</div>{reply}</div>',
                f".col {{ position:absolute; inset:4%; display:flex; flex-direction:column; gap:{size * (1.1 if c.likes else .5):.0f}px; font-size:{size}px; }}"
                f".bub {{ background:#fff; color:{c.ink}; border-radius:{size}px; padding:{size * .6:.0f}px {size:.0f}px; box-shadow:0 6px 24px #0005;"
                f" position:relative; animation: pop .45s {ease} both; }}"
                ".bub b { font-weight:800; } .bub p { margin:.2em 0 0; line-height:1.25; }"
                f".likes {{ position:absolute; right:{size}px; bottom:-{size * .7:.0f}px; background:{c.accent}; color:{c.ink}; font-weight:800;"
                f" border-radius:1em; padding:.1em .6em; animation: pop .35s {ease} .5s both; }}"
                f".reply {{ margin-left:12%; background:{c.accent}; animation-delay:.9s; }}"
                "@keyframes pop { from { opacity:0; transform: translateY(30%) scale(.85); } to { opacity:1; transform:none; } }")
    if c.kind == "counter":
        steps, span = 24, min(1.4, max(.4, seconds - .8))
        frames = []
        for k in range(steps + 1):  # eased discrete values, each shown for its own slice of time
            p = 1 - (1 - k / steps) ** 3
            frames.append(number(c.start + (c.end - c.start) * p, c.decimals, c.locale))
        longest = max(len(c.prefix + v + c.suffix) for v in frames)
        size = int(min(h * .6, w * .9 / (longest * .68)))  # heavy tabular digits are about .68 em wide; never wraps
        cells = "".join(f'<span class="n{"" if k < steps else " fin"}" style="animation-delay:{k * span / steps:.3f}s">'
                        f'{esc(c.prefix + v + c.suffix)}</span>' for k, v in enumerate(frames))
        label = f'<div class="lab">{esc(c.label)}</div>' if c.label else ""
        return (f'<div class="center col2"><div class="num">{cells}</div>{label}</div>',
                f".col2 {{ flex-direction:column; }} .num {{ display:grid; font-size:{size}px; font-weight:900; color:{c.color};"
                f" font-variant-numeric: tabular-nums; -webkit-text-stroke:{max(2, size // 15)}px {c.ink}; }}"
                f".n {{ grid-area:1/1; opacity:0; animation: show {span / steps:.3f}s steps(1) forwards; }}"
                ".n.fin { animation-name:last; animation-duration:.01s; }"
                "@keyframes show { 0% { opacity:1; } 100% { opacity:0; } } @keyframes last { to { opacity:1; } }"
                f".lab {{ font-size:{int(size * .32)}px; color:{c.accent}; font-weight:700; }}")
    if c.kind == "toggle":
        size = int(min(h * .3, w * .06))
        on = c.on
        note = f'<span class="note">{esc(c.note)}</span>' if c.note else ""
        return (f'<div class="center"><div class="card"><span class="lbl">{esc(c.label)}{note}</span><span class="sw"><i></i></span>'
                f'<span class="ripple"></span></div></div>',
                f".card {{ position:relative; display:flex; align-items:center; gap:{size}px; background:#fff; color:{c.ink}; font-size:{size}px;"
                f" font-weight:700; border-radius:{size * .6:.0f}px; padding:{size * .5:.0f}px {size * .8:.0f}px; box-shadow:0 8px 30px #0006;"
                f" animation: pop .4s {ease} both; }} .note {{ display:block; font-size:.55em; font-weight:500; opacity:.7; }}"
                f".sw {{ width:{size * 2.2:.0f}px; height:{size * 1.2:.0f}px; border-radius:{size}px; background:#c8c8c8; position:relative;"
                f" animation: track .25s ease .9s both; }}"
                f".sw i {{ position:absolute; top:8%; left:{'6%' if on else '50%'}; width:44%; height:84%; border-radius:50%; background:#fff;"
                f" box-shadow:0 2px 6px #0005; animation: knob .25s {ease} .9s both; }}"
                f".ripple {{ position:absolute; right:{size * 1.4:.0f}px; top:50%; width:{size}px; height:{size}px; margin-top:-{size / 2:.0f}px;"
                f" border-radius:50%; background:{c.accent}; opacity:0; animation: tap .5s ease-out .8s both; }}"
                "@keyframes pop { from { opacity:0; transform: scale(.85); } to { opacity:1; transform:none; } }"
                f"@keyframes track {{ to {{ background:{c.accent if on else '#c8c8c8'}; }} }}"
                f"@keyframes knob {{ to {{ left:{'50%' if on else '6%'}; }} }}"
                "@keyframes tap { 0% { opacity:.6; transform:scale(.2); } 100% { opacity:0; transform:scale(2.4); } }")
    if c.kind == "phone":
        cap = f'<div class="cap">{esc(c.caption)}</div>' if c.caption else ""
        return (f'<div class="center col2"><div class="phone"><img src="{esc(c.image)}" alt=""></div>{cap}</div>',
                f".col2 {{ flex-direction:column; gap:2%; }} .phone {{ height:{h * .82:.0f}px; aspect-ratio:9/19; border-radius:{h * .06:.0f}px;"
                f" background:#111; padding:{h * .018:.0f}px; box-shadow:0 12px 40px #0008; animation: rise .6s {ease} both; }}"
                f".phone img {{ width:100%; height:100%; object-fit:cover; border-radius:{h * .045:.0f}px; display:block; }}"
                f".cap {{ font-size:{h * .07:.0f}px; color:{c.color}; font-weight:800; animation: rise .5s {ease} .3s both; }}"
                "@keyframes rise { from { opacity:0; transform: translateY(25%); } to { opacity:1; transform:none; } }")
    if c.kind == "calendar":
        import calendar as cal
        first, days = cal.monthrange(c.year, c.month)
        cells = "".join('<span></span>' for _ in range(first)) + "".join(
            f'<span class="{"hit" if d == c.day else ""}">{d}</span>' for d in range(1, days + 1))
        size = int(min(h * .055, w * .04))
        title = f"{cal.month_name[c.month]} {c.year}"
        label = f'<div class="lab">{esc(c.label)}</div>' if c.label else ""
        return (f'<div class="center"><div class="cal"><div class="hd">{esc(title)}</div><div class="wk">'
                + "".join(f"<b>{d}</b>" for d in "MTWTFSS") + f'</div><div class="grid">{cells}</div>{label}</div></div>',
                f".cal {{ background:#fff; color:{c.ink}; border-radius:{size}px; padding:{size}px; font-size:{size}px; width:86%;"
                f" box-shadow:0 10px 36px #0007; animation: pop .45s {ease} both; }}"
                f".hd {{ font-weight:800; font-size:1.3em; margin-bottom:.4em; }} .wk, .grid {{ display:grid; grid-template-columns:repeat(7,1fr);"
                " text-align:center; gap:.25em; } .wk b { opacity:.5; }"
                f".hit {{ background:{c.accent}; border-radius:50%; font-weight:900; animation: hit .4s {ease} .6s both; }}"
                f".lab {{ margin-top:.5em; font-weight:700; }}"
                "@keyframes pop { from { opacity:0; transform: scale(.85); } to { opacity:1; transform:none; } }"
                "@keyframes hit { from { transform: scale(0); } to { transform: scale(1); } }")
    if c.kind == "battery":
        size = int(min(h * .3, w * .07))
        span = min(1.5, max(.5, seconds - .8))
        tone = "#2ecc71" if c.end >= 50 else "#f39c12" if c.end >= 20 else "#e74c3c"
        label = f'<span class="lab">{esc(c.label)}</span>' if c.label else ""
        return (f'<div class="center"><div class="bat"><div class="fill"></div></div><span class="pct">{c.end}%</span>{label}</div>',
                f".bat {{ width:{size * 4:.0f}px; height:{size * 1.8:.0f}px; border:{size * .14:.0f}px solid {c.color}; border-radius:{size * .3:.0f}px;"
                f" position:relative; padding:{size * .12:.0f}px; animation: pop .35s {ease} both; }}"
                f".bat::after {{ content:''; position:absolute; right:-{size * .32:.0f}px; top:30%; width:{size * .18:.0f}px; height:40%;"
                f" background:{c.color}; border-radius:0 4px 4px 0; }}"
                f".fill {{ height:100%; width:{c.start}%; background:{tone}; border-radius:{size * .15:.0f}px; animation: charge {span:.2f}s {ease} .3s both; }}"
                f"@keyframes charge {{ to {{ width:{c.end}%; }} }}"
                f".pct, .lab {{ color:{c.color}; font-weight:900; font-size:{size:.0f}px; margin-left:.4em; }} .lab {{ font-size:{size * .5:.0f}px; }}"
                "@keyframes pop { from { opacity:0; transform: scale(.8); } to { opacity:1; transform:none; } }")
    if c.kind == "orbit":
        size = int(min(h, w) * .14)
        things = [f'<span class="it">{esc(t)}</span>' for t in c.items] + [f'<img class="it" src="{esc(i)}" alt="">' for i in c.images]
        n = len(things)
        ring = "".join(f'<div class="arm" style="transform:rotate({k * 360 / n:.1f}deg)"><div class="hold" style="transform:rotate(-{k * 360 / n:.1f}deg)">{t}</div></div>'
                       for k, t in enumerate(things))
        center = f'<div class="core">{esc(c.center)}</div>' if c.center else ""
        r = min(h, w) * .36
        return (f'<div class="center"><div class="orb">{ring}</div>{center}</div>',
                f".orb {{ position:absolute; left:50%; top:50%; width:0; height:0; animation: spin {max(4, seconds * 1.5):.1f}s linear both, pop .5s {ease} both; }}"
                f".arm {{ position:absolute; left:0; top:0; }} .hold {{ position:absolute; left:{r:.0f}px; top:0; transform-origin:0 0; }}"
                f".it {{ display:flex; align-items:center; justify-content:center; width:{size}px; height:{size}px; margin:-{size // 2}px; border-radius:50%;"
                f" background:#fff; color:{c.ink}; font-weight:800; font-size:{size * .28:.0f}px; object-fit:cover; box-shadow:0 4px 16px #0006;"
                f" animation: counter {max(4, seconds * 1.5):.1f}s linear both; }}"
                f".core {{ position:relative; background:{c.accent}; color:{c.ink}; font-weight:900; font-size:{size * .4:.0f}px; padding:.4em .8em;"
                f" border-radius:1em; animation: pop .4s {ease} both; }}"
                "@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(120deg); } }"
                "@keyframes counter { from { transform: rotate(0deg); } to { transform: rotate(-120deg); } }"
                "@keyframes pop { from { opacity:0; scale:.6; } to { opacity:1; scale:1; } }")
    if c.kind == "before_after":
        span = min(1.6, max(.6, seconds - 1))
        size = int(h * .07)
        return (f'<div class="ba"><img src="{esc(c.after)}" alt=""><img class="b" src="{esc(c.before)}" alt=""><i class="bar"></i>'
                f'<span class="t l">{esc(c.before_label)}</span><span class="t r">{esc(c.after_label)}</span></div>',
                f".ba {{ position:absolute; inset:3%; border-radius:{size * .4:.0f}px; overflow:hidden; box-shadow:0 10px 36px #0007; animation: pop .4s {ease} both; }}"
                ".ba img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }"
                f".b {{ clip-path: inset(0 0 0 0); animation: wipe {span:.2f}s {ease} .5s both; }}"
                f".bar {{ position:absolute; top:0; bottom:0; width:{max(3, w // 200)}px; background:#fff; left:100%; animation: slide {span:.2f}s {ease} .5s both; }}"
                f".t {{ position:absolute; bottom:4%; font-size:{size}px; font-weight:800; color:#fff; background:#0008; padding:.1em .5em; border-radius:.4em; }}"
                ".l { left:4%; } .r { right:4%; }"
                "@keyframes wipe { to { clip-path: inset(0 50% 0 0); } } @keyframes slide { to { left:50%; } }"
                "@keyframes pop { from { opacity:0; transform: scale(.92); } to { opacity:1; transform:none; } }")
    if c.kind == "bar_chart":
        top = max(c.values)
        size = int(min(h * .06, w * .04))
        bars = "".join(f'<div class="bar"><span class="v" style="animation-delay:{.3 + k * .12:.2f}s">{esc(number(v, 0 if v == int(v) else 1, "en-US") + c.unit)}</span>'
                       f'<i style="height:{v / top * 100:.1f}%;animation-delay:{.2 + k * .12:.2f}s"></i><span class="k">{esc(lab)}</span></div>'
                       for k, (lab, v) in enumerate(zip(c.labels, c.values)))
        title = f'<div class="ti">{esc(c.title)}</div>' if c.title else ""
        return (f'<div class="chart">{title}<div class="bars">{bars}</div></div>',
                f".chart {{ position:absolute; inset:3%; background:#fff; color:{c.ink}; border-radius:{size}px; padding:{size}px; font-size:{size}px;"
                f" display:flex; flex-direction:column; box-shadow:0 10px 36px #0007; animation: pop .4s {ease} both; }}"
                ".ti { font-weight:800; font-size:1.2em; margin-bottom:.4em; } .bars { flex:1; display:flex; align-items:flex-end; gap:4%; }"
                ".bar { flex:1; height:100%; display:flex; flex-direction:column; justify-content:flex-end; align-items:center; }"
                f".bar i {{ width:100%; background:{c.accent}; border-radius:.3em .3em 0 0; transform-origin:bottom; animation: grow .6s {ease} both; }}"
                ".v { font-weight:800; animation: fade .3s ease both; } .k { margin-top:.3em; font-size:.8em; white-space:nowrap; }"
                "@keyframes grow { from { transform: scaleY(0); } to { transform: none; } } @keyframes fade { from { opacity:0; } to { opacity:1; } }"
                "@keyframes pop { from { opacity:0; transform: translateY(8%); } to { opacity:1; transform:none; } }")
    # waves: a moving background pattern
    path = "M0 60 Q 150 0 300 60 T 600 60 T 900 60 T 1200 60 V 120 H 0 Z"
    layers = "".join(f'<svg class="wv" style="bottom:{k * 9}%;animation-duration:{6 + k * 2}s;opacity:{c.opacity * (1 - k * .25):.2f}"'
                     f' viewBox="0 0 600 120" preserveAspectRatio="none"><path d="{path}" fill="{c.accent if k % 2 else c.color}"/></svg>' for k in range(3))
    return (f'<div class="wvs">{layers}</div>',
            ".wvs { position:absolute; inset:0; overflow:hidden; } .wv { position:absolute; left:0; width:200%; height:28%;"
            " animation: drift linear both; } @keyframes drift { from { transform: translateX(0); } to { transform: translateX(-50%); } }")


def composition(component, w, h, seconds, name="graphic"):
    """A complete, self-contained HyperFrames composition for one component (fonts and images sit beside it)."""
    import local_engines
    markup, css = body(component, w, h, seconds)
    font = FONTS[component.font]
    face = f"@font-face {{ font-family: '{component.font}'; src: url('{font}') format('woff2'); font-weight: 100 900; }}" if font else ""
    out = max(.05, seconds - .3)
    return f"""<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{local_engines.CSP}">
<style>
{face}
html, body {{ margin: 0; background: transparent; }}
#stage {{ position: relative; width: {w}px; height: {h}px; overflow: hidden; font-family: '{component.font}', Arial, sans-serif; }}
#stage * {{ paint-order: stroke fill; }}  /* outlines sit behind the letters, hiding variable-font contour overlaps */
#layer {{ position: absolute; inset: 0; animation: leave .3s ease-in {out:.2f}s both; }}
.center {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; }}
@keyframes leave {{ from {{ opacity: 1; }} to {{ opacity: 0; }} }}
{css}
</style></head>
<body>
<div id="stage" data-composition-id="studio-{name}" data-no-timeline data-start="0" data-duration="{seconds}" data-width="{w}" data-height="{h}">
  <div id="layer" class="clip" data-start="0" data-duration="{seconds}" data-track-index="0">{markup}</div>
</div>
</body></html>
"""
