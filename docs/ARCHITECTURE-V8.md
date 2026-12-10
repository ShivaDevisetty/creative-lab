# Creative Lab Studio V8 architecture

V8 runs one FastAPI server on `127.0.0.1:8765`. It serves the compiled React application, project media, the JSON API and Server-Sent Events from the same origin. The browser needs no network access after installation and build. The existing Python commands remain usable, including the V7 dashboard through `production.py preview --legacy`.

## Components

| Component | Responsibility |
| --- | --- |
| `studio-web/` | React and TypeScript UI, Vite build, Tailwind, shadcn-style Button and Dialog built on Radix, Lucide, Motion and Zustand |
| `studio_api.py` | Local sessions, catalog and engine discovery, project briefs, media, timeline manifests, job commands, technical validation and preferences |
| `studio_jobs.py` | SQLite-backed render queue, exclusive worker, process lifecycle and output publication |
| `studio.py`, `production.py`, `execution.py`, `motion.py`, `video_tools.py`, `social_tools.py` | Existing workspace formats, fixed production adapters and render implementations |
| `.local-runtime/studio-v8.sqlite3` | Project names, archived state, catalog selections, queue records, render inputs and Studio preferences |
| `projects/<slug>/` | Existing project folder, Markdown brief, source media, `timeline-v8.json`, production records and exports |

## Production flow

1. Create or open a workspace. Existing CLI project folders appear in the project list. Archiving hides a project from the active selector and preserves its files.
2. Edit the brief, save catalog selections and import media. Imports accept supported regular image, video and audio files up to 256 MiB. Use unique names containing letters, numbers, dots, underscores or hyphens.
3. Set the timeline dimensions, FPS, clip order and trims, audio gain and offsets, and caption timing. Open an existing JSON manifest as a draft, or save and download your edits. The source preview plays the selected clip. A final timeline render composites and encodes the actual video.
4. Start a fixed render operation. The worker snapshots render parameters, including a saved timeline, and validates the output name. A subprocess runs one registered operation. An output is staged before publication and existing exports are protected from overwrites.
5. Observe status over SSE. Timeline progress counts completed assembly stages. Motion progress counts generated frames and then reports an encoding phase. Operations without measurable intermediate events use an indeterminate indicator. Cancellation stops the renderer and its children. Retry creates a fresh queue record with the original parameters.
6. Preview or download successful exports. The Validate action checks file formats and media stream metadata through the existing production tools. Visual and license review remain separate.

The queue runs sequentially. Closing Studio during a render interrupts that job. Startup marks interrupted jobs failed and removes abandoned stage files where possible. CLI jobs retain their original JSON format and appear as read-only records in the V8 queue view for the active project.

## Local trust boundary

Studio binds to loopback and checks the request host, origin and browser fetch-site metadata. Opening the UI establishes an HttpOnly, SameSite session cookie. Mutation requests also require a Studio request header. Paths use validated workspace slugs and flat filenames, reject linked workspace paths and serve only approved project subdirectories. Uploaded files are checked against supported media signatures. Browser previews receive download and content security headers. There is no arbitrary path, shell, external provider or script execution endpoint.

This setup assumes a trusted local OS account. It has no multi-user authentication and should remain bound to loopback. Workspaces and the Studio database are local files and are ignored by Git.

## Availability and limits

- Installed executable paths are checked at runtime. FFmpeg needs H.264 support for video, a subtitle filter and fonts for burn-in, and either an SVG decoder or the bundled Node rasterizer for procedural motion exports. Missing tools or unsupported FFmpeg features surface as validation or renderer errors.
- Image Studio resizes existing media. Logo Studio produces the bundled geometric starter. Social Media Studio produces SVG cards. Motion Graphics renders bundled procedural styles. Catalog choices save project preferences. Fonts, icon sources, logo concepts, visual styles and optional engines require separate asset sourcing, review or implementation.
- Timeline editing supports sequential clips, audio overlays and caption burn-in. It has no realtime multitrack compositing, transitions or waveform editor.
- The browser exposes reviewed model and approval records already present in a project. Piper, whisper.cpp, Blender and optional generative engines require separate reviewed setup through the CLI. V8 has no automatic model installation, generative image or video orchestration, paid generation or publishing.
- Unsupported browser codecs can still be downloaded. Legacy SVG rasterization and delivery ZIP packaging remain available through their original CLI entry points.

## Verification

Run `python -m unittest discover -s tests -v` from the repository root with the V8 environment active. Build the frontend with `npm ci --prefix studio-web` and `npm run build --prefix studio-web`. Install a Playwright Chromium browser with `npm exec --prefix studio-web -- playwright install chromium`, then run `npm test --prefix studio-web`. The browser test creates a uniquely named local test project and renders synthetic media through FFmpeg. Set `STUDIO_PYTHON` to the V8 environment's Python executable if it is outside PATH. Set `STUDIO_EXISTING_SERVER=1` to test an already-running Studio. Set `STUDIO_BROWSER=chrome` to use an installed Google Chrome.
