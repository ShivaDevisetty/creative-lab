"""Explicit, local-only production execution. No implicit downloads."""
import argparse
import contextlib
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import studio
import production

ROOT=Path(__file__).resolve().parent
MEDIA={".mp4",".mov",".mkv",".webm",".png",".jpg",".jpeg",".webp",".wav",".mp3",".m4a",".flac"}
def run(args, **kwargs):
    return subprocess.run([str(x) for x in args],check=True,timeout=kwargs.pop("timeout",900),capture_output=True,text=True,**kwargs)
def ff(args,cwd=None):
    return run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-n",*args],cwd=cwd)
def probe(path):
    return json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-of","json","-protocol_whitelist","file,pipe",path],timeout=60).stdout)
def src(project,name):
    path=production.local_file(studio.directory(studio.existing(project),"source"),name)
    if path.resolve() != path or not path.is_file(): raise ValueError("Missing or linked asset: "+name)
    return path
def dest(project,name):
    path=production.local_file(studio.directory(studio.existing(project),"exports"),name)
    if path.exists(): raise ValueError("Output already exists")
    return path
def publish(tmp,out):
    if not tmp.is_file() or not tmp.stat().st_size: raise ValueError("Missing output")
    with tmp.open("rb") as a,out.open("xb") as b: shutil.copyfileobj(a,b)
def media_input(path):
    if path.suffix.lower() not in MEDIA: raise ValueError("Unsupported local media type")
    return ["-protocol_whitelist","file,pipe","-i",str(path)]
def number(v,lo,hi):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not lo<=v<=hi: raise ValueError("Numeric value out of range")
    return v
