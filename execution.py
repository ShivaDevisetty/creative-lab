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
MEDIA_DEMUXERS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,image2,png_pipe,apng,jpeg_pipe,webp_pipe,wav,mp3,flac,gif"
MEDIA_READ_OPTIONS = ("-protocol_whitelist", "file,pipe", "-format_whitelist", MEDIA_DEMUXERS, "-max_streams", "64")
def run(args, **kwargs):
    return subprocess.run([str(x) for x in args],check=True,timeout=kwargs.pop("timeout",900),capture_output=True,text=True,**kwargs)
def ff(args,cwd=None):
    return run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-n",*args],cwd=cwd)
def probe(path):
    return json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",*MEDIA_READ_OPTIONS,path],timeout=60).stdout)
def src(project,name):
    path=production.local_file(studio.directory(studio.existing(project),"source"),name)
    if path.resolve() != path or not path.is_file(): raise ValueError("Missing or linked asset: "+name)
    return path
def dest(project,name):
    path=production.local_file(studio.directory(studio.existing(project),"exports"),name)
    if path.resolve() != path or path.exists(): raise ValueError("Output exists or uses a linked path")
    return path
def publish(tmp,out):
    if not tmp.is_file() or not tmp.stat().st_size: raise ValueError("Missing output")
    with tmp.open("rb") as a,out.open("xb") as b: shutil.copyfileobj(a,b)
def media_input(path):
    if path.suffix.lower() not in MEDIA: raise ValueError("Unsupported local media type")
    return [*MEDIA_READ_OPTIONS,"-i",str(path)]
def number(v,lo,hi):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not lo<=v<=hi: raise ValueError("Numeric value out of range")
    return v
def follow(path):
    """Crop position that follows a camera path: [[clip seconds, x 0-1, y 0-1], ...], linear between keyframes."""
    if not path:
        return ""
    if not isinstance(path, list) or len(path) > 600:
        raise ValueError("Use at most 600 camera keyframes per clip")
    rows = [(number(t, 0, 86400), number(x, 0, 1), number(y, 0, 1)) for t, x, y in path]
    if any(b[0] < a[0] for a, b in zip(rows, rows[1:])):
        raise ValueError("Camera keyframes must be in time order")
    def axis(i):
        expr = f"{rows[-1][i]:.4f}"
        for (t0, *a), (t1, *b) in reversed(list(zip(rows, rows[1:]))):
            v0, v1 = a[i - 1], b[i - 1]
            ramp = f"{v0:.4f}+({v1 - v0:.4f})*(t-{t0:.3f})/{max(t1 - t0, .001):.3f}" if t1 > t0 else f"{v1:.4f}"
            expr = f"if(lt(t,{t1:.3f}),{ramp},{expr})"
        return f"if(lt(t,{rows[0][0]:.3f}),{rows[0][i]:.4f},{expr})"
    return (f":x='max(0,min(iw-ow,({axis(1)})*iw-ow/2))':y='max(0,min(ih-oh,({axis(2)})*ih-oh/2))'")


def ease(a, b, seconds):
    """FFmpeg expression in t: 0 at a, smoothstep to 1 after `seconds`, back to 0 at b."""
    p = f"clip(min((t-{a:.3f})/{seconds:.3f},({b:.3f}-t)/{seconds:.3f}),0,1)"
    return f"({p})*({p})*(3-2*({p}))"


