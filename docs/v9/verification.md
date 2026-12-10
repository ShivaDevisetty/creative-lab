# V9 verification

## Workspace redesign

Verified December 10, 2026 with isolated Studio project files and SQLite preferences. All 35 Python tests and all three Chrome workflows passed. Lint, TypeScript checks, and the production build passed. The redesign workflow checked all 18 preset and appearance pairs for at least 4.5:1 on the tested text token pairs, and exercised system appearance, custom accent, persistence, density, reduced motion, mobile navigation, focus mode, the logo and manifest, the old Engine Manager link, and Settings search. Automated axe checks across the exercised routes and Settings categories passed after the command button label was corrected.

The existing V8 and V9 media workflows reran real FFmpeg rendering, playback, cancellation, retry, technical validation, and downloadable project exports. The Open-Higgsfield loopback check discovered the installed DreamShaper 8 model with inference disabled. The existing project database was backed up and verified before the local server restarted.

[Before and after screenshots](workspace.md) · [Workspace performance](performance.md)

## Original V9 media verification

Verified December 10, 2026 on Windows 11 with Chrome, Python 3.14.7, Node 26.9.0 and FFmpeg/ffprobe 9.1. Doctor reported 20 logical processors, 15.7 GiB RAM, an RTX 4050 Laptop GPU with 6,141 MiB VRAM and 99.1 GiB free disk at capture. Core tools, H.264 encoder and browser were ready. The named AI providers were unnecessary for browser startup and rendering.

| Check | Observed result |
| --- | --- |
| Python unit and integration tests | 35 passed. Includes the 28 existing tests and 7 V9 tests |
| TypeScript, lint and production build | All exited zero |
| Playwright, Windows Chrome | Both workflows passed in 1.3 minutes. Automated axe assertions passed on 21 screens across the suites |
| V8 regression | Project, assets, timeline, motion, output validation and download. Cancellation, retry and failed-job UI. Dark/light, navigation, keyboard and small-viewport cases |
| V9 media | Style archive import and enable, editable layers and real PNG, reference cut analysis, storyboard SVG, chart SVG, cube camera control, measured waveform and seeded cue WAV |
| V9 delivery | Two audio tracks, captions and VTT round-trip, selected frame range, decoded in-browser playback of the final MP4, MP4 download and editable project ZIP |
| Preview parity | A 12-frame selection at 24 fps is within 0.1 s of 0.5 s. Test compares downsampled RGB at matching points with a mean absolute error threshold of 4/255 and confirms audio and video streams |
| Provider boundary | Loopback fixtures verify Ollama model discovery and text response, Open-Higgsfield model status and local PNG protocol, and rejection of remote aliases, endpoints and returned URLs |
| Live provider readiness | Open-Higgsfield responded and reported one installed checkpoint. Ollama, llama.cpp and ComfyUI were unreachable. Piper and whisper.cpp were unavailable |
| Existing data | SQLite backup passed `PRAGMA integrity_check`. Startup and API used the existing project directory and SQLite database |

The actual verification reel is a two-second synthetic edit at 1080 × 1920, 30 fps, H.264 with 48 kHz stereo AAC. The decoded audio measured −23.2 dB mean and −8.1 dB peak via FFmpeg volumedetect. The three-frame contact sheet shows the color cut and visible caption frames. Playwright advanced Chrome playback before capturing the MP4 preview. Cue timing and selected-range checks use synthetic media. No inference, talking-head face tracking, word alignment, multilingual ASR or model-specific speed is verified.

## Reproduce

Use the [README startup and test commands](../../README.md). Run the browser suite with Chrome or CI Chromium and FFmpeg on PATH. Playwright writes fixture outputs under `studio-web/test-results/` and the workflow uploads `studio-v9-verification`.

| Artifact in the V9 test output directory | Contents |
| --- | --- |
| `v9-graphic.png` and `v9-object.png` | Editable graphic on canvas and interactive cube |
| `v9-reel.png` | Chrome playback within the Exports preview |
| `v9-contact-sheet.png` | Decoded MP4 samples from the synthetic reel |
| `verified-reel.mp4` and `v9-ffprobe.json` | Downloaded result and full machine-readable media probe |

The V8 regression also writes `overview.png` and `render-queue.png`. See [performance](performance.md), [security](security.md), [licenses](licenses.md) and [capabilities](capabilities.md).
