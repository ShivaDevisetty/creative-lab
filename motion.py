import argparse
import csv
import json
import math
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape
import production
import studio

ROOT=Path(__file__).resolve().parent
STYLES={s["id"]:s for s in json.loads((ROOT/"motion-styles/registry.json").read_text())}
def svg(style,title,t=1.0,values=()):
    family = "character" if style == "character-arc" else STYLES[style]["family"]
    p=max(0,min(1,t))
    title=escape(title[:80])
    dark=family in ("systems","silhouette","chart","type","layers","timeline")
    bg,fg,accent=("#111c32","#f3f7ff","#53d8fb") if dark else ("#f8f0df","#26333b","#bc5144")
    if style in ("blue-grid","hologram"): bg="#102d52"
    if style=="neon-silhouette": accent="#f77bc6"
    if style=="deep-time": accent="#ffb16c"
    parts=[f'<rect width="1080" height="1920" fill="{bg}"/>']
    def add(s): parts.append(s)
    if family == "character":
        x = 220 + p * 630
        bounce = abs(math.sin(p * math.tau * 2))
        y = 1110 - 170 * bounce
        arm = math.sin(p * math.tau * 2) * 65
        add('<rect width="1080" height="1920" fill="#102342"/>')
        add('<circle cx="805" cy="500" r="132" fill="#FDD98B"/>')
        add('<path d="M0 1330Q480 1220 1080 1360V1920H0Z" fill="#255775"/>')
        add(f'<ellipse cx="{x}" cy="1375" rx="{88-32*bounce}" ry="18" fill="#152D4A"/>')
        add(f'<g transform="translate({x} {y})" stroke-linecap="round"><path d="M-35 70l-48 124M35 70l48 124" stroke="#8FD8D1" stroke-width="30"/>'
            f'<path d="M-56 0l-96 {arm}M56 0l96 {-arm}" stroke="#8FD8D1" stroke-width="22"/>'
            '<rect x="-73" y="-32" width="146" height="133" rx="38" fill="#F5A65D"/>'
            '<circle cy="-114" r="72" fill="#8FD8D1"/><circle cx="-22" cy="-119" r="8" fill="#102342"/>'
            '<circle cx="25" cy="-119" r="8" fill="#102342"/><path d="M-21 -94Q0 -72 23 -94" fill="none" stroke="#102342" stroke-width="5"/></g>')
        fg, accent = "#FFFFFF", "#8FD8D1"
    elif family=="systems":
        for x in range(60,1080,120):
            add(f'<path d="M{x} 300 V1500" stroke="{accent}" opacity=".12"/>')
        for y in range(300,1501,120):
            add(f'<path d="M60 {y} H1020" stroke="{accent}" opacity=".12"/>')
        nodes=[(220,720),(540,500),(860,720),(540,1040),(220,1260),(860,1260)]
        for i,(a,b) in enumerate(((0,1),(1,2),(0,3),(2,3),(3,4),(3,5))):
            x,y=nodes[a];u,v=nodes[b];q=max(0,min(1,p*3-i*.28))
            add(f'<path d="M{x} {y} L{x+(u-x)*q} {y+(v-y)*q}" stroke="{accent}" stroke-width="7" fill="none"/>')
        for i,(x,y) in enumerate(nodes):
            add(f'<rect x="{x-65}" y="{y-65}" width="130" height="130" rx="20" fill="{bg}" stroke="{accent}" stroke-width="5" opacity="{min(1,p*4+i*.1)}"/>')
    elif family=="chart":
        if not values or len(values)>10 or any(not math.isfinite(v) or v<0 for v in values) or max(values)<=0:
            raise ValueError("Chart requires 1-10 finite nonnegative values, at least one positive")
        step=840/len(values); top=max(values)
        for i,v in enumerate(values):
            h=720*v/top*p; x=120+i*step
            add(f'<rect x="{x}" y="{1260-h}" width="{step*.68}" height="{h}" rx="12" fill="{accent}"/>')
            add(f'<text x="{x+step*.34}" y="{max(400,1230-h)}" font-size="32" text-anchor="middle" fill="{fg}">{v:g}</text>')
        add(f'<path d="M100 1260 H1000" stroke="{fg}" stroke-width="3"/>')
    elif family=="route":
        points=[(180,1180),(350,950),(620,1020),(850,650)]
        for x in range(100,1000,110):
            add(f'<path d="M{x} 400 V1400" stroke="{fg}" opacity=".10"/>')
        for y in range(400,1400,110):
            add(f'<path d="M100 {y} H1000" stroke="{fg}" opacity=".10"/>')
        for i,((x,y),(u,v)) in enumerate(zip(points,points[1:])):
            q=max(0,min(1,p*3-i))
            add(f'<path d="M{x} {y} L{x+(u-x)*q} {y+(v-y)*q}" stroke="{accent}" stroke-width="15" fill="none"/>')
        for x,y in points:add(f'<circle cx="{x}" cy="{y}" r="24" fill="{accent}"/>')
    elif family=="doodle":
        for i in range(3):
            x=240+i*300;y=800+70*(i%2)
            q=max(0,min(1,p*3-i))
            add(f'<g stroke="{fg}" stroke-width="8" stroke-linecap="round" fill="none" opacity="{q}"><circle cx="{x}" cy="{y-120}" r="55"/><path d="M{x} {y-65} V{y+100} M{x-65} {y} H{x+65} M{x} {y+100} l-50 85 M{x} {y+100} l50 85"/></g>')
        add(f'<path d="M120 1250 Q540 1300 960 1250" stroke="{accent}" stroke-width="10" fill="none"/>')
    elif family in ("landscape","silhouette"):
        add(f'<circle cx="760" cy="{850-220*p}" r="105" fill="{accent}" opacity=".85"/>')
        for i in range(4):
            y=950+i*145; x=60*p*(i+1)
            add(f'<path d="M{-200-x} 1600 V{y} L{180-x} {y-230} {410-x} {y+20} {670-x} {y-300} {980-x} {y-40} 1300 {y+120} V1600Z" fill="{fg}" opacity="{.13+i*.12}"/>')
        if family=="silhouette":
            add(f'<circle cx="400" cy="970" r="90" fill="{bg}"/><path d="M240 1420 Q250 1070 400 1070 Q550 1070 600 1420Z" fill="{bg}"/>')
    elif family in ("layers","paper"):
        for i in range(4):
            y=760+i*135-(1-p)*i*85
            add(f'<rect x="{210+i*35}" y="{y}" width="650" height="230" rx="22" fill="{fg}" opacity="{.13+i*.13}" stroke="{accent}" stroke-width="4"/>')
            add(f'<path d="M{260+i*35} {y+70} h380 m-380 45 h260" stroke="{accent}" stroke-width="7" opacity=".8"/>')
    elif family=="timeline":
        for i in range(5):
            x=540;y=900;rad=80+i*76
            add(f'<circle cx="{x}" cy="{y}" r="{rad}" fill="none" stroke="{accent}" stroke-width="{6+i*2}" opacity="{max(.08,p*(1-i*.13))}"/>')
        add(f'<path d="M150 1420 H{150+780*p}" stroke="{fg}" stroke-width="5"/>')
        for i in range(5):add(f'<circle cx="{150+i*195}" cy="1420" r="18" fill="{accent}"/>')
    else:
        for i in range(5):
            x=160+i*150;y=850+math.sin(i+p*3)*90
            add(f'<rect x="{x}" y="{y}" width="100" height="100" rx="25" fill="{accent}" opacity="{min(1,.15+p*.6)}"/>')
    if family != "character":
        add(f'<text x="540" y="245" text-anchor="middle" font-family="sans-serif" font-size="42" fill="{fg}">{escape(style.upper())}</text>')
    # Fit long titles using a conservative character-based size.
    size=min(64, max(18, int(900/max(1,len(title)))*2))
    add(f'<text x="540" y="1690" text-anchor="middle" font-family="sans-serif" font-size="{size}" fill="{fg}" opacity="{max(.2,p)}">{title}</text>')
    add(f'<rect x="120" y="1770" width="{840*p}" height="8" fill="{accent}"/>')
    return '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">'+''.join(parts)+'</svg>'

