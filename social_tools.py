"""Original editable social card starter."""
import argparse,textwrap
from xml.sax.saxutils import escape
import execution,studio
def card(project,output,title,subtitle,preset):
    out=execution.dest(project,output)
    if out.suffix!=".svg":raise ValueError("SVG required")
    if not 1<=len(title)<=120 or len(subtitle)>240:raise ValueError("Text length")
    if any(ord(c)<32 for c in title+subtitle):raise ValueError("Control character")
    cfg=studio.PRESETS[preset];w,h=cfg["width"],cfg["height"]
    fs=int(w*.075);small=int(w*.037);lines=textwrap.wrap(title,width=20);sub=textwrap.wrap(subtitle,width=42)
    y=int(h*.29);parts=[f'<rect width="{w}" height="{h}" fill="#111827"/>',f'<rect x="{w*.08}" y="{h*.13}" width="{w*.14}" height="{max(4,h*.012)}" fill="#38bdf8"/>']
    for line in lines:
        parts.append(f'<text x="{w*.08}" y="{y}" font-family="sans-serif" font-size="{fs}" font-weight="bold" fill="white">{escape(line)}</text>');y+=int(fs*1.15)
    y+=small
    for line in sub:
        parts.append(f'<text x="{w*.08}" y="{y}" font-family="sans-serif" font-size="{small}" fill="#b9c8df">{escape(line)}</text>');y+=int(small*1.3)
    if y>h*.9:raise ValueError("Copy too long for target; shorten text")
    studio.write_new(out,f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'+''.join(parts)+'</svg>')
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument("command",choices=["card"]);p.add_argument("project");p.add_argument("output");p.add_argument("--title",required=True);p.add_argument("--subtitle",default="");p.add_argument("--preset",choices=studio.PRESETS,default="instagram-portrait");a=p.parse_args()
    print(card(a.project,a.output,a.title,a.subtitle,a.preset))
if __name__=="__main__":main()
