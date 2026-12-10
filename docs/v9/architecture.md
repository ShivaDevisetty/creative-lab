# Creative Lab V9 architecture

Studio serves the compiled browser, local files and render events from `127.0.0.1:8765`. The media engine and API share the existing project folders and SQLite queue. The existing V8.1 project database remains the default. The Windows verification made an ignored SQLite backup before restarting the listener.

```mermaid
flowchart LR
  UI[React editors] --> API[FastAPI loopback]
  API --> D[Versioned project documents]
  API --> DB[(SQLite)]
  DB --> Q[Single render worker]
  Q --> FF[FFmpeg and SVG]
  Q --> A[Optional loopback adapters]
  FF --> X[Staged project exports]
  A --> X
  Q --> API
  API --> UI
```

| Boundary | Implementation |
| --- | --- |
| Editable documents | `graphic-v9.json`, `storyboard-v9.json`, `chart-v9.json`, `workflow-v9.json`, `cues-v9.json`, versioned compatible `timeline-v8.json` |
| Local preferences and style | Existing SQLite preferences for appearance, navigation, editor layout, notifications and active project. Project `STYLE.md`, bounded revisions and project-only editing bundle records |
| Render queue | SQLite stores validated immutable render inputs and status. Worker subprocesses own scratch directories and publish their outputs exclusively |
| Timeline | FFmpeg prepares sequential video, overlays timed captions and mixes audio. Range previews trim the final filtered streams using frame and sample indices |
| Native tools | Python, FFmpeg, ffprobe, existing motion render and Resvg. Browsers play media and edit declarative documents |
| AI | Independent local services behind literal loopback endpoints. Provider discovery precedes opt-in execution |
| Assistants | Shared files and local commands for Claude Code, Codex and Gemini CLI. Optional MCP stdio exposes approved commands. Web assistants use explicit file handoff |

Workflows execute a bounded DAG of reference analysis, waveform measurement and optional text generation. Edges order jobs. A prior output cannot become an instruction, subprocess argument or remote URL. Model replies remain text in the result document.

Graphic Studio uses constrained SVG primitives. Embedded images are existing project media with caps on size and count. Stored styles are data and do not become agent instructions automatically. Existing agent instructions and development skills remain separate from runtime dependencies.

The expanded preferences preserve the fields supplied by earlier clients. The shell serves local branding assets and loads editor and settings components on demand. See the [workspace guide](workspace.md).

See [provider configuration](providers.md), [security](security.md), [capabilities](capabilities.md) and [testing](verification.md).
