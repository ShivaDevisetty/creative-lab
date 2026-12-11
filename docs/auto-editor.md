# Auto Video Editor Preview

Auto Video Editor turns raw talking-head footage into an edited, captioned MP4. It transcribes speech locally, suggests cuts with evidence, and lets you review every cut before you render. Nothing is uploaded, and the final export needs your explicit approval.

This is a **preview**, not a fully autonomous editor. You choose the emphasized words, the subject point and the approvals, and some planned capabilities are still open (see [Limitations](#limitations)).

> **Verification scope.** All results on this page come from **synthetic fixtures**: Windows System.Speech voices over generated test cards, with a known script and known word timings. **Real talking-head footage has not yet been tested.** Accuracy on human speech, accents, noisy rooms, real faces and real edited references is still pending.

![Auto Video Editor plan review with a detected retake](v10.1/screenshots/auto-editor-plan.png)

## Workflow

1. Open a project. In **Asset Library**, import the footage. Then open **Studios → Auto Video Editor**.
2. Choose the footage, a pacing preset (natural, balanced, tight or fast) or one of your [personal styles](#personal-editing-styles), the output size (1080 × 1920, 1920 × 1080 or 1080 × 1080), fill or fit framing, and any extra rotation. Rotation metadata from phones is applied automatically.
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

## Personal editing styles

A personal style captures how your edited videos feel, and you can reuse it in any project. Styles are stored in `.local-runtime/auto-styles`, outside Git.

1. Import two or more reference videos that you own or may use into a project. In **6. Personal editing styles**, tick them and choose your right to use them.
2. Choose **Measure references**. FFmpeg measures:
   - visual cuts per minute and mean shot length, from the frame difference at 2 fps over the first 120 s;
   - the pauses left between phrases, using `silencedetect` at −35 dB for 0.1 s;
   - mean luma, saturation and contrast spread, from `signalstats`.

   With **Add local vision model notes**, Gemma 3 4B describes one frame per reference and says where any on-screen text sits. These notes are labelled inferred and shown separately from the measurements.
3. Name the style and choose **Create style from measurements**. The rules are written into the style guide:
   - The pause left after a cut is the references' median pause (0.05–0.6 s).
   - The cut threshold is twice that value plus 0.15 s (0.3–1.5 s).
   - The caption position is the most common position the model inferred.
   - The colour target is the mean of the references.
4. In **Editing style**, choose the style for any project's footage. Studio measures the footage colour, then stores an FFmpeg `eq` grade that moves it toward the style's target. Applying a style creates a new edit revision and clears any approval. **Remove colour grade** keeps the pacing and captions without the grade.
5. After you approve an edit, **Save feedback to style** stores your changed settings as a new style revision, with your note and a list of every changed value. This only happens when you choose it.

Every change makes a new revision and archives the previous one. **Version history** lists the reasons, and **Roll back** restores an older revision as a new one. **Download guide** saves the style as Markdown with name and description front matter. You can use it as a reusable editing skill or share it with an assistant.

![Personal style measured from references, with its guide and version history](v10.1/screenshots/auto-styles.png)

## Motion and sound

Motion is driven by the words you choose. Select words in the transcript to emphasize them, then set the options in **4. Motion and sound**:

- **Keyword zooms** push in up to 1.3× on a subject point you set (across and down, as a percentage). Each zoom ramps in and out over 0.25 s, and zooms are at least the gap you choose apart (3 s by default). Frames outside a zoom are untouched.
- **Animated keyword cards** pop the word in a highlight card for 1.2 s. There are at most six, placed opposite the captions and after the opening heading.
- **Opening heading** builds in word by word. **Use opening sentence** copies the speaker's first sentence. **Suggest with local model** asks Qwen for a hook and rejects it if any content word or number does not appear in the transcript. Words you type yourself that are not in the transcript are listed, so you can check that you can support them.
- **Sound cues** place a whoosh on each zoom, a pop on each card and an impact on the heading, at most 12, each with its reason.
- **Master loudness** normalizes the final mix to −14 LUFS with a −1.5 dBTP ceiling.

**Why each effect is placed** lists every event with its output and source times. **Render motion graphics** renders the cards and heading with HyperFrames as transparent WebM, plus the cue WAVs, into the project's assets, where Video Editor can also use them. Unchanged graphics are reused. The final export waits until every graphic is rendered. Cancelling the job stops HyperFrames and Chrome.

![Motion and sound with emphasized words, a heading checked against the transcript, and effect options](v10.1/screenshots/auto-editor-motion.png)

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
| HyperFrames | 0.10.35 | Apache-2.0 | Kinetic headings and keyword cards with alpha |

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

## Measured results (synthetic fixtures only)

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

**Personal styles.** This run used two synthetic 1080 × 1920 references (a hard cut every 1.5 s, pauses capped at 0.15 s, caption text near the top) and the dulled talking-head fixture in a second project:

| Check | Result |
| --- | --- |
| Reference measurement | 7 shots and 35.9 cuts/min per reference, median pause 0.30 s, mean luma 124.9, saturation 93.7. Took 31.9 s with Gemma notes. |
| Gemma 3 4B notes | Both labelled inferred. Both placed the on-screen text in the upper third, so the style sets upper captions. |
| Compiled style | Leave 0.30 s and cut pauses over 0.75 s (default 0.25 s and 0.6 s). Upper captions. eq grade: brightness +0.18, contrast ×1.13, saturation ×1.54. |
| Render in the second project | Source luma 84.8 → 121.2 against a target of 124.9, and saturation 59.3 → 93.2 against 93.7. The style closed 90.6% and 98.7% of the distance. Length 21.17 s → 21.20 s, because the measured pause is close to the default. |
| Exports | Both 1080 × 1920 H.264/AAC with no clipped words. Renders took 17.3 s without the style and 37.3 s with it, which includes GPU contention after the model run. |
| Feedback and reuse | Approved feedback saved `keep_pause 0.30 → 0.40` and `captions.size 72 → 90` as revision 2. A third project applied revision 2, and rolling back restored revision 1's parameters as revision 3. |

**Motion.** The browser run emphasized "minutes." and "take" and used the opening sentence as the heading. That gave one zoom (the two words were under 3 s apart), two cards, four cues and the heading. HyperFrames rendered the graphics, and the final 1080 × 1920 export measured within 1.5 LU of −14 LUFS. In a frame review, the heading builds in over the first 2.5 s, the cards sit in the upper band and the captions stay readable. Three Qwen 3 4B hook requests took about 10 s each, and every word was in the transcript. A cancelled motion job left no HyperFrames or headless Chrome process and no partial file.

Reproduce the browser workflow with `npm.cmd test --prefix studio-web -- auto-editor`. Run the full local acceptance with `.\.venv\Scripts\python.exe tests\acceptance_auto_editor.py` and `tests\acceptance_auto_styles.py`. The style run needs `STUDIO_LOCAL_INFERENCE=1` and Ollama with cloud disabled.

## Limitations

- Acceptance so far uses a synthetic voice. Human-recorded speech, accents and noisy rooms have not yet been measured.
- Mistake detection is rule-based. It covers restarts, repeats, fillers and unheard words, not factual or semantic mistakes.
- The requirement note is stored with the edit but not interpreted.
- Caption placement in a style comes from the vision model's inference, not from pixel-level text detection. In the acceptance run Gemma placed the burned-in text correctly, but an earlier prompt answered "none". Check it in the guide.
- Cut frequency is measured and shown, but cuts in a talking-head edit come only from pauses and retakes. The cut rate does not add cuts by itself.
- B-roll placement, authorized website screenshots, keyframe snapshots and timestamp-specific revisions are not implemented yet. See the [capability ledger](v10.1/status.md#auto-video-editor) and the [plan](v10.1/auto-editor-plan.md).
