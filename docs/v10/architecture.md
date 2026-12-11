# V10 architecture and data

The browser uses the existing React, TypeScript, Vite and Tailwind shell. FastAPI handles validated project JSON and media on loopback. The SQLite queue runs, cancels and publishes jobs. React Flow and WaveSurfer load when their views need them.

```mermaid
flowchart LR
  U[Browser and assistant CLI] --> A[FastAPI]
  A --> P[Project requirement and production plan]
  P --> Q[(SQLite render queue)]
  Q --> W[Local render worker]
  W --> F[Project exports]
  Q -->|Server-sent events| U
  F --> U
```

| Path | Contents |
| --- | --- |
| `projects/<slug>/production-v10.json` | Exact requirement, revisions, engine choices, plan and timed annotations |
| `projects/<slug>/analysis-v10/` | Reference measurements keyed by content hash and analysis version |
| `projects/<slug>/STYLE.md` | Editor-approved style guidance |
| `projects/<slug>/timeline-v8.json` | Compatible editable timeline with optional overlays, speed, fade, clip audio, framing and caption animation |
| `projects/<slug>/production/timeline-before-v10-*.json` | Archives created before loading a variant over a saved timeline |
| `projects/<slug>/exports/` | Generated preview, final and reference artifacts |
| `.local-runtime/studio-v8.sqlite3` | Existing project metadata, preferences and queue, including job snapshots |
| `.local-runtime/ollama-settings.json` | Saved local model defaults and inference profiles |
| `.local-runtime/inference-device.sqlite3` | Studio GPU coordination and recent inference metrics |

`studio_orchestrator.py` uses validated local model suggestions to interpret supported intent and framing. Deterministic capability rules enforce execution eligibility and provide a fallback. `studio_production_api.py` validates revisions, asset names, source identities and compatibility. A queued job stores an immutable snapshot with selected engines and any final approval. The worker checks size and modification time for snapshotted inputs. The source measurement cache uses a content digest.

`studio_production_media.py` prepares typed artifacts. FFmpeg renders the timeline and timed overlays, subtitles, fades and source audio. resvg draws graphics. Procedural intros exchange rendered local files. The worker reports real frames or stage progress. The final render uses the full timeline and target dimensions even if its preview shows a limited range.

Local middleware checks Host, Origin and browser session. File access is project scoped. There is no shell, model download or publishing endpoint. Optional providers are opt-in and loopback only. Review actual model licenses and readiness before enabling them.

[Security controls](../v9/security.md) · [Verification](verification.md) · [Requirement status](status.md)
