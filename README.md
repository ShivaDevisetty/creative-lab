# Creative Lab

**One repository for creative production with Claude, ChatGPT, Codex and Gemini.**

Creative Lab is a project-independent, local-first framework for producing logos, images, videos, Instagram Reels, motion graphics, animations, audio and branded digital media. It combines shared agent instructions, creative skills, optional engine discovery, original procedural renderers, reusable resources, project workspaces and production tooling.

> **Engine status:** The repository contains executable local tooling as well as candidate engines, planning templates and reference catalogs. Registered tools are not necessarily installed, integrated, licensed for your use or runtime-tested. Local audiovisual composition and optional engine adapter code are available; generative model runtime validation and full automatic reel generation remain incomplete.

## Launch Creative Lab Studio V8

Creative Lab Studio is a local browser application for project briefs, asset import, timeline editing, render jobs, technical validation and exports. It uses the existing Python engines and project folders.

Install Python 3.11+, Node.js 22.12+ and FFmpeg plus ffprobe. Open PowerShell in the repository:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-v8.txt
npm.cmd ci --prefix studio-web
npm.cmd run build --prefix studio-web
.\.venv\Scripts\python.exe studio_api.py
```

Open [Creative Lab Studio](http://127.0.0.1:8765/). Keep the server running while you work. If V7 is already using the port, close that process first. For Linux or macOS, use `.venv/bin/python` and `npm` in place of the Windows commands.

Start with **Projects → New project**, write the brief in **Creative Workspace**, then add files through **Asset Library**. Use **Video Editor** or another production view to render. **Render Queue** shows live status, and **Exports** offers technical validation, playback and downloads.

See the [V8 architecture and test guide](docs/ARCHITECTURE-V8.md) for the implementation details, security model and supported formats. Optional generative engines and approved local speech models still require separate CLI setup.

## What you can use it for

| Creative area | Intended coverage |
| --- | --- |
| Branding | Logos, wordmarks, monograms, mascots, icons, brand kits and logo reveals |
| Images | Illustrations, photography, posters, thumbnails, editing and restoration |
| Video | Product demos, promotional films, explainers, cinematic stories and tutorials |
| Short-form | Instagram Reels, YouTube Shorts, Facebook Reels, TikTok and WhatsApp Status |
| Animation | 2D/3D concepts, motion graphics, typography, diagrams and animated charts |
| Audio | Narration, music, sound effects, subtitles and dubbing workflows |
| Design | Social posts, carousels, print, device mockups, UI presentations and campaigns |
| Production | Asset import, batch planning, local jobs, technical QA, preview and packaging |

## AI assistant compatibility

| Assistant | Entry point | Execution |
| --- | --- | --- |
| Claude Code | [CLAUDE.md](CLAUDE.md) | Local coding and production tools when installed |
| OpenAI Codex | [AGENTS.md](AGENTS.md) | Local or connected coding environment |
| Gemini CLI | [GEMINI.md](GEMINI.md) | Local coding and production tools when installed |
| ChatGPT, Claude and Gemini web | [CREATIVE.md](CREATIVE.md) | Accessible files and available native tools; local shell access is not automatic |

All agents follow the same [canonical creative contract](CREATIVE.md). Browser assistants need supported repository/file access; MCP connectivity depends on the client.

## Inventory

| Component | Count | Meaning |
| --- | ---: | --- |
| Production engines and providers | 111 | Optional candidates, not installed by default |
| General creative skills | 21 | Task-specific instructions |
| Dedicated motion skills | 12 | Original skill instructions |
| Motion style presets | 58 | Shared procedural SVG prototype families |
| Visual design styles | 32 | Original palette and style guidance |
| Logo styles | 16 | Design recipes, not a logo asset pack |
| Font families | 60 | Discoverable references |
| Creative resource sources | 58 | Fonts, icons, images, illustrations and design systems |
| Effect recipes | 20 | Planning references, not implemented effect plugins |
| Creative planning templates | 40 | Structured JSON briefs |
| Capability routes | 30 | Engine discovery mappings |
| Platform presets | 18 | Target dimensions, not verified upload limits |
| Extended workflows | 9 | Production recipes |
| Motion reference sources | 9 | External prompt and video references |
| Fixed production adapters | 6 | FFmpeg and Inkscape operations |

## Architecture

```mermaid
flowchart TD
    A[Claude Code / Codex / Gemini CLI / compatible assistants] --> B[Shared creative instructions]
    B --> C[Skills, resources and engine discovery]
    C --> D[Isolated project and production brief]
    D --> E[Local renderers and fixed adapters]
    C -. Optional reviewed integration .-> F[External engines and models]
    F -. When configured .-> E
    E --> G[Job queue and preview]
    G --> H[Technical QA and human review]
    H --> I[Editable source and final exports]
