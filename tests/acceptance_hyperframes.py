"""HyperFrames validation on synthetic compositions: network and file isolation, deterministic frames, seeking,
preview/export agreement, Chrome isolation and cancellation.

python tests/acceptance_hyperframes.py out.json     # needs the installed HyperFrames engine, Chrome or Edge, FFmpeg
"""
import http.server, json, os, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import execution, local_engines, motion_components  # noqa: E402
from motion_components import Stamp  # noqa: E402

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<style>@import url("http://127.0.0.1:{port}/style.css"); html,body{{margin:0;background:#123}}
#b{{width:320px;height:180px;background:url("http://127.0.0.1:{port}/bg.png")}}</style></head>
<body><div id="root" data-composition-id="main" data-start="0" data-duration="1" data-width="320" data-height="180" data-no-timeline>
<div id="b"></div><img src="http://127.0.0.1:{port}/img.png">{outside}
<script>fetch("http://127.0.0.1:{port}/fetch").catch(()=>{{}});new Image().src="http://127.0.0.1:{port}/beacon";
try{{new WebSocket("ws://127.0.0.1:{port}/ws")}}catch(e){{}}</script></div></body></html>"""


def listener():
    hits = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, hits


def chrome_processes():
    """Command lines of Chrome or Edge processes started for HyperFrames (headless)."""
    if os.name != "nt":
        out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout.splitlines()
    else:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'chrome|msedge' } | ForEach-Object { $_.CommandLine }"],
                             capture_output=True, text=True).stdout.splitlines()
    return [line for line in out if "--headless" in line]


def stamp(work, seconds=2.0):
    component = Stamp(text="APPROVED", note="validation")
    (work / "index.html").write_text(motion_components.composition(component, 480, 270, seconds), encoding="utf-8")
    shutil.copy(ROOT / "assets" / "fonts" / motion_components.FONTS[component.font], work / motion_components.FONTS[component.font])


def main(out_path):
    report = {"hyperframes": local_engines.hyperframes_status()}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # 1. network: every request kind goes to a local listener; the CSP must stop all of them
        server, hits = listener()
        secret = tmp / "outside.png"
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1", str(secret)])
        net = tmp / "net"
        net.mkdir()
        (net / "index.html").write_text(PAGE.format(csp=local_engines.CSP, port=server.server_port, outside=""), encoding="utf-8")
        try:
            local_engines.hyperframes_render(net, tmp / "net.mp4", fps=10, workers=1)
            rendered = True
        except ValueError as error:
            rendered = str(error)[-300:]
        time.sleep(.5)
        report["network"] = {"render": rendered, "requests_received": hits[:], "blocked": not hits}
        # without the Studio policy the composition is refused before Chrome starts
        bare = tmp / "bare"
        bare.mkdir()
        (bare / "index.html").write_text(PAGE.format(csp="default-src *", port=server.server_port, outside=""), encoding="utf-8")
        try:
            local_engines.hyperframes_render(bare, tmp / "bare.mp4")
            report["missing_policy"] = "rendered (unexpected)"
        except ValueError as error:
            report["missing_policy"] = "refused: " + str(error)
        server.shutdown()
        # 2. outside files: a file outside the composition folder, referenced by absolute path or by ../, is refused
        report["outside_file"] = {}
        for name, ref in (("absolute", secret.as_uri()), ("relative", "../outside.png")):
            folder = tmp / ("out-" + name)
            folder.mkdir()
            (folder / "index.html").write_text(PAGE.format(csp=local_engines.CSP, port=1, outside=f'<img src="{ref}">'), encoding="utf-8")
            try:
                local_engines.hyperframes_render(folder, tmp / f"out-{name}.mp4", fps=10, workers=1)
                report["outside_file"][name] = "rendered (unexpected)"
            except ValueError as error:
                report["outside_file"][name] = "refused: " + str(error)[-200:]
        # 3. determinism: the same component with 1 and 3 workers, and twice with 3
        comp = tmp / "stamp"
        comp.mkdir()
        stamp(comp)
        timings = {}
        for name, workers in (("w1", 1), ("w3", 3)):
            timings[name] = local_engines.hyperframes_render(comp, tmp / f"{name}.webm", fmt="webm", fps=30, workers=workers)["seconds"]
            timings[name + "-prores"] = local_engines.hyperframes_render(comp, tmp / f"{name}.mov", fmt="mov", fps=30, workers=workers)["seconds"]
        md5 = lambda p: [line.split(",")[-1].strip() for line in subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-f", "framemd5", "-"],
                                                                               capture_output=True, text=True).stdout.splitlines() if not line.startswith("#")]
        a, b = md5(tmp / "w1.mov"), md5(tmp / "w3.mov")
        report["determinism"] = {"prores_workers_1_vs_3": execution.compare_frames(tmp / "w1.mov", tmp / "w3.mov", alpha=True)
                                 | {"bit_identical_frames": sum(x == y for x, y in zip(a, b)), "of": len(a)},
                                 "vp9_workers_1_vs_3": execution.compare_frames(tmp / "w1.webm", tmp / "w3.webm", alpha=True),
                                 "render_seconds": timings}
        # 4. seeking: frames 1.0-1.5 s rendered alone against the same frames of the full render
        local_engines.hyperframes_render(comp, tmp / "seek.webm", fmt="webm", fps=30, workers=1, start=1.0, end=1.5)
        report["seeking"] = execution.compare_frames(tmp / "w1.webm", tmp / "seek.webm", alpha=True, start_a=1.0, seconds=.5)
        # 5. preview against export: the graphic over a test card, rendered by the timeline as a 1 s preview and as the full export
        project = "hyperframes-validation"
        import studio
        if not (studio.ROOT / "projects" / project).exists():
            studio.new(project)
        for old in ("preview.mp4", "export.mp4"):
            (studio.ROOT / "projects" / project / "exports" / old).unlink(missing_ok=True)
        source = studio.directory(studio.existing(project), "source")
        shutil.copy(tmp / "w3.webm", source / "stamp.webm")
        execution.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=2:r=30", "-pix_fmt", "yuv420p", str(source / "card.mp4")])
        manifest = {"width": 640, "height": 360, "fps": 30, "clips": [{"file": "card.mp4", "start": 0, "duration": 2}],
                    "overlays": [{"file": "stamp.webm", "x": 80, "y": 45, "width": 480, "height": 270, "offset": 0, "duration": 2}]}
        import studio_api
        manifest = studio_api.Timeline.model_validate(manifest).model_dump()
        execution.timeline(project, manifest, "preview.mp4", frame_range=(0, 30))
        execution.timeline(project, manifest, "export.mp4")
        exports = studio.directory(studio.existing(project), "exports")
        report["preview_vs_export"] = execution.compare_frames(exports / "preview.mp4", exports / "export.mp4", seconds=1)
        # 6. isolation and cancellation: Chrome flags while rendering, then kill the render and look for leftovers
        before = set(chrome_processes())
        proc = subprocess.Popen(["node", local_engines.hyperframes_cli(), "render", str(comp), "-o", str(tmp / "cancel.webm"), "--format", "webm",
                                 "--fps", "60", "-w", "2", "--refuse-outside-files", "--strict", "--quiet"],
                                env=local_engines.hyperframes_env(), cwd=comp, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        seen, deadline = [], time.time() + 20
        while time.time() < deadline and not seen:
            seen = [c for c in chrome_processes() if c not in before]
            time.sleep(.3)
        flags = sorted({part.split("=")[0] for c in seen for part in c.split() if part.startswith("--") and any(
            key in part for key in ("headless", "user-data-dir", "remote-debugging", "proxy", "disable-background-networking", "no-sandbox"))})
        remote = sorted({part for c in seen for part in c.split() if part.startswith("--remote-debugging")})
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)] if os.name == "nt" else ["kill", "-9", str(proc.pid)], capture_output=True)
        time.sleep(2)
        left = [c for c in chrome_processes() if c not in before]
        report["isolation"] = {"chrome_seen": len(seen), "flags": flags, "remote_debugging": remote,
                               "user_data_dirs": sorted({part.split("=", 1)[1][:80] for c in seen for part in c.split() if part.startswith("--user-data-dir=")})}
        report["cancellation"] = {"chrome_left_after_kill": len(left), "partial_output": (tmp / "cancel.webm").exists()}
    Path(out_path).write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "hyperframes"}, indent=1)[:3000])


if __name__ == "__main__":
    main(sys.argv[1])