def output(project,style,suffix):
    return studio.directory(studio.existing(project),"exports")/("motion-"+style+suffix)
@lru_cache(maxsize=4)
def has_svg_decoder(executable):
    if not executable:
        return False
    try:
        result = subprocess.run([executable, "-hide_banner", "-decoders"], capture_output=True,
                                text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return any(parts[1] in {"svg", "librsvg"}
               for line in result.stdout.splitlines() if len(parts := line.split()) > 1)


def motion_backend():
    if has_svg_decoder(shutil.which("ffmpeg")):
        return "ffmpeg-svg"
    if shutil.which("node") and (ROOT / "studio-web/node_modules/@resvg/resvg-js/package.json").is_file():
        return "resvg"
    return None


def render(project,style,title,values,seconds,*,output_name=None,progress=None):
    out=output(project,style,".mp4") if output_name is None else production.local_file(studio.directory(studio.existing(project),"exports"),output_name)
    return render_file(out, style, title, values, seconds, progress=progress)


def render_file(out, style, title, values, seconds, *, size=(1080, 1920), progress=None):
    if not 1 <= seconds <= 30:
        raise ValueError("Motion duration must be 1–30 seconds")
    if out.exists() or out.is_symlink():
        raise ValueError("Output exists")
    width, height = size
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):raise ValueError("FFmpeg and ffprobe required")
    backend = motion_backend()
    if not backend:
        raise ValueError("Install Studio frontend dependencies or use an FFmpeg build with an SVG decoder")
    fps=24;n=seconds*fps
    with tempfile.TemporaryDirectory() as d:
        d=Path(d)
        for i in range(n):
            frame = svg(style, title, (i+1)/n, values)
            frame = frame.replace('width="1080" height="1920" viewBox=', f'width="{width}" height="{height}" viewBox=', 1)
            (d/f"frame-{i:05}.svg").write_text(frame, encoding="utf-8")
            if progress and (i+1)%fps==0: progress(i+1,n,"Preparing SVG frames")
        pattern = "frame-%05d.svg"
        if backend == "resvg":
            if progress: progress(None,None,"Rasterizing generated frames")
            subprocess.run(["node", ROOT / "studio-web/rasterize.mjs", d, str(n)],
                           check=True, capture_output=True, text=True, timeout=600)
            pattern = "frame-%05d.png"
        if progress: progress(None,None,"Encoding motion")
        tmp=d/"preview.mp4"
        subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-n","-framerate",str(fps),"-i",str(d/pattern),"-c:v","libx264","-threads","2","-preset","veryfast","-pix_fmt","yuv420p","-movflags","+faststart",str(tmp)],check=True,timeout=600)
        info=json.loads(subprocess.run(["ffprobe","-v","error","-show_streams","-of","json",str(tmp)],capture_output=True,text=True,check=True,timeout=30).stdout)
        if not any(s.get("codec_type")=="video" and s.get("width")==width and s.get("height")==height for s in info["streams"]):raise ValueError("Invalid video dimensions")
        with tmp.open("rb") as a,out.open("xb") as b:shutil.copyfileobj(a,b)
    return out

