# Production runtime

Python 3.10+, standard library for core. FFmpeg/ffprobe and Inkscape are optional local binaries. No automatic installations or network downloads. Workspaces must be created with studio.py new. Use production.py adapters to see executable operations, not the full candidate catalog.

Example:
```
python studio.py new demo
python production.py asset demo input.png reference.png
python production.py submit demo image-resize reference.png resized.png --width 1080 --height 1920
python production.py work demo
python production.py jobs demo
python production.py preview
```
Asset import accepts an explicit local file. Jobs run sequentially; a crash leaves running jobs visible; recover resets them to pending after confirming no worker is running. Exports are immutable per filename; choose a new name for revisions. Cache reuse is limited to successful jobs with matching input digest and parameters whose output still matches its recorded digest. Job metadata is local and ignored by Git. Technical checks do not replace visual review.

Adapters: FFmpeg image resizing (fit + pad), video conversion (fit + pad), trimming, GIF and audio extraction; Inkscape SVG-to-PNG. Model records and approval records are metadata, not model installers. For ComfyUI, Blender, Motion Canvas, and other candidates use their upstream reviewed setup and a dedicated adapter; no universal arbitrary command runner. Hardware discovery reports PATH and NVIDIA query only. Dependency setup is manual and isolated by design.

Local preview is read-only, loopback-bound, and exposes job status and media selected from local disk. No editing timeline implemented; timeline manifests are planning data. MCP stdio offers read-only discovery and job status, not shell execution. Browser assistants cannot automatically access local files or MCP without supported connection.

Workflow manifests can contain ordered jobs; use batch to enqueue a series. No graph-based AI planner, automatic model selection, GPU scheduler, commercial license determination or actual model inference is claimed. CI tests core behavior; real media tools require local smoke tests. See ROADMAP.md for remaining acceptance criteria.
