# V9 capability inventory

| Surface | Implemented path | Boundary |
| --- | --- | --- |
| Image and Logo Studio | Editable SVG text, shape and image layers, rotation, positioning, opacity, dimensions, grid, undo/redo, optional autosave, SVG and raster export | Shared graphic document per project. No advanced raster painting, layer groups or brand font embedding |
| Video Editor | Sequential clips, stills, trim, split, duplicate, reorder, clip preview, playhead, captions, audio tracks, frame-range rendering and SRT/VTT import and export | No general-purpose multitrack compositing, transitions or face tracking |
| Audio Studio | Measured waveform and peak, trim/gain, existing mastering, audio extraction, seeded cue synthesis and inferred-engine availability | Local speech model execution needs approved installed tools and models. No word-timing or speaker diarization claim |
| Motion Graphics | Existing deterministic SVG/procedural motion styles, browser previews and FFmpeg rendering | Generated page code and third-party rendering code require separate review and isolation |
| Storyboards | Measured cut-candidate report, editable shots, notes, durations, optional image and SVG export | Pixel-difference detection does not identify content, speakers, camera motion or provenance |
| 3D Studio | Built-in interactive cube with camera rotation, zoom, material color and lighting | No mesh importer, arbitrary geometry or 3D export |
| Data Visualization | Editable bar, line and donut data plus SVG/PNG export | Existing procedural motion covers a separate animated chart preset |
| AI Workflows | Allowlisted ordered DAGs, reference analysis, waveform extraction, local text adapter and result reading | Real model execution depends on local runtime. No autonomous tool calls |
| Asset Library | Existing upload progress and preview. Technical metadata, hash, bounded duplicate scan, saved-document usage and use-export-as-asset | Duplicate inspection is bounded and does not silently delete copies |
| Export and delivery | Real queue output, verified format checks and bounded editable-source ZIP | ZIP technical validation checks the directory. Visual and rights review remain separate |
| Readiness | Machine-readable CLI and portal inventory | GPU detection is measured separately from model compatibility |
| Assistant handoff | Claude, Codex and Gemini share CLI, agent contracts, manifests and project records | Optional MCP depends on client configuration. Web assistants use file handoff |

Installed and tested evidence is in [verification](verification.md). Optional adapter details and unverified model families are in [providers](providers.md). Candidate disposition is in [integration decisions](integration-decisions.md).
