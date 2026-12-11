# V10 preview verification

## Test environment

Verified on Windows with Python 3.14.7, Node.js 26.9.0, FFmpeg 9.1, Chrome and an RTX 4050 Laptop GPU with 6,141 MiB reported memory. The browser tests used a disposable project workspace, SQLite database and synthetic media. The live Studio restarted on `127.0.0.1:8765` after checking for active jobs. The app and branding asset returned HTTP 200. The original SQLite database was backed up. An in-memory restore passed `PRAGMA integrity_check` and retained the same job count.

## Tests and actual exports

| Check | Result |
| --- | --- |
| Python tests | 39 passed, including API security, legacy projects, timeline rendering, engine eligibility, requirement revisions and a real SVG |
| Frontend lint, type checking and Vite build | Passed |
| Playwright in Chrome | Four workflows passed, including the legacy Studio regression and current redesign |
| Accessibility | Automated WCAG axe assertions passed on sampled screens, including Production Planner and Preview Gallery |
| Reference analysis | Two real source videos imported, cut candidates measured, reference guidance edited and saved |
| Variants | Four different playable video files. Browser playback advanced for each. |
| Engine override | Changed from FFmpeg Fit to Fill. The resulting execution manifests used Fill. |
| Approval and handoff | Combined elements, saved a timed annotation, rendered a scoped caption revision and overlay, explicitly approved the final and opened an editable preview. Prior 320 × 240 timeline draft remained archived. |
| Final output | H.264, 540 × 960, 30 fps, AAC stereo, 2.0 seconds |
| Additional media pipelines | FFprobe verified two 360 × 640 H.264 previews at 2.0 seconds each. Cartoon used the built-in character scene and FFmpeg Fit. Advertisement used a procedural title, synthetic footage and FFmpeg Fill. |
| Security review | Gitleaks found no repository source or history leaks. Bandit reported zero high or medium findings in production Python and three fixture-only warnings across test code. npm audit and the pinned-requirements pip-audit found zero known vulnerabilities. |
| Inference | The original preview checked provider readiness. The updated Ollama workflow has separate live model and browser evidence. [Ollama verification](ollama.md) |

[Planner](screenshots/production-planner.png) · [Planner in dark mode](screenshots/production-planner-dark.png) · [Reference analysis](screenshots/reference-analysis.png) · [Side-by-side comparison](screenshots/compare-previews.png) · [Final export](screenshots/final-export.png)

[Dark Overview](screenshots/overview-dark.png) · [Creative Workspace](screenshots/creative-workspace-dark.png) · [Video Editor](screenshots/video-editor-dark.png)

The additional cartoon and advertisement samples were rendered through the isolated API. The automated verification job uploads screenshots, MP4, FFprobe output and the approved manifest. See [GitHub Actions](https://github.com/ShivaDevisetty/creative-lab/actions/workflows/tests.yml).

## Live performance sample

Five new Chrome pages took 203–277 ms to display the Overview project section, with a 230 ms median. Local API medians were 3.7 ms for the catalog, 21.9 ms for projects, and 12.7 ms for queue jobs. Engine discovery took about 2.4 seconds on one cold request and 2.8 ms at the median. These figures describe one live profile and workload. Different project data and processes affect comparisons with the earlier V9 benchmark.

The main JavaScript bundle was 101.4 kB gzipped. The 87.3 kB graph and 23.3 kB waveform chunks load when those controls are needed.

## Model readiness

The initial preview checked basic provider connectivity. The later Ollama update verified installed Qwen3 4B and Gemma 3 4B with real inference. Open-Higgsfield still reports DreamShaper 8 with inference disabled. Piper, whisper.cpp, Blender and ComfyUI remain unavailable on this verification host. [Current model evidence](ollama.md)

[Open V10 acceptance items](status.md) · [Current local model configuration and verification](ollama.md)
