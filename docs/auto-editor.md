# Auto Video Editor Preview

Auto Video Editor turns raw talking-head footage into an edited, captioned MP4. It transcribes speech locally, suggests cuts with evidence, and lets you review every cut before you render. Nothing is uploaded, and the final export needs your explicit approval.

This is a **preview**, not a fully autonomous editor. Automatic decisions (requirement interpretation, emphasis, B-roll, framing and revisions) arrive as proposals with their evidence. You review and apply them and approve the final export. Some planned capabilities are still open (see [Limitations](#limitations)).

> **Verification scope.** All results on this page come from **synthetic fixtures**: Windows System.Speech voices over generated test cards, with a known script and known word timings. **Real talking-head footage has not yet been tested.** Accuracy on human speech, accents, noisy rooms, real faces and real edited references is still pending.

![Auto Video Editor plan review with a detected retake](v10.1/screenshots/auto-editor-plan.png)

## Workflow

1. Open a project. In **Asset Library**, import the footage. Then open **Studios → Auto Video Editor**.
2. Choose the footage, a pacing preset (natural, balanced, tight or fast) or one of your [personal styles](#personal-editing-styles), the output size (1080 × 1920, 1920 × 1080 or 1080 × 1080), fill or fit framing, and any extra rotation. Rotation metadata from phones is applied automatically.
3. Choose **Analyze footage**. The job extracts the audio, measures silence with FFmpeg and transcribes each word with Faster Whisper. Word edges are then snapped to the measured silence.
4. Optionally choose **Interpret requirement with local model** (see [Requirement, revisions and snapshots](#requirement-revisions-and-snapshots)).
5. Review the plan. Each suggestion shows its rule and evidence:
   - **Retake**: a restarted or repeated sentence. The earlier take is removed and the later one kept, and the evidence shows both texts with timestamps.
   - **Stutter**: an immediately repeated word or phrase.
   - **Filler**: *um*, *uh* and similar words.
   - **Unheard**: a transcribed word that lies entirely inside measured silence.
   - **Pause**: long gaps are shortened to the pause you keep.

   Untick any suggestion to keep that part. Add a protected range for a deliberate pause or silent shot. Manual cuts are stored in the edit document (`manual_cuts`) and can also be made in Video Editor. The plan refuses to send a timeline that would clip a spoken word.
6. Set the captions: word by word with the spoken word highlighted, phrases, or off. You can also set the font, size, colours, position and margin.
7. Choose **Save edit**, then **Render 8-second preview**, and optionally **Make keyframe snapshots**. **Open in Video Editor** sends the timeline for manual changes, and SRT/VTT export works there.
8. Tick **I reviewed this plan and approve the final export**, then choose **Export final MP4**. A later change to the edit clears the approval.

Every saved edit becomes a new revision, and the previous one is archived in the project state. Before the editor replaces an existing Video Editor timeline, it archives a copy.

## Personal editing styles

A personal style captures how your edited videos feel, and you can reuse it in any project. Styles are stored in `.local-runtime/auto-styles`, outside Git.

1. Import two or more reference videos that you own or may use into a project. In **6. Personal editing styles**, tick them and choose your right to use them.
2. Choose **Measure references**. FFmpeg measures:
   - visual cuts per minute and mean shot length, from the frame difference at 2 fps over the first 120 s;
   - the pauses left between phrases, using `silencedetect` at −35 dB for 0.1 s;
   - mean luma, saturation and contrast spread, from `signalstats`;
   - where burned-in caption text sits, from pixels: in up to 40 grey frames, the rows where bright (above 200) and dark (below 60) pixels meet, as they do at outlined caption text, give the text band, its top and bottom edges and the share of frames that contain it.

   With **Add local vision model notes**, Gemma 3 4B describes one frame per reference and says where any on-screen text sits. These notes are labelled inferred and shown separately from the measurements.
3. Name the style and choose **Create style from measurements**. The rules are written into the style guide:
   - The pause left after a cut is the references' median pause (0.05–0.6 s).
   - The cut threshold is twice that value plus 0.15 s (0.3–1.5 s).
   - The caption position and margin come from the pixel measurement (for a 1920-pixel-tall frame). The model's inferred position is used only when no reference measures any text.
   - The colour target is the mean of the references.
4. In **Editing style**, choose the style for any project's footage. Studio measures the footage colour, then stores an FFmpeg `eq` grade that moves it toward the style's target. Applying a style creates a new edit revision and clears any approval. **Remove colour grade** keeps the pacing and captions without the grade.
5. After you approve an edit, **Save feedback to style** stores your changed settings as a new style revision, with your note and a list of every changed value. This only happens when you choose it.

Every change makes a new revision and archives the previous one. **Version history** lists the reasons, and **Roll back** restores an older revision as a new one. **Download guide** saves the style as Markdown with name and description front matter. You can use it as a reusable editing skill or share it with an assistant.

![Personal style measured from references, with its guide and version history](v10.1/screenshots/auto-styles.png)

## Motion and sound

Motion is driven by emphasized words. Select them in the transcript, or choose **Choose emphasis automatically**. That picks up to one word every 6 s, at least 2.5 s apart, and scores each one by measured evidence: numbers, content words the speaker repeats, long words, words that end a sentence, and words spoken at least 2 dB louder than their phrase (from the per-word level in the analysis). Each pick shows its evidence. Then set the options in **4. Motion and sound**:

- **Keyword zooms** push in up to 1.3×. With **Follow the tracked face**, each zoom is centred on the face measured during its own words (see [Face tracking](#face-tracking)). With **Manual subject point**, or where no face or movement is found, it uses the point you set (across and down, as a percentage). Each zoom ramps in and out over 0.25 s, and zooms are at least the gap you choose apart (3 s by default). Frames outside a zoom are untouched.
- **Animated keyword cards** pop the word in a highlight card for 1.2 s. There are at most six, placed opposite the captions and after the opening heading.
- **Opening heading** builds in word by word. **Use opening sentence** copies the speaker's first sentence. **Suggest with local model** asks Qwen for a hook and rejects it if any content word or number does not appear in the transcript. Words you type yourself that are not in the transcript are listed, so you can check that you can support them.
- **Sound cues** place a whoosh on each zoom and each B-roll entry, a pop on each card and an impact on the heading. There are at most 12, at least 0.35 s apart, each with its reason.
- **Context.** A zoom under full-frame B-roll would be invisible, so it is skipped. Cards also skip moments covered by B-roll, B-roll waits until the opening heading ends, and a number card keeps the word it counts (for example "3 TIMES").
- **Master loudness** normalizes the final mix to −14 LUFS with a −1.5 dBTP ceiling.

**Why each effect is placed** lists every event with its output and source times. **Render motion graphics** renders the cards and heading with HyperFrames as transparent WebM, plus the cue WAVs, into the project's assets, where Video Editor can also use them. Unchanged graphics are reused. The final export waits until every graphic is rendered. Cancelling the job stops HyperFrames and Chrome.

![Motion and sound with emphasized words, a heading checked against the transcript, and effect options](v10.1/screenshots/auto-editor-motion.png)

## Face tracking

**Track the face** samples the footage at 2 fps. FFmpeg decodes it with rotation metadata applied, and YuNet (MIT, from the OpenCV model zoo) finds face boxes with onnxruntime inside the Faster Whisper environment. Where no face is found, the centre of moving pixels (frame difference above 25 levels) stands in for the subject. Each zoom takes the median face centre over its own words, mapped through extra rotation and fill/fit framing into output coordinates. **Why each effect is placed** names the source, for example "centred on face in 3 of 3 samples". **Manual subject point** overrides tracking for every zoom. The tracking report is a project export.

Install the model with `setup_manager.py face-model --approve-as "Your Name"`. The download is pinned to an opencv_zoo commit and checked against its SHA-256. Studio refuses to track until the approval record exists.

## B-roll and screenshots

In **4. Motion and sound → B-roll**, every project image and video except the footage and generated graphics is a candidate. Give each one a description, or choose **Describe with local vision model** (Gemma 3; labelled inferred). Then:

- **Match B-roll with local model**: Qwen 3 reads the numbered transcript phrases and the descriptions and proposes placements, each with a reason.
- **Match by shared words**: a deterministic match on shared word stems, which needs no model.

Both are validated: an asset is used once, placements do not overlap, the phrase must last at least 0.8 s, and at most eight are kept. The result is a proposal that lists the file, the phrase, its time and the reason. A placement is stored as the transcript words it covers, so it follows the speech through every cut. It lasts 1.5–5 s, videos and photos fill the frame, and screenshots are shown whole.

**Capture a website, product or GitHub screenshot** saves one page as B-roll. You give the HTTPS address, choose your basis for using it (own site, written permission, licence, Creative Commons or public domain) and confirm that the site's terms allow it. A GitHub screenshot must point at github.com or a github.io page. Capture uses puppeteer-core from the pinned HyperFrames engine with a fresh browser profile, so there are no cookies, logins or extensions. Every request must be HTTPS to a host that resolves only to public addresses. The PNG is saved with a `.provenance.json` record: requested and final URL, page title, HTTP status, time, viewport, rights basis, your note, SHA-256, browser version, request count and any blocked requests. The DNS check runs once per host, so DNS rebinding is not fully excluded.

## Requirement, revisions and snapshots

**Interpret requirement with local model** sends the saved creative requirement and the numbered transcript to the configured local writing model (Qwen 3 4B). The answer uses a fixed schema: pace, caption mode, position and case, emphasized word numbers, an opening heading, and phrases to cut or keep. Studio then validates it:

- word and phrase numbers must exist among the kept words;
- the heading must pass the transcript-vocabulary guard;
- removals that would cut more than half of the speech are refused;
- the result must still plan without clipping a word.

You see the summary, the change list, the length before and after, and anything rejected. **Apply proposal** puts it in the editor unsaved, and the edit still needs approval.

**Make keyframe snapshots** renders the saved revision once through the export pipeline. It keeps a still after every cut and at each heading, card, zoom and B-roll, each with its reason, then deletes the draft render. Choose a still, or type a time, then describe a change in **Revise at a moment**, for example "cut this sentence" or "emphasize the price". The model may only touch words within 6 s of that moment. Its actions are fixed: cut, restore, emphasize, unemphasize, remove B-roll, move captions or change the heading. Out-of-range words and unsupported headings are rejected. Each request is recorded in the edit with what it changed.

Local model features need Ollama with cloud disabled and Studio started with `STUDIO_LOCAL_INFERENCE=1` ([local inference](v10/ollama.md)).

## Install the local engines

The engines run in isolated environments under `.local-runtime/engines`, which is outside Git. Each one is pinned to a reviewed version.

```powershell
.\.venv\Scripts\python.exe setup_manager.py install-faster-whisper --cuda   # omit --cuda for CPU only
.\.venv\Scripts\python.exe setup_manager.py whisper-model --approve-as "Your Name"
.\.venv\Scripts\python.exe setup_manager.py install-yt-dlp
.\.venv\Scripts\python.exe setup_manager.py install-hyperframes
.\.venv\Scripts\python.exe setup_manager.py face-model --approve-as "Your Name"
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
| HyperFrames | 0.10.35 | Apache-2.0 | Kinetic headings and keyword cards with alpha; its puppeteer-core captures screenshots |
| YuNet face detector | 2023mar, opencv_zoo `f12e127` | MIT | Face tracking for zoom framing, 232 KB |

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

**Requirement, B-roll, screenshots, tracking and snapshots.** Run on 11 December 2026 with Qwen 3 4B and Gemma 3 4B through local Ollama, on the synthetic talking-head fixture plus three synthetic stills. Real talking-head footage has not been tested.

| Check | Result |
| --- | --- |
| Requirement → edit (3 requirements, 15–17 s each) | Pace, caption position, uppercase, emphasis and the hook heading were applied as asked, but only after validation. On its own, Qwen proposed "tight" pace for both "Fast" and "Relaxed, natural". The explicit wording overrode it and the conflict is listed as rejected. Qwen also invented phrase numbers that are not in the transcript (up to 16 in one answer), and all were rejected. "Remove the sentence about captions" produced no cut: the model named a phrase that does not exist. |
| Timestamp revisions (3, 13–15 s each) | "Emphasize the word captions here" and "Move the captions to the top" were applied correctly. "Cut this sentence about captions" at 13.1 s was rejected, because the model picked a different sentence ("keep the best take…"). In an earlier run the same request cut the right sentence. Every request is recorded with its output time and source time. |
| B-roll with the local model (82 s, 3 described stills) | 2 of 3 placements were correct (a timeline still over "how to cut…" and a phone-captions still over "add captions…"). A beach still was placed over the opening sentence, which is wrong. Placements that share no words with their phrase are now labelled "no shared words, check this one". 3 repeated or overlapping choices were rejected. |
| B-roll by shared words | Both deterministic placements were correct. |
| Gemma description of a flat synthetic card (19 s) | "solid, light blue gradient background", labelled as inferred. |
| Screenshots (4.2–4.3 s each) | example.com: HTTP 200, 2 requests. The project's GitHub page: HTTP 200, 161 requests, 0 blocked. Provenance with URL, title, rights, terms confirmation and SHA-256 was written next to each PNG. `https://127.0.0.1/` was refused. |
| Keyframe snapshots | 10 stills (each cut, heading, card, B-roll, first caption and final frame) from one draft render in 18.8 s. |
| Face tracking runner | On a public-domain NASA portrait panned across a 1080 × 1920 frame, a face was found in 12 of 12 samples. The centre followed the pan with at most 0.34% horizontal error, in 1.7 s. This ran the YuNet runner directly with an unapproved copy of the model. The Studio's tracking route stays blocked until the model is approved. |
| Caption measurement | On both synthetic style references with burned-in text at 13.5% from the top, measured as upper (band 13.8–16.6%) in 10 of 10 frames. Synthetic lower, upper and no-text cases are covered by unit tests. |
| Style reuse | A style learned from two projects was applied in a third with both lessons (unit test). |

Run the local acceptance with `.\.venv\Scripts\python.exe tests\acceptance_auto_assist.py <path to the YuNet model>`. It needs `STUDIO_LOCAL_INFERENCE=1` and a running local Ollama with qwen3:4b and gemma3:4b. Evidence is written to `.local-runtime/evidence/auto-assist-slice4.json`, outside Git.

Reproduce the browser workflow with `npm.cmd test --prefix studio-web -- auto-editor`. Run the full local acceptance with `.\.venv\Scripts\python.exe tests\acceptance_auto_editor.py` and `tests\acceptance_auto_styles.py`. The style run needs `STUDIO_LOCAL_INFERENCE=1` and Ollama with cloud disabled.

## Limitations

- Acceptance so far uses a synthetic voice and synthetic stills. Human-recorded speech, accents and noisy rooms have not yet been measured.
- Mistake detection is rule-based. It covers restarts, repeats, fillers and unheard words, not factual or semantic mistakes.
- Requirement interpretation and timestamp revisions use a 4B local model. Its proposals are often partly wrong, and validation rejects only what it can check: phrases outside the transcript, cuts or keeps the requirement does not ask for, and cuts that are not the sentence at the timestamp. Always review a proposal before applying it.
- Model B-roll matching gets some placements wrong. Check placements marked "no shared words".
- Face tracking needs the YuNet model approved by you (`python setup_manager.py face-model --approve-as "Your Name"`). Until then, zooms use the motion centroid or a manual point. Tracking has been verified only on a panned public-domain portrait, not on recorded footage.
- Caption measurement finds bright or dark text bands. Captions on busy backgrounds, low contrast or several text bands may be measured wrongly. If no band covers 30% of the frames, the vision model's observation is used.
- Cut frequency is measured and shown, but cuts in a talking-head edit come only from pauses and retakes. The cut rate does not add cuts by itself.
- Screenshots capture public HTTPS pages only, without login. You confirm the rights and platform terms. Pages that need cookies or a login are out of scope.
- Avatars, lip sync, voice cloning, cinematic animation, generative video and Story Audit integration are not part of this preview. See the [capability ledger](v10.1/status.md#auto-video-editor) and the [plan](v10.1/auto-editor-plan.md).
