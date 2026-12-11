# Auto Video Editor

Auto Video Editor turns raw talking-head footage into an edited, captioned MP4. It transcribes the speech locally, suggests the cuts with evidence, and lets you review every cut before you render. Nothing is uploaded, and the final export needs your explicit approval.

![Auto Video Editor plan review with a detected retake](v10.1/screenshots/auto-editor-plan.png)

## Workflow

1. Open a project. In **Asset Library**, import the footage. Then open **Studios → Auto Video Editor**.
2. Choose the footage, a pacing preset (natural, balanced, tight or fast), the output size (1080 × 1920, 1920 × 1080 or 1080 × 1080), fill or fit framing, and any extra rotation. Rotation metadata from phones is applied automatically.
3. Choose **Analyze footage**. The job extracts the audio, measures silence with FFmpeg and transcribes each word with Faster Whisper. Word edges are then snapped to the measured silence.
4. Review the plan. Each suggestion shows its rule and evidence:
   - **Retake**: a restarted or repeated sentence. The earlier take is removed and the later one kept, and the evidence shows both texts with timestamps.
   - **Stutter**: an immediately repeated word or phrase.
   - **Filler**: *um*, *uh* and similar words.
   - **Unheard**: a transcribed word that lies entirely inside measured silence.
   - **Pause**: long gaps are shortened to the pause you keep.

   Untick any suggestion to keep that part. Add a protected range for a deliberate pause or silent shot. Manual cuts are stored in the edit document (`manual_cuts`) and can also be made in Video Editor. The plan refuses to send a timeline that would clip a spoken word.
5. Set the captions: word by word with the spoken word highlighted, phrases, or off. You can also set the font, size, colours, position and margin.
6. Choose **Save edit**, then **Render 8-second preview**. **Open in Video Editor** sends the timeline for manual changes, and SRT/VTT export works there.
7. Tick **I reviewed this plan and approve the final export**, then choose **Export final MP4**. A later change to the edit clears the approval.

Every saved edit becomes a new revision, and the previous one is archived in the project state. Before the editor replaces an existing Video Editor timeline, it archives a copy.

## Install the local engines

The engines run in isolated environments under `.local-runtime/engines`, which is outside Git. Each one is pinned to a reviewed version.

```powershell
.\.venv\Scripts\python.exe setup_manager.py install-faster-whisper --cuda   # omit --cuda for CPU only
.\.venv\Scripts\python.exe setup_manager.py whisper-model --approve-as "Your Name"
.\.venv\Scripts\python.exe setup_manager.py install-yt-dlp
.\.venv\Scripts\python.exe setup_manager.py install-hyperframes
.\.venv\Scripts\python.exe setup_manager.py engines
.\.venv\Scripts\python.exe studio_doctor.py --providers
```

The `whisper-model` command downloads the pinned model revision. It writes the approval record only after a named reviewer accepts the licence. Without that record, Studio refuses to transcribe. The installers install wheels only (`--only-binary=:all:`) and npm packages with `--ignore-scripts`, all from the committed lock files.

| Engine | Version | Licence | Use |
| --- | --- | --- | --- |
| Faster Whisper + CTranslate2 | 1.2.1 + 4.9.2 | MIT | Word-level transcription |
| `Systran/faster-whisper-small` | revision `536b066` | MIT | Speech model, 464 MB |
| NVIDIA cuBLAS / cuDNN wheels (optional) | 12.9 / 9.29 | NVIDIA licence | GPU transcription |
| yt-dlp | 2026.12.6 | Unlicense | Authorized reference download |
| HyperFrames | 0.10.35 | Apache-2.0 | HTML motion graphics rendering (used in a later slice) |

Studio fixes a stale Windows process `PATH` itself, so it finds FFmpeg and Node.js even when they were installed after the terminal opened.

## Reference downloads

`POST /api/projects/{slug}/references/acquire` downloads a reference video only when you state your rights basis and confirm the platform terms. The rights basis is one of: own, licensed, Creative Commons, public domain or permission. The guard enforces the following:

- HTTPS only, with no credentials in the URL.
- The host must resolve only to public addresses.
- yt-dlp runs with `--ignore-config --no-playlist --no-cookies`.
- Downloads are capped at 512 MB, 15 minutes and 1080p.

There is no login, cookie import, DRM or paywall support. Every download writes a `.provenance.json` record with the URL, the rights basis, your note, the reported licence, the file hash and the tool version.

## HyperFrames safety

HyperFrames renders HTML with headless system Chrome:

- Telemetry and update checks are turned off.
- Every composition must carry the Studio content-security policy, which blocks network requests.
- Rendering uses `--refuse-outside-files --strict`.
- GSAP and CDN fonts are not used. Animations use CSS or Web Animations, with `data-no-timeline`.

The upstream agent skills are copied into `.agents/skills` without their scripts.

## Privacy

Use synthetic or licensed fixtures for development and CI. Use personal footage only for local acceptance testing that you authorize. Footage, references, transcripts, analyses, screenshots of private media and renders stay in the project folder and `.local-runtime`, which are both outside Git. The CI artifact patterns in `.github/workflows/tests.yml` upload only screenshots, probes and named media made from the synthetic browser fixtures. No analysis or transcript JSON is uploaded, and the GPU acceptance evidence stays in `.local-runtime/evidence`. The screenshots in this guide show a synthetic test card and voice.

## Measured results

These results come from the Windows machine with an RTX 4050 Laptop GPU (6 GB), on a 32.6-second synthetic fixture: a System.Speech voice over a test card, with an intentional restarted sentence.

| Check | Target | Result |
| --- | --- | --- |
| Word error rate | ≤ 10% | 1.6% (one inserted word) |
| Word starts within 150 ms | ≥ 95% | 96.7% (maximum 160 ms) |
| Retake detected with evidence | required | Earlier take removed, later take kept, timestamps and text shown |
| Clipped words | none | none; the final render transcribed again matched the kept script with 0% WER |
| Final captions within 150 ms | ≥ 95% | 100% of 53 boundaries |
| Output | 1080 × 1920 H.264/AAC | 1080 × 1920 H.264/AAC, 21.5 s video and audio, no decode errors |
| Final export before approval | refused | refused |
| Transcription time | — | GPU float16 3.4 s, CPU int8 7.9 s; peak VRAM 795 MB |
| Final render time | — | 17.8 s |

HyperFrames rendered a 2-second 1080 × 1920 alpha WebM in 22.9 s with two workers, at about 4.5 captured frames per second per worker. yt-dlp downloaded a public-domain Wikimedia Commons video (71.6 s, 3.2 MB) in 2.0 s, and the provenance record was written.

Reproduce the browser workflow with `npm.cmd test --prefix studio-web -- auto-editor`. Run the full local acceptance with `.\.venv\Scripts\python.exe tests\acceptance_auto_editor.py`.

## Limitations

- Acceptance so far uses a synthetic voice. Human-recorded speech, accents and noisy rooms have not yet been measured.
- Mistake detection is rule-based. It covers restarts, repeats, fillers and unheard words, not factual or semantic mistakes.
- The requirement note is stored with the edit but not interpreted. Pacing presets stand in for personal style profiles, which come in the next slice.
- Motion graphics, B-roll, zooms, sound effects and hook rewriting are not implemented yet. See the [capability ledger](v10.1/status.md#auto-video-editor) and the [plan](v10.1/auto-editor-plan.md).
