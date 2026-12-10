# Creative Lab

Local-first creative production framework for any brand or project. Claude Code, Codex and Gemini CLI share instructions; browser ChatGPT, Claude and Gemini can use the same files when accessible but cannot assume local shell access.

## Start (Python 3.10+, optional FFmpeg/ffprobe on PATH)
```sh
python studio.py doctor
python studio.py skills
python studio.py new nova
python studio.py plan nova reels-production instagram-reel
python studio.py logo nova "NOVA"
python studio.py render nova instagram-reel --seconds 3
python studio.py validate nova
python studio.py package nova
python -m unittest discover -s tests
```
Open the repository in your coding agent and say: "Create a 15-second Instagram reel for my brand using Creative Lab. Read CREATIVE.md, prepare the storyboard and render a preview." The CLI demo renderer creates a moving geometric composition, not AI-generated footage. Agents can author custom SVG or use approved external engines for richer work. See docs/CAPABILITIES.md.

Generated projects are private local workspaces (ignored by Git). Platform sizes are design defaults, not verified upload requirements. No publishing, paid services or model downloads are automatic.

## Optional engine catalog
Run `python engine_manager.py list`, `python engine_manager.py route reels-production`, `python engine_manager.py doctor`. See [catalog](docs/ENGINE-CATALOG.md) and [integration contract](docs/ENGINE-INTEGRATION.md). No automatic installs.

## Production runtime (v0.3)
See [production guide](docs/PRODUCTION.md). Run `python production.py --help`, `python production.py adapters`, `python production.py doctor`, and `python production.py preview`. Optional MCP server: install the reviewed MCP SDK in an isolated environment, then `python mcp_server.py`. Engine adapters and model integrations require local verification.

## Design resources
Explore [resource library](resources/README.md), `python resource_manager.py list`, `python resource_manager.py fonts`, `python resource_manager.py styles`, `python resource_manager.py logos`. Open preview-studio/styles.html directly in a browser for the palette gallery.

## Motion production
See [motion guide](docs/MOTION-PRODUCTION.md). Run `python motion.py styles` and create a preview in an existing project. See integrations/registry.json for optional providers and prompt-library/ for reference sources.
