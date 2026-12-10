# Creative Lab Studio V9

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

Open [Studio](http://127.0.0.1:8765/). Stop the Studio process with `Ctrl+C`. On macOS and Linux, use `.venv/bin/python` and `npm`. The existing V8 project files and queue database open in V9. Start without any AI providers. Run `python studio_doctor.py --providers` from the virtual environment to check dependencies and configured local services.

## Produce and export

1. Create a project and enter the brief in **Creative Workspace**.
2. Import media in **Asset Library**. Review and record project selections in the catalog views.
3. In **Video Editor**, trim, split and sequence clips, add audio or subtitle tracks, and render selected frames or the full timeline. Use **Image Studio** or **Logo Studio** for editable layered graphics, **Storyboards** for cut analysis and shot planning, **Audio Studio** for measured waveforms and seeded sound cues, and **Data Visualization** for editable charts.
4. Run a render. **Render Queue** shows recorded phases, timing, errors, cancellation and retry.
5. Preview, validate and download results from **Exports**. Technical validation checks formats and streams. Visual and rights review are separate.

The capability inventory lists verified operations and current limits. Optional text and image generation, speech and Blender each require reviewed local configuration. [Capabilities](docs/CAPABILITIES.md) · [Local providers and model compatibility](docs/v9/providers.md)

## CLI and assistants

```text
python studio_doctor.py --providers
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

- [Architecture](docs/v9/architecture.md)
- [Development tools and skill setup](docs/DEVELOPMENT.md)
- [V9 browser and render verification](docs/v9/verification.md)
- [Performance evidence](docs/v9/performance.md)
- [Security and local data](docs/v9/security.md)
- [Licenses and integration decisions](docs/v9/licenses.md)
- [Roadmap](docs/ROADMAP.md)

Keep projects, credentials, private media, runtime files and model weights out of Git. Verify asset rights before publishing.
