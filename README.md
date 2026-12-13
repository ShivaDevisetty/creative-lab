<img src="studio-web/public/brand/logo-128.png" width="76" height="76" alt="Creative Lab">

# Creative Lab V11

Creative Lab is a local-first creative studio. Describe what you want in the chat, choose the AI that should plan it, and review, revise and export what the local engines make: SDXL images and region edits, Wan 2.1 video clips, narrated reels with captions, logos, narration and writing. Ollama and the generation engines run on this computer; cloud AI providers are optional, use your own keys and stay off until you allow them. The specialised studios, the Python CLI and MCP share the same project files and typed tools.

![Creative Lab V11: describe what to create, pick the AI, and start](docs/v11/screenshots/v11-home.png)

| In the chat | What happens |
| --- | --- |
| “Create an image of …” | The AI writes the prompt; SDXL renders it. Then Variations, Regenerate, Edit a region (drag a box) or Revise. |
| “Create a 30-second Instagram reel about …” | Script and storyboard, a claim review, narration fitted to the length (within 0.5 s, no words cut), one SDXL picture per scene with an automated defect check, word captions, FFmpeg assembly and automated checks. Revise one scene in words; the rest is reused. |
| “Generate a short video of …” | Wan 2.1 VACE 1.3B: up to 5 s at 832×480 on a 6 GB GPU; attach an image to animate it. |
| “Design a logo for …” | Text-free logo marks; **Export SVG** traces one into real vector paths with one-colour and brand-colour variants and lockups whose name is editable text. |
| Pick a **brand kit** in the chat header | Its colours, fonts, image style, captions, voice, watermark and platform lengths are applied to images, logos, video and reels. |
| **Enhance** under an image or video | Optional Real-ESRGAN upscaling and doubled frame rate, with a before/after comparison. |
| “Narrate: "…"”, “Write a script …”, “Edit this video …” | Kokoro narration, provider writing, or the Auto Video Editor's analysis. |

![Image conversation with a region edit and variations](docs/v11/screenshots/v11-image-chat.png)

