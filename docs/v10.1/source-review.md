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

## Motlab (P16), reviewed 12 December 2026

[staryone/motlab](https://github.com/staryone/motlab) at `bb640f5`, package `@motlab/cli` 1.0.0:

- **Licence:** MIT or Apache-2.0. Scene transitions come from gl-transitions (MIT).
- **Runtime:** Node 24 or newer (this machine has 26.9), a Chromium browser and FFmpeg. One npm dependency, `mediabunny`. Frames are encoded with WebCodecs inside headless Chrome.
- **Formats:** H.264 or HEVC MP4 at 720p to 4K, and ProRes 4444 with alpha for overlays.

**Decision: not adopted. No adapter is built.** Two reasons:

1. **Generated code.** Every Motlab scene is JavaScript that the agent writes (a `renderAt(t)` canvas function), and its skills run Python scripts. Running model-written code is outside Studio's rule that AI output never executes. Studio's motion components are its own templates with escaped text and no scripts.
2. **A verified engine already meets the need.** HyperFrames renders Studio-authored compositions with alpha, under a required content-security policy, strict outside-file refusal and isolated Chrome, and it is measured for determinism, seeking, preview/export agreement and cancellation (S07). The brief says not to install a competing engine where one verified engine satisfies the requirement.

Motlab's speed advantage (2 to 4 times HyperFrames on its own GPU benchmark) does not change this. Revisit Motlab if a requirement appears that HyperFrames cannot meet, and only with Studio-authored scenes rendered inside the same policy and isolation checks (`tests/acceptance_hyperframes.py`).

## Signed-in analytics (D08), reviewed 12 December 2026

Story Audit stays local-first: you import a CSV or JSON export that you are authorized to use. Signed-in analytics is **not enabled**, because each platform needs credentials and approvals that only the account owner can create:

- **YouTube Analytics API:** a Google Cloud project with an OAuth client, the channel owner's consent to the read-only analytics scope, and compliance with the YouTube API Services Terms and Developer Policies, including their limits on storing and displaying API data.
- **Instagram insights (Graph API):** a professional (Business or Creator) account, a Meta app, and app review for the insights permissions.
- **TikTok Display API:** a registered TikTok developer app with review. Metrics cover only the authorizing user's own videos.

Creating these apps, accepting their terms and storing tokens are actions for the account owner, so they are outside this build's approved scope. Without them, no connector can be run or verified. A future connector should be opt-in per platform, keep tokens in the OS credential store and never in the project or Git, request read-only scopes, and write the same local import format that Story Audit already compares.

## Conditionally approved models (§1), reviewed 12 December 2026

The brief approves these on condition that source, revision, checksum, code, weight and transitive licences, commercial use, download size and fit on an RTX 4050 (6 GB) with 16 GB of RAM are verified first. Nothing below was downloaded. Each item is held for the reason given, which is your decision to make.

| Model | Source checked | Code and weights | What blocks approval | Size and fit |
|---|---|---|---|---|
| Real-ESRGAN (restoration and upscaling, S06, P30) | `xinntao/Real-ESRGAN` release v0.2.5.0 (24 April 2022); portable `realesrgan-ncnn-vulkan-20220424-windows.zip`, no published digest | BSD-3-Clause for code and released weights | The weights are trained on DF2K and OST (docs/Training.md). DIV2K's terms say: "this dataset is made available for academic research purpose only … the copyright belongs to the original owners." Whether the weights may be used commercially is therefore uncertain: a restricted dependency. | 45 MB; the ncnn Vulkan build needs no PyTorch and runs on the RTX 4050 |
| Practical-RIFE (frame interpolation, S06, P30) | `hzwer/Practical-RIFE`; weights v4.x linked from Google Drive and Baidu only | MIT; the README says the linked models are "under the same MIT license" | The weight hosting has no pinned revision or published checksum, so it is an unverified model source. The training-data terms (Vimeo-90K) could not be read from their page. The verifiable alternative, `nihui/rife-ncnn-vulkan` release 20221029 (MIT, models up to RIFE 4.6), is a single 431 MB archive of every model. | PyTorch route: about 2.5 GB with CUDA wheels; ncnn route: 431 MB |
| SadTalker (talking head, P29, E07) | `OpenTalker/SadTalker` at cd4c0465ae0b | README: "updated to Apache 2.0 … removed the non-commercial restriction"; GitHub cannot detect a single licence | It animates a real person's identity, which needs that person's consent. Its GFPGAN and facexlib enhancer weights each need their own licence review. | PyTorch with CUDA (about 2.5 GB) plus checkpoints |
| MuseTalk (lip sync, P29, E07) | `TMElyralab/MuseTalk` at c7513c27150a | MIT code | Trained on HDTF (YouTube-sourced research footage) and a private dataset. It also needs sd-vae-ft-mse, whisper-tiny and DWPose weights, each with its own licence. It animates a real person's identity, which needs consent. | PyTorch with CUDA plus several GB of weights |
| Local image generation (P29) | Not chosen | SDXL and SD 1.5 weights use OpenRAIL licences with use restrictions; FLUX.1-schnell is Apache-2.0 | Every candidate is a substantial download (4–23 GB), and FLUX.1 needs quantization to fit in 6 GB. Which model, if any, is your choice. | 4–23 GB |

LivePortrait, LatentSync and Chatterbox stay pending as the brief requires.