def compare_frames(a, b, *, seconds=None, alpha=False, start_a=0):
    """Frame-by-frame PSNR of b against a from their first frames (b scaled to a's size): the preview/export and
    determinism check; start_a skips into a, to compare a seeked render. Identical frames count as inf. Returns frames, identical, min and mean of the finite PSNRs."""
    info = next(s for s in probe(a)["streams"] if s["codec_type"] == "video")
    fmt = "yuva420p" if alpha else "yuv420p"
    vp9 = lambda p: ["-c:v", "libvpx-vp9"] if any(s.get("codec_name") == "vp9" for s in probe(p)["streams"]) else []
    with tempfile.TemporaryDirectory() as td:
        stats = Path(td) / "psnr.log"
        run(["ffmpeg", "-nostdin", "-v", "error", *vp9(a), "-i", str(a), *vp9(b), "-i", str(b),
             *(["-t", str(seconds)] if seconds else []), "-lavfi",
             f"[0:v]trim=start={float(start_a)},setpts=PTS-STARTPTS,format={fmt}[x];[1:v]setpts=PTS-STARTPTS,scale={info['width']}:{info['height']},format={fmt}[y];"
             f"[x][y]psnr=stats_file=psnr.log:shortest=1", "-f", "null", "-"], cwd=td)
        values = [float(m) for m in re.findall(r"psnr_avg:(\S+)", stats.read_text())]
    finite = [v for v in values if math.isfinite(v)]
    return {"frames": len(values), "identical": len(values) - len(finite),
            "psnr_min": round(min(finite), 2) if finite else None, "psnr_mean": round(sum(finite) / len(finite), 2) if finite else None}


def display_size(path):
    """Width and height after FFmpeg applies rotation metadata (as decoders and the presenter matte see the picture)."""
    s = next(r for r in probe(path)["streams"] if r.get("codec_type") == "video")
    turn = s.get("tags", {}).get("rotate") or next((r["rotation"] for r in s.get("side_data_list", []) if "rotation" in r), 0)
    return (int(s["height"]), int(s["width"])) if abs(int(float(turn))) % 180 == 90 else (int(s["width"]), int(s["height"]))


