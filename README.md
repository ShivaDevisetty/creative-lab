# Creative Lab Studio V8.1

Creative Lab is a local-first workspace for creative briefs, media assets, video composition, audio processing, procedural graphics and exports. The browser and Python CLI share project directories and production engines. Codex, Claude Code and Gemini CLI can use the same creative instructions and project files.

## Start Studio

Install Python 3.11+, Node.js 22.12+, and FFmpeg with ffprobe. Use an FFmpeg build with H.264 and subtitle support. From PowerShell in the repository, run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-v8.txt
npm.cmd ci --prefix studio-web
npm.cmd run build --prefix studio-web
.\.venv\Scripts\python.exe studio_api.py
```

Open [Studio](http://127.0.0.1:8765/). Stop any previous preview process on that port before starting V8.1. On macOS and Linux, use `.venv/bin/python` and `npm`.

## Produce and export

1. Create a project and enter the brief in **Creative Workspace**.
2. Import media in **Asset Library**. Review and record project selections in the catalog views.
3. In **Video Editor**, trim and sequence clips, add audio and captions, preview a clip, and save or open a timeline manifest. Use the other production views for resizing images, geometric logos, motion prototypes, audio processing and SVG social cards.
4. Run a render. **Render Queue** shows recorded phases, timing, errors, cancellation and retry.
5. Preview, validate and download results from **Exports**. Technical validation checks formats and streams. Visual and rights review are separate.

The [capability inventory](docs/CAPABILITIES.md) explains supported browser operations and optional CLI engines. Optional speech, Blender and generative model workflows require reviewed local configuration.

## CLI and assistants

```text
python studio.py doctor
python studio.py new example
python studio.py plan example video-production instagram-reel
python production.py adapters
python execution.py --help
python engine_manager.py route video-production
```

Use `python production.py preview --legacy` for the older read-only dashboard. To work with an assistant, open the repository as its workspace and describe the output you want. Follow [CREATIVE.md](CREATIVE.md) and consult the [creative registry](registry.json).

## Verify

```text
python -m unittest discover -s tests -v
npm run lint --prefix studio-web
npm run build --prefix studio-web
npm exec --prefix studio-web -- playwright install chromium
npm test --prefix studio-web
```

Run Python from the Studio virtual environment. Playwright starts Studio when port 8765 is free and uses a uniquely named project with synthetic media. Set `STUDIO_EXISTING_SERVER=1` to reuse a running Studio and `STUDIO_BROWSER=chrome` to use installed Chrome. Screenshots are saved to `studio-web/test-results/` and CI uploads them as an artifact.

- [Architecture](docs/ARCHITECTURE-V8.md)
- [Development tools and skill setup](docs/DEVELOPMENT.md)
- [Performance evidence](docs/PERFORMANCE-V81.md)
- [Security and local data](docs/SECURITY.md)
- [Roadmap](docs/ROADMAP.md)

Keep projects, credentials, private media, runtime files and model weights out of Git. Verify asset rights before publishing.