def batch_plan(path,count,theme,audience):
    if not 1<=count<=100:raise ValueError("Count must be 1-100")
    formats=("tool demo","myth check","POV")
    with Path(path).open("x",newline="",encoding="utf-8") as f:
        w=csv.writer(f);w.writerow(["day","format","theme","audience","hook","shot_prompt","caption","status","clip_link"])
        for i in range(count):
            kind=formats[i%3]
            # User-provided fields are escaped for spreadsheet formula safety.
            row=[i+1,kind,theme,audience,"","", "", "needs creative brief",""]
            w.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v for v in row])
    return path

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest="cmd",required=True)
    s.add_parser("styles")
    for cmd in ("preview","render"):
        a=s.add_parser(cmd);a.add_argument("project");a.add_argument("style",choices=STYLES);a.add_argument("--title",required=True);a.add_argument("--values",nargs="+",type=float,default=[])
        if cmd=="render":a.add_argument("--seconds",type=int,default=3)
    a=s.add_parser("batch-plan");a.add_argument("--count",type=int,default=30);a.add_argument("--theme",required=True);a.add_argument("--audience",required=True);a.add_argument("--output",required=True)
    a=p.parse_args()
    try:
        if a.cmd=="styles":print(json.dumps(list(STYLES.values()),indent=2))
        elif a.cmd=="batch-plan":print(batch_plan(a.output,a.count,a.theme,a.audience))
        elif a.cmd=="preview":
            out=output(a.project,a.style,".svg");studio.write_new(out,svg(a.style,a.title,1,a.values));print(out)
        else:print(render(a.project,a.style,a.title,a.values,a.seconds))
    except (ValueError,OSError,subprocess.SubprocessError) as e:
        print("ERROR:",e);return 1
    return 0
if __name__=="__main__":raise SystemExit(main())