def timeline(project,manifest,output,*,progress=None,frame_range=None,generated=None):
    """Sequential trimmed clips, optional caption burn-in, narration/music/SFX mix."""
    out=dest(project,output)
    if out.suffix.lower()!=".mp4": raise ValueError("MP4 output required")
    clips=manifest["clips"]
    if not isinstance(clips,list) or not 1<=len(clips)<=200: raise ValueError("Use 1-200 clips")
    w=int(number(manifest.get("width",1080),64,3840));h=int(number(manifest.get("height",1920),64,3840))
    fps=int(number(manifest.get("fps",30),12,60))
    if w%2 or h%2: raise ValueError("Even dimensions required")
    duration=0
    framing = manifest.get("framing", "fit")
    if framing not in {"fit", "fill"}:
        raise ValueError("Invalid framing mode")
    look = manifest.get("look", "neutral")
    looks = {"neutral": "", "warm": "colorbalance=rs=.06:bs=-.05", "cool": "colorbalance=rs=-.05:bs=.07",
             "monochrome": "hue=s=0", "vivid": "eq=saturation=1.3:contrast=1.08", "soft": "eq=saturation=.78:contrast=.92"}
    if look not in looks:
        raise ValueError("Invalid color treatment")
    generated = generated or {}
    def asset(name):
        return generated[name] if name in generated else src(project, name)

    with tempfile.TemporaryDirectory() as td:
        d=Path(td);names=[];clip_sound=[];mattes=[]
        # Graphics behind the presenter need the presenter matte cut exactly like the pictures (one per clip, black without one).
        behind_layers = any(o.get("behind") for o in manifest.get("overlays", []))
        if behind_layers and not any(c.get("matte") for c in clips):
            raise ValueError("Graphics behind the presenter need a presenter matte on the clips")
        for i,c in enumerate(clips):
            p=asset(c["file"]);seconds=number(c["duration"],.2,120);start=number(c.get("start",0),0,86400)
            offset = duration
            speed = number(c.get("speed", 1), .5, 2)
            fade = min(number(c.get("fade", 0), 0, 1), seconds / 2)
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
            resize = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}{follow(c.get('follow'))}" if framing == "fill"
                      else f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2")
            turn = {0: "", 90: "transpose=1,", 180: "hflip,vflip,", 270: "transpose=2,"}.get(c.get("rotate", 0))
            if turn is None: raise ValueError("Rotate clips by 0, 90, 180 or 270 degrees")
            vf=f"setpts=(PTS-STARTPTS)/{speed},{turn}{resize},setsar=1,fps={fps},tpad=stop_mode=clone:stop_duration={seconds}"
            if fade:
                vf += f",fade=t=in:st=0:d={fade},fade=t=out:st={seconds-fade}:d={fade}"
            ff(args+["-map","0:v:0","-vf",vf,"-t",str(seconds),"-an","-c:v","libx264","-threads","2","-pix_fmt","yuv420p",part])
            if behind_layers:
                matte = d / ("matte-%03d.mkv" % i)
                if c.get("matte") and not args[0] == "-loop":
                    sw, sh = display_size(p)
                    ff(["-ss", str(start), *media_input(asset(c["matte"])), "-map", "0:v:0", "-vf",
                        f"scale={sw}:{sh}:flags=bicubic,format=gray,{vf.split(',fade=')[0]}", "-t", str(seconds),
                        "-c:v", "ffv1", "-pix_fmt", "gray", matte])
                else:
                    ff(["-f", "lavfi", "-i", f"color=black:s={w}x{h}:r={fps}", "-t", str(seconds), "-vf", "format=gray",
                        "-c:v", "ffv1", matte])
                mattes.append(matte.name)
            if c.get("keep_audio") and any(stream["codec_type"] == "audio" for stream in probe(p)["streams"]):
                stem = d / f"audio-{i:03d}.wav"
                ff(args + ["-map", "0:a:0", "-vn", "-af", f"atempo={speed}", "-ar", "48000", "-ac", "2",
                           "-t", str(seconds), "-c:a", "pcm_s16le", stem])
                clip_sound.append({"file": stem, "offset": offset, "gain": 1, "bus": "voice"})
            names.append(part.name)
            if progress: progress(i+1,len(clips),"Preparing clips ("+str(i+1)+"/"+str(len(clips))+")")
        (d/"concat.txt").write_text("".join("file '"+n+"'\n" for n in names),encoding="utf-8")
        ff(["-f","concat","-safe","1","-i","concat.txt","-c","copy","joined.mp4"],cwd=d)
        if mattes:
            (d / "mattes.txt").write_text("".join("file '" + n + "'\n" for n in mattes), encoding="utf-8")
            ff(["-f", "concat", "-safe", "1", "-i", "mattes.txt", "-c", "copy", "joined-matte.mkv"], cwd=d)
        if progress: progress(None,None,"Mixing audio and encoding final video")
        args=["-i","joined.mp4"];filters=[];audio=[]
        tracks=manifest.get("audio",[])
        if len(tracks)>16: raise ValueError("Maximum 16 audio tracks")
        sounds = [dict(a, file=asset(a["file"])) for a in tracks] + clip_sound
        mix = manifest.get("mix") or {}
        buses, stems = {}, []
        for i, sound in enumerate(sounds, 1):
            path = sound["file"]
            args += media_input(path)
            gain = number(sound.get("gain", 1), 0, 2)
            delay = int(number(sound.get("offset", 0), 0, duration) * 1000)
            fades = ""
            if sound.get("fade_in"):
                fades += f",afade=t=in:st=0:d={number(sound['fade_in'], 0, 10)}"
            if sound.get("fade_out"):
                length = min(float(probe(path)["format"]["duration"]), duration - delay / 1000)
                out_fade = min(number(sound["fade_out"], 0, 10), length)
                fades += f",afade=t=out:st={max(0, length - out_fade):.3f}:d={out_fade}"
            bus = sound.get("bus", "effects")
            if bus not in {"voice", "music", "effects"}:
                raise ValueError("Unknown audio bus")
            filters.append(f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo,volume={gain}{fades},adelay={delay}:all=1,apad,atrim=duration={duration}[a{i}]")
            buses.setdefault(bus, []).append(f"[a{i}]")
        for bus, inputs in buses.items():
            level = number(mix.get(bus + "_db", 0), -24, 12)
            clean = ",highpass=f=80,afftdn=nf=-25,acompressor=threshold=0.125:ratio=3:attack=10:release=200:makeup=1.4" \
                if bus == "voice" and mix.get("clean_voice") else ""
            filters.append("".join(inputs) + f"amix=inputs={len(inputs)}:duration=longest:normalize=0{clean},volume={level}dB[bus_{bus}]")
        duck = {"light": 4, "medium": 8, "strong": 16}.get(mix.get("duck", "off"))
        if duck and "voice" in buses and "music" in buses:
            # The padded key never ends first, so the ducked music always lasts exactly the timeline (deterministic renders).
            filters.append("[bus_voice]asplit=2[bus_voice_main][bus_voice_raw]")
            filters.append("[bus_voice_raw]apad[bus_voice_key]")
            filters.append(f"[bus_music][bus_voice_key]sidechaincompress=threshold=0.02:ratio={duck}:attack=20:release=400:knee=4,"
                           f"apad,atrim=duration={duration}[bus_music_ducked]")
            names_by_bus = {"voice": "[bus_voice_main]", "music": "[bus_music_ducked]"}
        else:
            names_by_bus = {}
        mixed = [names_by_bus.get(bus, f"[bus_{bus}]") for bus in buses]
        if mix.get("stems") and frame_range is None:
            for k, bus in enumerate(list(buses)):
                filters.append(f"{mixed[k]}asplit=2[mix_{bus}][stem_{bus}]")
                mixed[k] = f"[mix_{bus}]"
                stems.append(bus)
        if buses:
            audio = mixed
            master = manifest.get("master")
            peak = number(master.get("true_peak", -1.5), -6, -.5) if master else -1.5
            loud = f"loudnorm=I={number(master['lufs'],-24,-9)}:TP={peak}:LRA=11,aresample=48000," if master else ""
            # The limiter sits 0.3 dB under the ceiling: AAC encoding overshoots it by about 0.1 dB (measured).
            filters.append("".join(audio)+f"amix=inputs={len(audio)}:duration=longest:normalize=0,apad=pad_dur=1,{loud}alimiter=limit={10 ** ((peak - .3) / 20) if master else .95:.4f}:level=0:latency=1[aout]")
        video = "[0:v]"
        if looks[look]:
            filters.append(f"{video}{looks[look]}[grade]")
            video = "[grade]"
        if manifest.get("grade"):
            g = manifest["grade"]
            filters.append(f"{video}eq=brightness={number(g['brightness'],-.3,.3)}:contrast={number(g['contrast'],.5,2)}"
                           f":saturation={number(g['saturation'],0,3)}[eq]")
            video = "[eq]"
        overlays = manifest.get("overlays", [])
        if len(overlays) > 16:
            raise ValueError("Use at most 16 overlay layers")
        inputs = [len(sounds) + 1]

        def layer(overlay, video):
            nonlocal args
            index = inputs[0]
            inputs[0] += 1
            path = asset(overlay["file"])
            width = int(number(overlay["width"], 16, w))
            height = int(number(overlay["height"], 16, h))
            x = int(number(overlay["x"], 0, w-width))
            y = int(number(overlay["y"], 0, h-height))
            begin = number(overlay["offset"], 0, duration)
            seconds = number(overlay["duration"], .2, duration)
            if begin + seconds > duration + .001:
                raise ValueError("Overlay extends beyond the composition")
            if path.suffix.lower() == ".webm" and any(row.get("codec_name") == "vp9" for row in probe(path)["streams"]):
                args += ["-c:v", "libvpx-vp9"]  # the native VP9 decoder drops the alpha channel
            args += media_input(path)
            alpha = number(overlay.get("opacity", 1), 0, 1)
            fit = {None: f"scale={width}:{height}:force_original_aspect_ratio=decrease,format=yuva420p",
                   "cover": f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},format=yuva420p",
                   "contain": f"scale={width}:{height}:force_original_aspect_ratio=decrease,format=yuva420p,"
                              f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black@0"}.get(overlay.get("fit"))
            if fit is None:
                raise ValueError("Invalid overlay fit")
            filters.append(f"[{index}:v]{fit},colorchannelmixer=aa={alpha},setpts=PTS-STARTPTS+{begin}/TB[layer{index}]")
            slide = min(number(overlay.get("slide", 0), 0, 2), seconds / 2)
            if slide:  # from the nearer top or bottom edge, eased in and out
                away = -height - y if y + height / 2 < h / 2 else h - y
                y = f"'{y}+({away})*(1-{ease(begin, begin + seconds, slide)})'"
            filters.append(f"{video}[layer{index}]overlay={x}:{y}:enable='between(t,{begin},{begin+seconds})'[with{index}]")
            return f"[with{index}]"

        behind = [o for o in overlays if o.get("behind")]
        if behind:  # drawn over the background, then the presenter (picture through the matte) goes back on top
            filters.append(f"{video}split=2[behindbase][behindfront]")
            video = "[behindbase]"
            for overlay in behind:
                video = layer(overlay, video)
            args += ["-i", "joined-matte.mkv"]
            filters.append(f"[{inputs[0]}:v]format=gray,lut=c0='clip((val-128)*2.5+128,0,255)'[behindmatte]")
            inputs[0] += 1
            filters.append("[behindfront][behindmatte]alphamerge[behindpresenter]")
            filters.append(f"{video}[behindpresenter]overlay=shortest=1[behind]")
            video = "[behind]"
        zoom = manifest.get("zoom")
        if zoom and zoom.get("events"):
            if len(zoom["events"]) > 40:
                raise ValueError("Use at most 40 zoom events")
            ax, ay = number(zoom["anchor_x"], 0, 1), number(zoom["anchor_y"], 0, 1)
            terms, xs, ys = [], [str(ax)], [str(ay)]
            for event in zoom["events"]:
                a, b = number(event["start"], 0, duration), number(event["end"], 0, duration)
                ramp = min(.25, (b - a) / 2)
                if b - a < .2:
                    raise ValueError("Zoom events need at least 0.2 seconds")
                terms.append(f"{number(event['scale'], 1, 1.3) - 1:.4f}*between(it,{a:.3f},{b:.3f})*min(1,min((it-{a:.3f})/{ramp:.3f},({b:.3f}-it)/{ramp:.3f}))")
                # A tracked anchor replaces the default inside its own event window.
                for key, base, parts in (("anchor_x", ax, xs), ("anchor_y", ay, ys)):
                    if event.get(key) is not None:
                        parts.append(f"{number(event[key], 0, 1) - base:.4f}*between(it,{a:.3f},{b:.3f})")
            filters.append(f"{video}zoompan=z='1+{'+'.join(terms)}':x='(iw-iw/zoom)*({'+'.join(xs)})':y='(ih-ih/zoom)*({'+'.join(ys)})'"
                           f":d=1:s={w}x{h}:fps={fps}[zoomed]")
            video = "[zoomed]"
        splits = manifest.get("splits", [])
        if len(splits) > 20:
            raise ValueError("Use at most 20 split-screen windows")
        half = h // 2 // 2 * 2
        for k, split in enumerate(splits):  # the presenter band moves into its half; the overlay layer fills the other half
            a, b = number(split["start"], 0, duration), number(split["end"], 0, duration)
            top = int(min(h - half, max(0, number(split["face_y"], 0, 1) * h - half / 2)))
            to = 0 if split.get("presenter", "top") == "top" else h - half
            if split.get("presenter", "top") not in {"top", "bottom"} or b <= a:
                raise ValueError("Invalid split-screen window")
            filters.append(f"{video}split=2[splitbase{k}][splitcopy{k}]")
            filters.append(f"[splitcopy{k}]crop={w}:{half}:0:{top}[splitband{k}]")
            slide = min(number(split.get("slide", 0), 0, 2), (b - a) / 2)
            y = f"'{top}+({to - top})*{ease(a, b, slide)}'" if slide else to  # glides from where the presenter is
            filters.append(f"[splitbase{k}][splitband{k}]overlay=0:{y}:enable='between(t,{a},{b})'[split{k}]")
            video = f"[split{k}]"
        for overlay in overlays:
            if not overlay.get("behind"):
                video = layer(overlay, video)
        captions = manifest.get("captions", [])
        if captions:
            write_srt(d/"captions.srt", captions, duration)
            style = manifest.get("caption_style", "plain")
            if style == "animated":
                write_animated_captions(d / "captions.ass", captions)
                filters.append(f"{video}ass=captions.ass[vout]")
            elif style == "word":
                write_word_captions(d / "captions.ass", captions, manifest.get("caption_options") or {}, w, h)
                filters.append(f"{video}ass=captions.ass[vout]")
            elif style == "plain":
                filters.append(f"{video}subtitles=captions.srt[vout]")
            else:
                raise ValueError("Unsupported caption style")
            video = "[vout]"
        video_map = video if video != "[0:v]" else "0:v:0"
        audio_map = "[aout]"
        if frame_range is not None:
            first, last = frame_range
            if type(first) is not int or type(last) is not int or not 0 <= first < last <= int(duration * fps + 1e-7):
                raise ValueError("Range exceeds the composition frame count")
            filters.append(f"{video}trim=start_frame={first}:end_frame={last},setpts=PTS-STARTPTS[previewv]")
            video_map = "[previewv]"
            if audio:
                start_sample = round(first * 48000 / fps)
                end_sample = round(last * 48000 / fps)
                filters.append(f"[aout]atrim=start_sample={start_sample}:end_sample={end_sample},asetpts=PTS-STARTPTS[previewa]")
                audio_map = "[previewa]"
            duration = (last - first) / fps
        if filters: args+=["-filter_complex_threads","2","-filter_complex",";".join(filters)]
        args+=["-map",video_map]
        if audio: args+=["-map",audio_map,"-c:a","aac","-b:a","192k"]
        else: args+=["-an"]
        crf = str(int(number(manifest.get("crf", 23), 15, 32)))
        args+=["-c:v","libx264","-threads","2","-crf",crf,"-pix_fmt","yuv420p","-t",str(duration),"-movflags","+faststart","final.mp4"]
        for bus in stems:
            args += ["-map", f"[stem_{bus}]", "-c:a", "pcm_s24le", "-ar", "48000", "-t", str(duration), f"stem-{bus}.wav"]
        ff(args,cwd=d)
        info=probe(d/"final.mp4")
        v=next(s for s in info["streams"] if s["codec_type"]=="video")
        if (v["width"],v["height"])!=(w,h): raise ValueError("Incorrect dimensions")
        if abs(float(info["format"]["duration"])-duration)>.35: raise ValueError("Unexpected duration")
        if audio and not any(s["codec_type"]=="audio" for s in info["streams"]): raise ValueError("Audio missing")
        sync = None
        if audio:  # stream starts and lengths must agree within one frame
            a = next(s for s in info["streams"] if s["codec_type"] == "audio")
            sync = {"start_offset": round(float(a.get("start_time", 0)) - float(v.get("start_time", 0)), 4),
                    "length_difference": round(float(a.get("duration", duration)) - float(v.get("duration", duration)), 4)}
            if abs(sync["start_offset"]) > 1 / fps or abs(sync["length_difference"]) > 2 / fps + .03:
                raise ValueError(f"Audio and video are out of sync: {sync}")
        loudness = None
        master = manifest.get("master")
        if audio and master and frame_range is None:
            # Single-pass loudnorm undershoots short or sparse programmes: measure, then correct the gain once.
            target, peak = number(master["lufs"], -24, -9), number(master.get("true_peak", -1.5), -6, -.5)
            loudness = measure_loudness(d / "final.mp4")
            error = round(target - loudness["lufs"], 2)
            if abs(error) > .5:
                ff(["-i", "final.mp4", "-map", "0:v", "-c:v", "copy", "-map", "0:a", "-af",
                    f"volume={error}dB,alimiter=limit={10 ** ((peak - .3) / 20):.4f}:level=0:latency=1", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", "corrected.mp4"], cwd=d)
                (d / "corrected.mp4").replace(d / "final.mp4")
                loudness = {**measure_loudness(d / "final.mp4"), "corrected_db": error, "first_pass_lufs": loudness["lufs"]}
        published = []
        for bus in stems:
            target = out.with_name(f"{out.stem}-{bus}.wav")
            publish(d / f"stem-{bus}.wav", target)
            published.append({"bus": bus, "file": target.name, "sha256": production.digest(target)})
        publish(d/"final.mp4",out)
    return {"file":str(out),"duration":duration,"sha256":production.digest(out),"visual_review":"pending","rights_review":"pending",
            **({"av_sync": sync} if sync else {}), **({"stems": published} if published else {}),
            **({"loudness": loudness} if loudness else {})}
def measure_loudness(path):
    """Integrated loudness (LUFS), true peak (dBTP) and loudness range of a file's audio."""
    err = run(["ffmpeg", "-nostdin", "-hide_banner", "-i", path, "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"], timeout=900).stderr
    summary = err.rsplit("Summary:", 1)[-1]
    grab = lambda label, unit: float(re.search(label + r":\s+(-?[\d.]+|-inf) " + unit, summary).group(1).replace("-inf", "-120"))
    return {"lufs": grab("I", "LUFS"), "true_peak": grab("Peak", "dBFS"), "lra": grab("LRA", "LU")}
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
def write_animated_captions(path, captions):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 384
PlayResY: 288
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Main,Arial,20,&H00FFFFFF,&H00FFFFFF,&H00171C25,&H00171C25,-1,0,0,0,100,100,0,0,1,2,0,2,22,22,28,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    rows = [header]
    for caption in captions:
        start = timestamp(caption["start"]).replace(",", ".")[:-1]
        end = timestamp(caption["end"]).replace(",", ".")[:-1]
        text = caption["text"].replace("\\", "／").replace("{", "｛").replace("}", "｝").replace("\n", r"\N")
        rows.append(f"Dialogue: 0,{start},{end},Main,,0,0,0,," + r"{\fad(120,120)}" + text + "\n")
    path.write_text("".join(rows), encoding="utf-8")


def ass_color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", value): raise ValueError("Use #RRGGBB caption colours")
    return "&H00" + value[5:7] + value[3:5] + value[1:3] + "&"
def ass_text(value):
    return value.replace("\\", "／").replace("{", "｛").replace("}", "｝").replace("\n", " ")
def write_word_captions(path, captions, options, width, height):
    """Word-by-word captions: each chunk stays on screen and the spoken word is highlighted."""
    font = options.get("font", "Arial")
    if not isinstance(font, str) or not re.fullmatch(r"[A-Za-z0-9 ]{1,40}", font): raise ValueError("Invalid caption font")
    size = int(number(options.get("size", 72), 24, 200)); margin = int(number(options.get("margin", 360), 0, 1500))
    align = {"lower": 2, "middle": 5, "upper": 8}.get(options.get("position", "lower"))
    if align is None: raise ValueError("Invalid caption position")
    base, hot, edge = (ass_color(options.get(k, d)) for k, d in (("color", "#FFFFFF"), ("highlight", "#FFD400"), ("outline", "#000000")))
    rows = ["[Script Info]\nScriptType: v4.00+\n", f"PlayResX: {width}\nPlayResY: {height}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n",
            "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,"
            "ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n",
            f"Style: Word,{font},{size},{base[:-1]},{base[:-1]},{edge[:-1]},&H64000000,-1,0,0,0,100,100,0,0,1,{max(2, size // 14)},2,{align},60,60,{margin},1\n",
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"]
    clock = lambda v: timestamp(v).replace(",", ".")[:-1]
    for caption in captions:
        words = caption.get("words") or []
        if not words:
            rows.append(f"Dialogue: 0,{clock(caption['start'])},{clock(caption['end'])},Word,,0,0,0,,{ass_text(caption['text'])}\n")
            continue
        for k, word in enumerate(words):
            start = caption["start"] if k == 0 else word["start"]
            end = words[k + 1]["start"] if k + 1 < len(words) else caption["end"]
            if end <= start: continue
            text = " ".join(("{\\c" + hot + "}" + ass_text(w["text"]) + "{\\c" + base + "}") if j == k else ass_text(w["text"])
                            for j, w in enumerate(words))
            rows.append(f"Dialogue: 0,{clock(start)},{clock(end)},Word,,0,0,0,,{text}\n")
    path.write_text("".join(rows), encoding="utf-8")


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
    return transcribe_file(src(project, audio), model, dest(project, output), language=language)


def transcribe_file(source, model, out, *, language="auto", start=0, seconds=None):
    if out.suffix not in {".srt", ".vtt"}: raise ValueError("SRT or VTT required")
    if not re.fullmatch(r"auto|[a-z]{2,3}", language): raise ValueError("Invalid transcription language")
    model_path=Path(model).resolve();verify_model(model_path)
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);wav=d/"input.wav"
        duration = ["-t", str(seconds)] if seconds is not None else []
        ff(["-ss", str(start), *media_input(source), *duration, "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav])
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
