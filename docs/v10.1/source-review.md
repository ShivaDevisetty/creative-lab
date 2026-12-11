# V10.1 source review

The build uses original project code. The companion PDFs, prompt archive and private URLs remain outside the repository.

| Source | Review and application |
| --- | --- |
| Illustrated 2D film guide, 17 pages | Reviewed the text and rendered pages. Used the story-to-plates workflow, separated references, continuity, and twelve camera techniques to scope film planning. Perspective changes and actor motion require supplied footage, additional illustrations or a verified engine. |
| Talking-head motion guide, 15 pages | Reviewed the text and rendered pages. Used keying, despill, sound measurements and separate editable source as implementation requirements. Scene building, word-timed effects and presenter generation remain open. |
| Story Audit guide, one page | Reviewed its text and rendered page. Implemented authorized local data import and comparison with transcript evidence. The linked Notion content was unavailable to the browser. Authenticated services remain optional. |
| Animation skill archive | Reviewed the three text entries. Used the prompt-only handoff boundary as an acceptance requirement. The repository contains independently written CLI and skill instructions. |

The HyperFrames public project and license were reviewed as a candidate. Studio uses its existing local FFmpeg worker for plate motion, alpha checks and compositing. An authored composition runtime still requires a pinned compatibility review, deterministic seek/capture and process isolation. [HyperFrames source](https://github.com/heygen-com/hyperframes) · [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html)

No new production dependencies, optional engine binaries, model weights or third-party visual assets are part of the release. See [third-party licensing](../v9/licenses.md) and the [provider guide](../v9/providers.md).