def timeline(project,manifest,output,*,progress=None,frame_range=None):
    """Sequential trimmed clips, optional caption burn-in, narration/music/SFX mix."""
    out=dest(project,output)
    if out.suffix.lower()!=".mp4": raise ValueError("MP4 output required")
    clips=manifest["clips"]
    if not isinstance(clips,list) or not 1<=len(clips)<=50: raise ValueError("Use 1-50 clips")
    w=int(number(manifest.get("width",1080),64,3840));h=int(number(manifest.get("height",1920),64,3840))
    fps=int(number(manifest.get("fps",30),12,60))
    if w%2 or h%2: raise ValueError("Even dimensions required")
    duration=0
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);names=[]
        for i,c in enumerate(clips):
            p=src(project,c["file"]);seconds=number(c["duration"],.2,120);start=number(c.get("start",0),0,86400)
            duration+=seconds
            if duration>600: raise ValueError("Maximum timeline duration 600 seconds")
            part=d/("part-%03d.mp4"%i)
            args=[]
            if p.suffix.lower() in {".png",".jpg",".jpeg",".webp"}:
                if start: raise ValueError("Still images cannot be trimmed")
                args=["-loop","1","-framerate",str(fps)]
            else: args=["-ss",str(start)]
            args+=media_input(p)
            # Normalize each clip and hold its last frame if source is shorter.
            vf=f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},tpad=stop_mode=clone:stop_duration={seconds}"
            ff(args+["-map","0:v:0","-vf",vf,"-t",str(seconds),"-an","-c:v","libx264","-threads","2","-pix_fmt","yuv420p",part])
            names.append(part.name)
            if progress: progress(i+1,len(clips),"Preparing clips ("+str(i+1)+"/"+str(len(clips))+")")
        (d/"concat.txt").write_text("".join("file '"+n+"'\n" for n in names),encoding="utf-8")
        ff(["-f","concat","-safe","1","-i","concat.txt","-c","copy","joined.mp4"],cwd=d)
        if progress: progress(None,None,"Mixing audio and encoding final video")
        args=["-i","joined.mp4"];filters=[];audio=[]
        tracks=manifest.get("audio",[])
        if len(tracks)>16: raise ValueError("Maximum 16 audio tracks")
        for i,a in enumerate(tracks,1):
            path=src(project,a["file"]);args+=media_input(path)
            gain=number(a.get("gain",1),0,2);delay=int(number(a.get("offset",0),0,duration)*1000)
            filters.append(f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo,volume={gain},adelay={delay}:all=1,apad,atrim=duration={duration}[a{i}]")
            audio.append(f"[a{i}]")
        if audio:
            filters.append("".join(audio)+f"amix=inputs={len(audio)}:duration=longest:normalize=0,alimiter=limit=0.95[aout]")
        captions=manifest.get("captions",[])
        if captions:
            write_srt(d/"captions.srt",captions,duration)
            filters.append("[0:v]subtitles=captions.srt[vout]")
        video_map = "[vout]" if captions else "0:v:0"
        audio_map = "[aout]"
        if frame_range is not None:
            first, last = frame_range
            if type(first) is not int or type(last) is not int or not 0 <= first < last <= int(duration * fps + 1e-7):
                raise ValueError("Range exceeds the composition frame count")
            filters.append(f"{video_map if captions else '[0:v]'}trim=start_frame={first}:end_frame={last},setpts=PTS-STARTPTS[previewv]")
            video_map = "[previewv]"
            if audio:
                start_sample = round(first * 48000 / fps)
                end_sample = round(last * 48000 / fps)
                filters.append(f"[aout]atrim=start_sample={start_sample}:end_sample={end_sample},asetpts=PTS-STARTPTS[previewa]")
                audio_map = "[previewa]"
            duration = (last - first) / fps
        if filters: args+=["-filter_complex",";".join(filters)]
        args+=["-map",video_map]
        if audio: args+=["-map",audio_map,"-c:a","aac","-b:a","192k"]
        else: args+=["-an"]
        args+=["-c:v","libx264","-threads","2","-pix_fmt","yuv420p","-t",str(duration),"-movflags","+faststart","final.mp4"]
        ff(args,cwd=d)
        info=probe(d/"final.mp4")
        v=next(s for s in info["streams"] if s["codec_type"]=="video")
        if (v["width"],v["height"])!=(w,h): raise ValueError("Incorrect dimensions")
        if abs(float(info["format"]["duration"])-duration)>.35: raise ValueError("Unexpected duration")
        if audio and not any(s["codec_type"]=="audio" for s in info["streams"]): raise ValueError("Audio missing")
        publish(d/"final.mp4",out)
    return {"file":str(out),"duration":duration,"sha256":production.digest(out),"visual_review":"pending","rights_review":"pending"}
def timestamp(v):
    ms=round(v*1000);s,ms=divmod(ms,1000);m,s=divmod(s,60);h,m=divmod(m,60)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"
def write_srt(path,captions,duration):
    if len(captions)>2000: raise ValueError("Too many captions")
    lines=[];previous=0
    for i,c in enumerate(captions,1):
        start=number(c["start"],0,duration);end=number(c["end"],0,duration)
        text=c["text"]
        if start<previous or end<=start or not isinstance(text,str) or not text.strip() or len(text)>300 or any(ord(x)<32 and x!="\n" for x in text): raise ValueError("Invalid caption")
        previous=end
        # Strip subtitle markup; captions are literal text.
        text=text.replace("<","").replace(">","").replace("{","").replace("}","")
        lines.append(f"{i}\n{timestamp(start)} --> {timestamp(end)}\n{text}\n")
    path.write_text("\n".join(lines),encoding="utf-8")
def speech(project,textfile,model,output):
    """Local Piper CLI; explicitly approved local model only."""
    text=src(project,textfile).read_text(encoding="utf-8")
    return narrate(project, text, model, output)


def narrate(project, text, model, output):
    out = dest(project, output)
    if out.suffix != ".wav": raise ValueError("WAV required")
    model_path = Path(model).resolve()
    verify_model(model_path)
    if not text.strip() or len(text)>20000: raise ValueError("Invalid script length")
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/"voice.wav"
        run(["piper","--model",model_path,"--output_file",tmp],input=text,timeout=600)
        probe(tmp);publish(tmp,out)
    return str(out)
def verify_model(path):
    # Local sidecar is a human approval record; not a legal determination.
    side=Path(str(path)+".approval.json")
    rec=json.loads(side.read_text(encoding="utf-8"))
    if rec.get("approved") is not True or not rec.get("license") or not rec.get("version") or not rec.get("reviewer") or rec.get("sha256")!=production.digest(path): raise ValueError("Model approval/hash mismatch")
    return rec
def transcribe(project,audio,model,output,*,language="auto"):
    """Offline whisper.cpp CLI using a verified local model."""
    out=dest(project,output)
    if out.suffix not in {".srt", ".vtt"}: raise ValueError("SRT or VTT required")
    if not re.fullmatch(r"auto|[a-z]{2,3}", language): raise ValueError("Invalid transcription language")
    model_path=Path(model).resolve();verify_model(model_path)
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);wav=d/"input.wav"
        ff(media_input(src(project,audio))+["-vn","-ar","16000","-ac","1","-c:a","pcm_s16le",wav])
        flag = "-osrt" if out.suffix == ".srt" else "-ovtt"
        run(["whisper-cli", "-m", model_path, "-f", wav, "-l", language, flag, "-of", d/"captions"], timeout=1800)
        publish(d/("captions" + out.suffix), out)
    return str(out)
def blender(project,output):
    """Render original synthetic scene using trusted bundled script."""
    out=dest(project,output)
    if out.suffix!=".png": raise ValueError("PNG required")
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/"scene.png"
        run(["blender","--background","--factory-startup","--disable-autoexec","--python",ROOT/"adapters/blender_scene.py","--",tmp],timeout=900)
        probe(tmp);publish(tmp,out)
    return str(out)
def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest="cmd",required=True)
    for name in ("timeline","speech","transcribe","blender"):
        a=s.add_parser(name);a.add_argument("project")
        if name=="timeline":a.add_argument("manifest")
        if name=="speech":a.add_argument("textfile");a.add_argument("model")
        if name=="transcribe":a.add_argument("audio");a.add_argument("model")
        a.add_argument("output")
    a=p.parse_args()
    try:
        if a.cmd=="timeline":result=timeline(a.project,json.loads(Path(a.manifest).read_text(encoding="utf-8")),a.output)
        elif a.cmd=="speech":result=speech(a.project,a.textfile,a.model,a.output)
        elif a.cmd=="transcribe":result=transcribe(a.project,a.audio,a.model,a.output)
        else:result=blender(a.project,a.output)
        print(json.dumps(result,indent=2));return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
        print("ERROR:",e,file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