[V11 guide: chat, providers and credentials, engines, hardware, consolidation and verification](docs/v11/workspace.md) · [Quality and acceptance closure](docs/v11/workspace.md#quality-and-acceptance-closure) · [Brand kit](docs/v11/screenshots/v11-brand-kit.png) · [Branded reel](docs/v11/screenshots/v11-brand-reel.png) · [Logo vector export](docs/v11/screenshots/v11-logo-vector.png) · [Vector variants and lockup](docs/v11/screenshots/v11-logo-vector-files.png) · [Enhance](docs/v11/screenshots/v11-enhance.png) · [AI Providers & Engines](docs/v11/screenshots/v11-providers.png) · [Reel with automated checks](docs/v11/screenshots/v11-reel-chat.png) · [Video & Reels hub](docs/v11/screenshots/v11-hub.png)

API keys live in Windows Credential Manager and are never returned to the browser or written to project files. Each reply names the provider and engine that handled it, and Studio never switches to a paid provider on its own.

## Earlier releases

![Creative Lab Production Planner with the original requirement and engine recommendations](docs/v10/screenshots/production-planner.png)

[Compare real previews](docs/v10/screenshots/compare-previews.png) · [V10 guide](docs/v10/workspace.md) · [Verification and output](docs/v10/verification.md) · [All 52 requirement outcomes](docs/v10/status.md)

[Dark Overview](docs/v10/screenshots/overview-dark.png) · [Creative Workspace](docs/v10/screenshots/creative-workspace-dark.png) · [Video Editor](docs/v10/screenshots/video-editor-dark.png) · [Capability inventory](docs/v9/capabilities.md)

[V10.1 studio guide](docs/v10.1/workspace.md) · [V10.1 capability ledger](docs/v10.1/status.md) · [V10.1 verification](docs/v10.1/verification.md)

![Finishing Studio with rendered chroma-key and composite jobs](docs/v10.1/screenshots/v101-finishing.png)

## Creative studios

| Studio | Use it for |
| --- | --- |
| Production Planner | Save the exact requirement, measure local references, review eligible engines and queue actual variants. |
| Preview Gallery | Play and compare variants, annotate time ranges, combine compatible elements and approve a full-resolution render. |
| Animated Short Film | Plan timed shots, review references and continuity, export a prompt package, and assemble approved motion clips. |
| Finishing Studio | Render keyed PNG and WebM, composite over an imported background, test 2D plate motion, and measure loudness and quiet intervals. Without a green screen, segment the presenter (PP-HumanSeg, CPU) to render a transparent presenter layer, put text behind the presenter, and cut measured full, medium, close-up and custom crops with eased transitions ([guide](docs/v10.1/presenter.md)). Animate cut-out characters in the **2D rig**: parts on joints, eased keys, outline morphs, cycles, planted contacts and follow-through, rendered with HyperFrames ([guide](docs/v10.1/rig.md)). |
| Story Audit | Import comparable local analytics, inspect transcript evidence, and save script revisions. |
| Image and Logo | Compose text, shapes and image layers. Resize assets, create geometric logo starters, and export SVG or raster files. |
| Auto Video Editor (preview) | Transcribe talking-head footage locally, review suggested retake, filler and pause cuts with evidence, add word-by-word captions, apply personal editing styles measured from your own references, add keyword zooms, HyperFrames headings and cards with sound cues, and export an approved, loudness-mastered vertical MP4. [Guide](docs/auto-editor.md) |
| Video Editor | Sequence and trim clips, split at the playhead, add separate audio tracks and timed captions, then render a frame range or the full composition. Import and export SRT or VTT. |
| Motion Graphics | Preview bundled motion styles and render procedural scenes locally. |
| Audio Studio | Inspect decoded WaveSurfer waveforms, trim and master audio, extract audio from video, and render seeded sound cues. Narrate scripts locally with Kokoro-82M (English US/UK voices): per-sentence takes, mastering, Faster Whisper alignment and insertion into the timeline. [Guide](docs/v10.1/narration.md) |
| Storyboard Studio | Plan shots and notes or import cut candidates from reference-video analysis. |
| 3D Studio | Inspect a cube with editable camera, lighting and material controls. |
| Data Visualization | Build editable bar, line and donut charts. Preview and export charts. |
| Social Media Studio | Export editable SVG social cards and preview the feed. |
| AI Workflow Studio | Build a React Flow diagram of validated reference analysis, waveform measurements or optional local text steps. |

The local planner identifies supported deliverables and proposes compatible tools using capability rules. Its measured reference analysis uses FFmpeg. You can generate four playable reels, compare their edits and looks, and open a compatible version in Video Editor. Advanced editors, automatic beat alignment, avatar and lip sync and local generative video remain open. [Implementation status](docs/v10/status.md)

## Auto Video Editor Preview

**Studios → Auto Video Editor** edits talking-head footage locally:

- It transcribes each word with Faster Whisper.
- It removes long pauses, restarted takes, stutters and filler words, and shows the evidence for each cut.
- It adds word-by-word captions, personal editing styles measured from your own references, keyword zooms, HyperFrames headings and cards, and sound cues.
- It adds talking-head graphics (kinetic text, counters, comment cards, calendars, charts and more), tied to spoken words and kept clear of the face and captions, and split screens with the presenter.
- It mixes voice, music and cues on separate buses, lowers music under speech, masters to −14, −16 or −23 LUFS under a true-peak ceiling, writes stems and exports an approved vertical MP4.
- Local Qwen 3 turns your creative requirement, and requests tied to a moment ("cut this sentence"), into proposals checked against the transcript.
- It matches B-roll and authorized website, product or GitHub screenshots to the words they illustrate by meaning (local embedding model), with source records.
- It frames zooms on a tracked face, measures caption position from reference pixels and makes keyframe snapshots before the final render.

Every cut and every automatic decision is a proposal that you review, and the final export needs your approval.

![Auto Video Editor reviewing a detected retake with transcript evidence](docs/v10.1/screenshots/auto-editor-plan.png)

[Motion and sound](docs/v10.1/screenshots/auto-editor-motion.png) · [Graphics](docs/v10.1/screenshots/auto-editor-graphics.png) · [Requirement proposal](docs/v10.1/screenshots/auto-editor-proposal.png) · [Snapshots and revisions](docs/v10.1/screenshots/auto-editor-snapshots.png) · [Personal styles](docs/v10.1/screenshots/auto-styles.png) · [Approved export](docs/v10.1/screenshots/auto-editor-export.png) · [Full guide](docs/auto-editor.md)

**Install the local engines** (once, into `.local-runtime`, outside Git):

```powershell
.\.venv\Scripts\python.exe setup_manager.py install-faster-whisper --cuda   # omit --cuda for CPU only
.\.venv\Scripts\python.exe setup_manager.py whisper-model --approve-as "Your Name"
.\.venv\Scripts\python.exe setup_manager.py install-hyperframes            # Node.js 22.19+ and Chrome
.\.venv\Scripts\python.exe setup_manager.py install-yt-dlp                 # optional reference downloads
.\.venv\Scripts\python.exe setup_manager.py face-model --approve-as "Your Name"   # optional face tracking (YuNet, MIT)
.\.venv\Scripts\python.exe setup_manager.py embedding-model --approve-as "Your Name"  # optional B-roll by meaning (nomic-embed-text, Apache-2.0)
.\.venv\Scripts\python.exe setup_manager.py install-kokoro             # optional narration (Python 3.10-3.13 base)
.\.venv\Scripts\python.exe setup_manager.py kokoro-model --approve-as "Your Name"  # Kokoro-82M weights, Apache-2.0
.\.venv\Scripts\python.exe setup_manager.py segment-model --approve-as "Your Name"  # PP-HumanSeg presenter matte, Apache-2.0, 6.2 MB
$env:STUDIO_LOCAL_INFERENCE = '1'                                          # optional Qwen/Gemma proposals via local Ollama
.\.venv\Scripts\python.exe studio_doctor.py --providers
```

**Use it.**

1. Import footage in **Asset Library**, open **Auto Video Editor** and choose **Analyze footage**.
2. Optionally write the creative requirement and choose **Interpret requirement with local model**, then apply or dismiss the proposal.
3. Review the suggested cuts and the struck-through transcript. Select words to emphasize or choose **Choose emphasis automatically**, and set captions and motion. Describe B-roll or capture a screenshot, then match it to the transcript.
4. Choose **Save edit**, then **Render motion graphics** if you use them, then **Make keyframe snapshots** or **Render 8-second preview**. Select a snapshot to request a change at that moment.
5. Approve the plan, then choose **Export final MP4**.

**Verification scope.** Transcription accuracy (1.6% word error rate, 96.7% of word starts within 150 ms) and mastering are measured on synthetic fixtures with a known script. Slice 4.1 adds local acceptance on four licensed real talking-head videos from Wikimedia Commons (three public domain, one CC BY 4.0), run with the approved local models. It tested tracking, framing, requirements, revisions, B-roll, captions, snapshots, style reuse and an approved 1080 × 1920 export. Personal footage was not used. Measured results and sources are in [docs/auto-editor.md](docs/auto-editor.md#real-footage).

- **Face tracking.** A face stayed in the middle half of a 9:16 crop of a 16:9 interview in 100 of 101 samples, against 3 of 101 with a centred crop. Preview and export frames matched.
- **Requirements.** 21 requirements pass all 67 checks. Two held-out sets passed 15 of 21 and 14 of 15 checks on their first run, before fixes.
- **Revisions.** All 22 sentence and timestamp revisions pass, and every cut stayed in its target sentence. Free-form requests are scored with five outcomes: correct, safe refusal, wrong change, unsupported or ambiguous. Two held-out sets passed 29 of 31 and 18 of 20 on their first run. Vague requests get a question back, and unsupported ones (music, speed, fonts) are named as unsupported.
- **B-roll by meaning.** Thresholds were set on four clips. On two new held-out clips, 2 of 4 automatic placements were correct and 2 of 10 expected matches were found. 9 of the 10 were placed or offered in the review list. This is far below the 90% precision and 80% recall target, so uncertain matches go to review.
- **Graphics and sound.** All 12 graphic types rendered and checked frame by frame; on a real interview, graphics sat clear of the face and captions, music was lowered 9.4 dB under speech, and a −16 LUFS / −2 dBTP target measured exactly.

**Current limitations.**

- Clear wording is read by rules. Other wording depends on Qwen 3 4B, which misses or misreads clauses. Every step is checked and each clause is reported as applied, partly applied, rejected or not interpreted, so review each proposal.
- B-roll by meaning misses most matches on unseen footage and is below target; uncertain matches go to review, and descriptions and tags you write help most.
- Face tracking frames the largest face. Choose the subject by hand when an interviewer is closer to the camera. Following the presenter crops source lower-thirds.
- Pixel caption measurement misses low-contrast captions on gradients, and only one real captioned reference has been measured.
- B-roll comes from your project and captured pages. There is no stock search or generated B-roll.
- Graphics avoid faces, not hands. The music-ducking check used a synthetic music bed, with no human listening test.
- Avatars, lip sync, voice cloning, segmentation, cinematic animation and generative video need models that are not approved yet.

See the [ledger](docs/v10.1/status.md#auto-video-editor).

## Install and start on Windows

Install Python 3.11 or newer, Node.js 22.12 or newer, and FFmpeg with ffprobe, H.264 and subtitle support. Transparent video uses FFmpeg with libvpx VP9 support. Confirm `python --version`, `node --version`, `ffmpeg -version` and `ffprobe -version` from PowerShell. Reuse existing engines and Ollama models when upgrading.

From your local repository, run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-v8.txt
npm.cmd ci --prefix studio-web
npm.cmd run build --prefix studio-web
.\.venv\Scripts\python.exe studio_api.py
```

For Auto Video Editor engines, see [Auto Video Editor Preview](#auto-video-editor-preview).

Open [Studio](http://127.0.0.1:8765/). Press **Ctrl+C** in the server terminal to stop it. To restart, run the last command again. On macOS or Linux, use `.venv/bin/python` and `npm`.

A modern desktop browser, working storage for source and temporary media, and a CPU with access to FFmpeg are sufficient for the base workflows. GPU and memory requirements depend on the optional model and renderer. The V10 verification machine used an RTX 4050 Laptop GPU with approximately 6 GiB VRAM. Base preview and export testing used FFmpeg and required no generative model. [Measured hardware and model compatibility](docs/v9/providers.md)

## First project

1. Describe what you want in **New Creation**; the chat creates a project for it. Or choose **New project** in **Projects** and save the brief in **Creative Workspace** (Advanced Tools).
2. Open **Asset Library**, import local media, and inspect its metadata. Choose styles, fonts, or templates under **Templates**.
3. Enter the exact requirement in **Production Planner** and choose your authorized sources. Measure references, review the suggested engines, validate, then generate real previews. You can also edit clips, captions and audio directly in **Video Editor**.
4. Follow actual progress in **Render Queue**. Use **Production History** to review finished, cancelled, or failed jobs.
5. Use **Preview Gallery** to compare or revise a version and explicitly approve the final render. Open **Exports** to validate the file, inspect the media, download or package the project.

Use **Settings → Appearance** for light, dark or system mode, ten palettes (Creative Lab purple and blue is the default for new installs), a custom accent and comfortable or compact density. Search the sidebar with **/**, open the command palette with **Ctrl/Cmd+K**, and use **Alt+Shift+F** to focus an editor. [Workspace, navigation, and settings guide](docs/v9/workspace.md)

## Local AI and assistants

Studio can use the installed Ollama models for local creative work. **Qwen3 4B** is the default for planning and writing. **Gemma 3 4B** can analyze images and sampled video frames. Both were verified with Q4_K_M quantization and full GPU offloading on the RTX 4050 Laptop GPU.

- In **Settings → AI Providers and Assistants → Ollama → Advanced Configuration**, choose model defaults and task profiles, save runtime limits, and run text and image tests. Start Studio with `STUDIO_LOCAL_INFERENCE=1` and check that Ollama reports cloud disabled. [Windows setup, profiles, and measured results](docs/v10/ollama.md)

![Creative Lab Advanced Configuration showing the verified Ollama model defaults and inference profiles](docs/v10/screenshots/ollama-advanced-configuration.png)

[Qwen engine recommendations](docs/v10/screenshots/ollama-engine-recommendations.png) · [Live inference test](docs/v10/screenshots/ollama-inference-tests.png) · [Gemma reference observations](docs/v10/screenshots/ollama-visual-reference.png)

- **Open-Higgsfield** provides connectivity, model readiness, and an opt-in PNG workflow when a reviewed local checkpoint and engine are available. [Model configuration and license requirements](docs/v9/providers.md)
- **Claude Code** can open the repository and follow [CLAUDE.md](CLAUDE.md) for the project and local production commands.
- **ChatGPT and Codex** use [AGENTS.md](AGENTS.md) and the same project contract. A browser chat needs explicit sharing of any brief or export.
- **Gemini CLI** can open the repository and follow [GEMINI.md](GEMINI.md). All three assistants share the [local production CLI](docs/v10/workspace.md#assistant-and-prompt-workflow).
- **MCP:** `mcp_server.py` (standard library, stdio) offers the typed creative tools to any MCP client, for example `claude mcp add creative-lab -- python mcp_server.py`. Claude Code generated an SDXL image through it in a live test. [Tools for assistants](docs/v11/workspace.md#tools-for-assistants)

## Architecture and data

The browser uses React, TypeScript, Vite, Tailwind, Radix primitives, Lucide and Zustand. FastAPI serves the app on loopback and publishes render updates using server-sent events. A SQLite worker stages local renders using FFmpeg, resvg and optional reviewed engines.

```mermaid
flowchart LR
  UI[Browser studios] --> API[Local FastAPI]
  CLI[Python CLI] --> P[Project files]
  API --> P
  API --> Q[(SQLite render queue)]
  Q --> W[Local render worker]
  W --> P
  Q -->|Render events| UI
```

| Location | Contents |
| --- | --- |
| `projects/<slug>/` | Brief, style guide, source assets, editor documents and exports |
| `projects/<slug>/production-v10.json` | Requirement, revision history, choices, plan, and timed notes |
| `projects/<slug>/film-v101.json` and `story-audit-v101.json` | Film plans, approved references, analytics cohorts, and revised scripts |
| `projects/<slug>/analysis-v10/` | Cached local reference measurement keyed by file content |
| `.local-runtime/studio-v8.sqlite3` | Studio project metadata, preferences and render queue |
| `studio-web/` | Browser interface, brand assets and browser tests |
| `registry.json` and `docs/` | Canonical creative skills, engine guidance and documentation |

Run `python studio_doctor.py --providers` in the Studio environment or open **Settings → Diagnostics and Performance** for readiness, versions, system information and a downloadable report. [Architecture](docs/v10/architecture.md) · [CLI and production engines](docs/PRODUCTION.md)

## Open-source tools and performance

FFmpeg renders local media, resvg rasterizes vector work, React Flow edits workflow graphs, and WaveSurfer displays measured audio. **Settings → Open-Source Integrations** lists reviewed versions, licenses, readiness notes, and decision categories. The graph and waveform libraries load on demand. Plan validation checks local storage and input budgets. [Integrations and licenses](docs/v10/status.md#runtime-selection-and-source-reviews)

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Studio doesn’t load | Run the production build, check the server terminal and use the exact loopback address above. If the port is in use, stop the previous Studio process you started. |
| Render fails or a codec is missing | Open Render Queue for the error, then check FFmpeg, ffprobe, and encoder readiness in Doctor. |
| A provider or model is unavailable | Verify its loopback endpoint, local engine and exact approved checkpoint. Use Settings to check the connection. |
| A browser preview cannot play | Validate the file, check the browser codec, and use a supported MP4 export or download the original. |

Files and requests are scoped to the local application. Keep credentials, private media and model weights outside Git. Review dependency and model terms separately. [Privacy and security](docs/v9/security.md) · [Licenses and known model limits](docs/v9/licenses.md)

## Contributing

Read [Development](docs/DEVELOPMENT.md) and [AGENTS.md](AGENTS.md). Verify your change with Python tests, lint, type checking, the production build, and the browser workflows.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm.cmd run lint --prefix studio-web
npm.cmd run typecheck --prefix studio-web
npm.cmd run build --prefix studio-web
npm.cmd exec --prefix studio-web -- playwright install chromium
npm.cmd test --prefix studio-web
```

The browser tests use synthetic media. GitHub Actions uploads the screenshots, video and media probe output. [V10 verification](docs/v10/verification.md)
