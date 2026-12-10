# Creative Lab Studio V8 architecture

See the [V9 architecture](v9/architecture.md) for the current application. The notes below cover the V8 baseline.

Studio serves its compiled browser app, project media, API and SSE stream from `127.0.0.1:8765`. The browser and legacy CLI use the same project directories.

```mermaid
flowchart LR
    UI[React Studio] --> API[FastAPI]
    API --> Project[Project folders]
    API --> DB[(SQLite)]
    DB --> Worker[Single render worker]
    Worker --> Adapters[Fixed Python adapters]
    Adapters --> Media[FFmpeg and SVG renderers]
    Media --> Stage[Staged output]
    Stage --> Project
    Worker --> SSE[Job state stream]
    SSE --> UI
```

| Component | Responsibility |
| --- | --- |
| `studio-web/src/main.tsx` and `data.ts` | Navigation, project context, view-specific requests, preferences and subscriptions |
| `studio-web/src/editors.tsx` and `media.tsx` | Lazy-loaded composition, playback, uploads and exports |
| `studio_api.py` | Local session, project data and assets, capability detection and SSE |
| `studio_jobs.py` | SQLite job state, worker lifecycle, scratch data, output publication and recovery |
| `studio.py`, `production.py`, `execution.py`, `motion.py`, `video_tools.py`, `social_tools.py` | Existing workspace formats and render implementations |
| `optional_engines.py` and `setup_manager.py` | Reviewed optional CLI engines and configuration |
| `.local-runtime/studio-v8.sqlite3` | Local preferences, catalog selections, job specifications and timings |
| `projects/<slug>/` | Brief, source media, manifests, records and exports |

## Production flow

Project selection scopes edits, assets and exports. The worker receives a validated render specification with a manifest snapshot. Asset removal and submission use the same lock for checking input availability. The renderer publishes a staged export after successful completion. An active job reserves its output name.

A queue update advances a revision and causes SSE clients to receive a fresh snapshot. Idle clients receive keepalives without rereading the queue. Render phases with measurable units show completed clips or frames. Rasterization and encoding use an indeterminate indicator when no completion fraction is available. Job status includes recorded wait and execution times. Retries use the original render parameters.

Catalog and full engine checks load when needed. Production views use a lightweight operation endpoint. Studio caches catalog responses for the server lifetime. **Check again** in Engine Manager refreshes installed paths. File and job views initially show bounded lists with filters and controls to reveal more entries.

The source-only Graphify run mapped 17 files and confirmed the path from views through the FastAPI layer, SQLite queue, adapters and published exports. See [development tooling](DEVELOPMENT.md), [performance evidence](PERFORMANCE-V81.md), [capabilities](CAPABILITIES.md) and [security](SECURITY.md). CLI job records keep their JSON format. The older dashboard remains available through `production.py preview --legacy`.
