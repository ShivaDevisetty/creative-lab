"""Local post-production helpers. Original files remain unchanged."""
import argparse,json,re,tempfile,subprocess
from pathlib import Path
import execution,studio,production
def silence(project,source,threshold=-35,minimum=.5):
    return detect_silence(execution.src(project,source),threshold,minimum)
def detect_silence(path,threshold=-35,minimum=.5):
    """Measured FFmpeg silence intervals for a local media file."""
    execution.number(threshold,-80,-5);execution.number(minimum,.1,10)
    r=execution.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","info",*execution.media_input(path),"-vn","-af",f"silencedetect=noise={threshold}dB:d={minimum}","-f","null","-"])
    out=[];start=None
    for line in r.stderr.splitlines():
        a=re.search(r"silence_start:\s*(-?\d+(?:\.\d+)?)",line)
        b=re.search(r"silence_end:\s*(-?\d+(?:\.\d+)?)",line)
        if a:start=max(0,float(a.group(1)))
        if b and start is not None:
            end=float(b.group(1))
            if end>start:out.append({"start":start,"end":end})
            start=None
    if start is not None:
        end=float(execution.probe(path)["format"]["duration"])
        if end>start:out.append({"start":start,"end":end})
    return {"intervals":out,"review":"suggestions only; no cuts applied"}
def transform(project,source,output,kind):
    p=execution.src(project,source);out=execution.dest(project,output)
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/("result"+out.suffix)
        if kind=="grade":
            if out.suffix!=".mp4":raise ValueError("MP4 required")
            execution.ff(execution.media_input(p)+["-map","0:v:0","-map","0:a?","-vf","eq=contrast=1.04:saturation=1.05","-c:v","libx264","-threads","2","-pix_fmt","yuv420p","-c:a","aac",tmp])
        elif kind=="master":
            if out.suffix!=".wav":raise ValueError("WAV required")
            base=["ffmpeg","-nostdin","-hide_banner","-loglevel","info",*execution.media_input(p),"-vn"]
            r=execution.run(base+["-af","loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json","-f","null","-"])
            matches=re.findall(r"\{[^{}]*\}",r.stderr,re.S)
            if not matches:raise ValueError("No loudness measurements")
            m=json.loads(matches[-1])
            import math
            vals={k:float(m[k]) for k in ("input_i","input_tp","input_lra","input_thresh","target_offset")}
            if not all(math.isfinite(v) for v in vals.values()):raise ValueError("Nonfinite loudness; inspect audio")
            filt="loudnorm=I=-14:TP=-1.5:LRA=11:linear=true:measured_I={input_i}:measured_TP={input_tp}:measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset}".format(**vals)
            execution.ff(execution.media_input(p)+["-vn","-af",filt,"-ar","48000","-c:a","pcm_s16le",tmp])
        else:raise ValueError("Unknown transform")
        execution.probe(tmp);execution.publish(tmp,out)
    return {"file":str(out),"review":"pending","sha256":production.digest(out)}
def contact(project,source,output,count=9):
    if not isinstance(count,int) or not 1<=count<=36:raise ValueError("Count 1-36")
    p=execution.src(project,source);out=execution.dest(project,output)
    if out.suffix!=".jpg":raise ValueError("JPG required")
    duration=float(execution.probe(p)["format"]["duration"])
    execution.number(duration,.01,86400)
    import math
    cols=3;rows=math.ceil(count/cols)
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/"sheet.jpg"
        vf=f"fps={count/duration},scale=240:240:force_original_aspect_ratio=decrease,pad=240:240:(ow-iw)/2:(oh-ih)/2,tile={cols}x{rows}:nb_frames={count}:padding=4:margin=4"
        execution.ff(execution.media_input(p)+["-vf",vf,"-frames:v","1","-threads","1",tmp])
        execution.publish(tmp,out)
    return {"file":str(out),"review":"inspect contact sheet manually"}
def validate(project,source,preset):
    p=execution.src(project,source)
    meta=execution.probe(p);target=studio.PRESETS[preset]
    v=next((s for s in meta["streams"] if s["codec_type"]=="video"),{})
    return {"dimensions_match":(v.get("width"),v.get("height"))==(target["width"],target["height"]),"video_codec":v.get("codec_name"),"audio_present":any(s["codec_type"]=="audio" for s in meta["streams"]),"platform_limits_verified":False}
def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest="cmd",required=True)
    for cmd in ("silence","grade","master","contact","validate"):
        a=s.add_parser(cmd);a.add_argument("project");a.add_argument("source")
        if cmd in ("grade","master","contact"):a.add_argument("output")
        if cmd=="contact":a.add_argument("--count",type=int,default=9)
        if cmd=="validate":a.add_argument("preset",choices=studio.PRESETS)
    a=p.parse_args()
    try:
        if a.cmd=="silence":r=silence(a.project,a.source)
        elif a.cmd=="contact":r=contact(a.project,a.source,a.output,a.count)
        elif a.cmd=="validate":r=validate(a.project,a.source,a.preset)
        else:r=transform(a.project,a.source,a.output,a.cmd)
        print(json.dumps(r,indent=2));return 0
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:
        print("ERROR:",e);return 1
if __name__=="__main__":raise SystemExit(main())