```

## Quick start

Prerequisites: Python 3.10+. FFmpeg and ffprobe on PATH for video/media processing; Inkscape for SVG rasterization. Optional engines require separate reviewed installation. No API keys or paid service are required for the basic deterministic tools.

```powershell
git clone https://github.com/ShivaDevisetty/creative-lab.git
cd creative-lab
python studio.py doctor
python production.py doctor
python -m unittest discover -s tests
```

### Create a logo and motion preview

```powershell
python studio.py new nova
python studio.py plan nova logo-design app-icon
python studio.py logo nova "NOVA"
python motion.py preview nova hologram --title "Data pipeline"
python motion.py render nova stat-chart --title "Illustrative metrics" --values 10 20 30 40 --seconds 3
python studio.py validate nova
python studio.py package nova
```

The logo generator produces a geometric SVG starter. Motion renders require FFmpeg with SVG decoding and H.264 encoding support; output is procedural animation, not generative footage. Use real verified values for factual charts. Choose a new project or filename for repeated exports.

### Produce a reel batch plan

```powershell
python motion.py batch-plan --count 30 --theme "Technology" --audience "Developers" --output reels-plan.csv
```

This creates a CSV planning scaffold with alternating formats. An agent fills hooks, captions and shot prompts; it does not generate 30 finished videos.

### Process existing media

```powershell
python studio.py new media-demo
python production.py asset media-demo input.png reference.png
python production.py submit media-demo image-resize reference.png portrait.png --width 1080 --height 1920
python production.py work media-demo
python production.py jobs media-demo
```

Supply an actual local input.png. Fixed adapter operations: image resize, video conversion, video trim, GIF generation, audio extraction and SVG-to-PNG.

## Creative discovery

| Task | Command |
| --- | --- |
| General skills | `python studio.py skills` |
| All engine candidates | `python engine_manager.py list` |
| Reel engine discovery | `python engine_manager.py route reels-production` |
| AI video candidates | `python engine_manager.py list --category video-generation` |
| Installed tool discovery | `python engine_manager.py doctor` |
| Executable adapters | `python production.py adapters` |
| Motion styles | `python motion.py styles` |
| Image and icon resources | `python resource_manager.py list` |
| Font families | `python resource_manager.py fonts` |
| Visual styles | `python resource_manager.py styles` |
| Logo styles | `python resource_manager.py logos` |

### Engine ecosystem

Candidate tools include ComfyUI, Diffusers, FLUX, Wan, LTX, HyperFrames, FFmpeg, Blender, Motion Canvas, Remotion, MoviePy, Inkscape, OpenCut, Whisper, Kokoro, Real-ESRGAN and many others. See the [complete catalog](docs/ENGINE-CATALOG.md).

HyperFrames has an optional local adapter; Lemo-Opuscar and Claude Video Effects remain registered candidates. Runtime and license review remain pending. ReelFactory and Higgsfield are disabled external providers. Do not install remote scripts, download model weights, connect accounts, upload assets or spend credits without appropriate approval.

### Motion and reel styles

The 12 dedicated skills are hologram, ink-doodle, deep-time, blue-grid, neon-silhouette, pov-doodle, map-route, headline, ink-wash, teardown, paper-desk and stat-chart. Additional presets cover whiteboard explainers, dark-tech keynotes, watercolor, kinetic typography, product reveals, documentary stories and more.

The supplied motion prototypes use shared procedural SVG families, not 58 distinct professional renderers. Map-route is an abstract diagram and teardown is illustrative unless custom factual assets are supplied.

See [motion styles](motion-styles/registry.json), [effect recipes](effects/registry.json), [reel workflows](reel-factory/README.md) and [prompt references](prompt-library/README.md). Narration, word-timed captions, beat sync and sound cues have planning support; local timeline assembly is implemented; automatic beat detection and music generation remain pending.

### Design resources

The [resource library](resources/README.md) covers Google Fonts, Fontsource, Lucide, Solar, Tabler, Phosphor, Iconify, Openverse, Wikimedia Commons, Poly Haven, design systems and color palettes. Fonts, stock images and third-party logos are references, not downloaded assets. Verify individual licenses, trademarks and attribution requirements before use. Some sources have custom terms rather than open-source licenses.

### Platform presets

Instagram Reels/Stories, Facebook Reels, YouTube Shorts, TikTok and WhatsApp Status use a default vertical target of 1080 × 1920. Landscape video defaults to 1920 × 1080, square posts to 1080 × 1080, and Instagram portrait posts to 1080 × 1350. Other presets cover thumbnails, banners, app icons and 4K. See [platform presets](presets/platforms.json) and verify current platform requirements before publishing.

## Preview studio

```powershell
python production.py preview
```

With V8 built and its Python dependencies installed, this command opens the unified Studio server. Use `python production.py preview --legacy` for the previous read-only dashboard. The original standalone files remain available for CLI workflows:

- [Media preview](preview-studio/index.html)
- [Visual palette gallery](preview-studio/styles.html)
- [Motion style catalog](preview-studio/motion-gallery.html)

These pages are basic review tools. The [timeline manifest editor](preview-studio/timeline.html) supports ordered clips, trimming, audio offsets and caption edits; it is not a full real-time NLE.

## Give your AI assistant a requirement

Open the repository in Claude Code, Codex or Gemini CLI and use this prompt:

```text
Use Creative Lab as the creative production framework.
Read CREATIVE.md and the applicable skills, resources, engine registry
and production workflows. Select the appropriate tools and styles,
create an isolated project, produce editable source assets, render
real previews, validate the outputs and package the deliverables.
Use local/free tools by default. Ask before installing dependencies,
downloading models, using paid services or publishing.
Report any missing capability instead of fabricating results.

