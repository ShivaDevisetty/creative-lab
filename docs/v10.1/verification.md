# V10.1 verification

Baseline `8e9e84b9ee78fc870b3b1aa394c4fa6ec1037309` on GitHub `main`. Release checks use isolated project and queue databases, except when confirming health of the live local portal. The existing SQLite database passed a backup and in-memory restore. All 43 copied project documents matched their originals after deployment, and the live Studio still listed 18 projects.

| Workflow | Evidence |
| --- | --- |
| Animated Short Film | Chrome created a project, imported media, rejected a missing-reference handoff, approved a source plate, generated a timestamped package without queueing a job, and submitted an approved FFmpeg export. The downloaded MP4 decoded to 1920 × 1080, 24 fps, 48 video frames with an audio stream. |
| Camera and assembly fixture | The Python suite rendered all twelve plate presets at 960 × 540, 24 fps. It also assembled twelve five-second shots with an explicit written prop transfer. FFprobe confirmed 1920 × 1080, 1,440 frames and a 60-second duration. The test uses synthetic imported moving footage. |
| Compositing | Chrome requested a still and clip key, downloaded RGBA PNG and VP9 WebM, verified foreground and background values after alpha decode, and checked a 720 × 1280 composite against a distinct blue backdrop. It also verified reuse of the same unchanged key job. |
| Sound | The verified 2.5-second test file measured −22.24 LUFS and −17.36 dBTP. Its measured quiet interval begins at 1.399977 seconds and reaches the end of the source. |
| Story Audit | Browser CSV import produced comparable cohorts and kept the edited script after reload. Python verified timed JSON evidence, observation filtering, duplicate/invalid input rejection and audit revision recovery. |
| Existing workflows | Python and Chrome regression suites cover project assets, appearance and navigation, local render/export, V9 studios, and V10 planner, compare, combine and open-timeline workflows. The project writer was updated after detecting transient Windows contention. |
| Ollama | With local inference explicitly enabled, Chrome verified Qwen3 text, structured engine suggestions, a 240-frame film outline, and Gemma image inference. A repeat run exposed a short rewrite that exhausted its token budget. A validated single-draft response fixed the tested rewrite path. The portable suite skips host-specific inference. See the [Ollama guide](../v10/ollama.md) for configuration. |

[Approved film prompt and render](screenshots/v101-film.png) · [Local Qwen film outline](screenshots/v101-ollama-film.png) · [Keyed foreground and composite queue](screenshots/v101-finishing.png) · [Saved Story Audit](screenshots/v101-story-audit.png)

The tests use original synthetic fixtures. GitHub Actions attaches generated media, probes, screenshots and job evidence to the run for the release commit. [Creative Lab checks](https://github.com/ShivaDevisetty/creative-lab/actions/workflows/tests.yml)

The Windows verification used Python 3.14.7, Node.js 26.9.0, Chrome 158.0.8127.107 and FFmpeg 9.1. The local Ollama run reported cloud disabled and these measured results for the JIT-loaded models on the RTX 4050 Laptop GPU.

| Task and model | Wall seconds | Prompt / generated tokens | Ollama completion |
| --- | ---: | ---: | --- |
| Recommendations with Qwen3 4B | 7.009 | 150 / 41 | stop |
| Reference image with Gemma 3 4B | 9.430 | 319 / 39 | stop |
| Script refinement with Qwen3 4B | 6.906 | 58 / 20 | stop |
| Film outline with Qwen3 4B | 9.053 | 105 / 196 | stop |

The local Python suite passed 52 tests. The portable Chrome run passed all six applicable workflows. The separate Ollama run passed both configuration and installed-model tests.

## Reproduction

Run with the local Python environment and FFmpeg on `PATH`.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe studio_animate.py --help
npm.cmd run lint --prefix studio-web
npm.cmd run build --prefix studio-web
npm.cmd test --prefix studio-web
npm.cmd audit --prefix studio-web --audit-level=high
```

The checked dependency advisories reported no known vulnerabilities in the pinned npm and Python requirements at the time of the check. Gitleaks reported no findings in the staged files, and the Impeccable detector reported no findings in the changed web UI. FFmpeg fixture outputs use the local CPU. See the [capability ledger](status.md) for unresolved production acceptance.
