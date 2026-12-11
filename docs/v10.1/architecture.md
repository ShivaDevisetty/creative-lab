# V10.1 architecture

The Studio keeps the V8/V9 project and queue contracts. The frontend lazy-loads Animated Short Film, Finishing Studio and Story Audit when opened. The surfaces use the existing authenticated FastAPI client, server-sent job updates, appearance preferences and asset list.

| Resource | Project scope |
| --- | --- |
| `GET /api/v101/cameras` | Preset IDs, descriptions and implemented plate movement |
| `/api/projects/{slug}/film-v101` | Film document, draft action, saved revisions, ordered prompt packages and render approval |
| `/api/projects/{slug}/finishing-v101/{key,composite,camera,levels}` | Trusted FFmpeg operations on the active project's imported assets |
| `/api/projects/{slug}/story-audit-v101` | Validated local analytics, historical audits and append-only script edits within an audit |
| `film-v101.json`, `story-audit-v101.json` | Current project documents |
| `production/{film-v101,audit-v101}-{revision}.json` | Prior saved film and audit revisions |

Film writes require the last seen revision. Reference and render approval bind project media to SHA-256 digests. The queue verifies saved footage again before starting a job. Film assembly translates approved shots into the existing timeline renderer without overwriting the project's editable Video Editor timeline. New render outputs are published through the existing queue. The Windows project writer retries short-lived file sharing errors for atomic JSON replacement.

Finishing uses fixed FFmpeg operations and validated numeric controls. Inputs come from the current project's source directory. The shared media reader limits protocols, format demuxers and stream counts. Keying limits decoded canvas size and clip duration, and tests alpha samples by decoding the encoded artifact. Composite intermediates are removed when the job ends. Repeating an identical finishing request with unchanged source hashes can reuse an existing output. Studio shows an indeterminate progress bar for operations with no measured fraction. [FFmpeg format options](https://ffmpeg.org/ffmpeg-formats.html)

The analytics importer bounds the input size and row count. Scores use the supplied fields and keep unavailable denominators separate. Optional model work uses the existing user-enabled Ollama channel. Project routes enforce loopback origin, browser session and write header requirements. These remain single-user local interfaces.

See [V10 architecture](../v10/architecture.md), [provider setup and licenses](../v9/providers.md) and the [V10.1 capability ledger](status.md).