My requirement: Create a 30-second vertical product launch reel
with original motion graphics, brand colors, narration and captions.
```

The agent must report missing narration, caption or rendering capabilities when the requested workflow cannot be executed.

## Repository layout

```text
creative-lab/
├── CLAUDE.md / AGENTS.md / GEMINI.md
├── CREATIVE.md                Shared instructions
├── studio.py                   Workspace, logo, demo render, QA, packaging
├── engine_manager.py           Engine discovery and hardware checks
├── production.py               Local jobs, assets, adapters and preview
├── resource_manager.py          Design resource discovery
├── motion.py                   SVG/MP4 prototypes and reel CSV planning
├── mcp_server.py               Optional read-only MCP discovery
├── registry.json               General skill registry
├── engines/                    Engine candidates and routes
├── integrations/               Optional provider metadata
├── skills/                     General creative instructions
├── motion-styles/              Dedicated skills and style presets
├── effects/                    Effect recipes
├── resources/                  Fonts, pictures, icons, logo and style references
├── prompt-library/             Original briefs and external references
├── reel-factory/               Scripts, hooks, timing and batch workflows
├── workflows/                  Extended production recipes
├── presets/                    Platform dimensions
├── templates/                  Creative briefs, approvals and timeline manifests
├── preview-studio/             Local browser review pages
├── projects/                   Ignored local workspaces
├── tests/                      Automated test source
├── .github/workflows/           CI configuration
└── docs/                       Production guides and acceptance roadmap
```

## Implementation status and roadmap

| Area | Current status |
| --- | --- |
| Agent instructions, discovery and catalogs | Implemented |
| SVG starters and procedural motion renderer | Code implemented; runtime verification required |
| Local queue, asset hashing, caching and recovery | Code implemented; runtime verification required |
| Media conversion adapters | Six fixed operations; local tools required |
| Preview dashboard | Basic read-only implementation |
| MCP | Discovery plus explicitly opt-in local execution |
| CI and tests | Configuration and test code present; results not asserted |
| Generative image/video inference | Local ComfyUI client implemented; runtime validation pending |
| HyperFrames, Blender and other engine adapters | HyperFrames, Blender, Remotion, Piper, whisper.cpp and ComfyUI code added; external runtime tests pending |
| Dependency/model installation and GPU scheduling | Offline approved wheel installation, model hash checks and advisory NVIDIA reservation; full scheduling pending |
| Full audiovisual reel automation | Local clip/audio/caption composition implemented; automated creative generation and sync pending |
| Advanced editor and timeline | Editable timeline manifest UI implemented; real-time multitrack editing pending |
| End-to-end tests and security/license audit | Synthetic media integration test and checks added; actual evidence and full audit pending |

See [acceptance roadmap](docs/ROADMAP.md), [production guide](docs/PRODUCTION.md), [motion guide](docs/MOTION-PRODUCTION.md), [engine integration contract](docs/ENGINE-INTEGRATION.md) and [capability boundaries](docs/CAPABILITIES.md).

## Privacy, licensing and safety

Creative Lab is local-first. Generated projects are ignored by Git; keep private media, credentials, model weights and unreviewed vendor code out of the public repository. Use approved assets and record provenance, consent, attribution and commercial/redistribution rights. Code, models, fonts, artwork and brand marks can have different licensing terms. Inclusion in a registry is not license clearance. The repository does not currently declare an overall software license; do not assume redistribution rights for all its contents. No automatic publishing, paid generation or unreviewed installation.

## Contributing

Read [CREATIVE.md](CREATIVE.md) and the [integration contract](docs/ENGINE-INTEGRATION.md). Keep one canonical skill per capability, isolate optional dependencies, use explicit adapters and preserve existing outputs. Run the tests and provide real smoke-test evidence before marking an integration operational.

## V6 execution commands

See [execution guide](docs/EXECUTION.md). Use `python execution.py --help`, `python optional_engines.py --help`, `python setup_manager.py --help` and open `preview-studio/timeline.html`.

## V7 content intelligence and editing

See [content and editing guide](docs/CONTENT-EDITING.md) and [nine upstream skill pack references](integrations/skill-packs.json). Use `python content_tools.py --help`, `python video_tools.py --help`, `python social_tools.py --help` and open `preview-studio/feed-preview.html`. Added local hook diagnostics, estimated script timing, silence detection, SDR grading, audio mastering, frame contact sheets and SVG social card starters. Additional workflow skill instructions are not fully executable implementations. No third-party packs installed.
