# Auto Video Editor Preview

Auto Video Editor turns raw talking-head footage into an edited, captioned MP4. It transcribes speech locally, suggests cuts with evidence, and lets you review every cut before you render. Nothing is uploaded, and the final export needs your explicit approval.

This is a **preview**, not a fully autonomous editor. Automatic decisions (requirement interpretation, emphasis, B-roll, framing and revisions) arrive as proposals with their evidence. You review and apply them and approve the final export. Some planned capabilities are still open (see [Limitations](#limitations)).

> **Verification scope.** Results on this page come from two sources. **Synthetic fixtures** (Windows System.Speech voices over generated test cards, with a known script) measure transcription and cut accuracy. **Four licensed real talking-head videos** from Wikimedia Commons (three public domain, one CC BY 4.0) measure face tracking, framing, requirements, revisions, B-roll, caption measurement, style reuse and the full export (see [Real footage](#real-footage)). No personal footage was used. Transcription accuracy on real speech has not been scored against a reference transcript.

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
   - where burned-in caption text sits, from pixels, with a confidence. Up to 48 grey frames over the first 120 s are searched with two independent channels: **changing edges** (edges that differ from the median of their neighbouring frames, so captions that change word by word stand out from a still background) and **bright strokes** (pixels above 200 next to a pixel at least 60 levels darker, as at outlined or shadowed text). Each channel finds the horizontal band whose text density is highest against the rest of the frame. The stronger band gives the position, its top and bottom edges, the share of frames with text, the channel and a 0–1 confidence. A band under 0.5 confidence is not used for the style; you can set the caption position by hand.

   With **Add local vision model notes**, Gemma 3 4B describes one frame per reference and says where any on-screen text sits. These notes are labelled inferred and shown separately from the measurements.
3. Name the style and choose **Create style from measurements**. The rules are written into the style guide:
   - The pause left after a cut is the references' median pause (0.05–0.6 s).
   - The cut threshold is twice that value plus 0.15 s (0.3–1.5 s).
   - The caption position and margin come from the pixel measurement (for a 1920-pixel-tall frame) when its confidence is at least 0.5. The model's inferred position is used only when no reference measures text with enough confidence. The style guide lists each measurement with its confidence and channel.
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
- **Master loudness** normalizes the final mix to the target you choose (−14 LUFS for social video, −16 for podcasts, −23 for EBU R128 broadcast) under a true-peak ceiling (−1.5 dBTP by default). The export is measured afterwards. If it misses the target by more than 0.5 LU, one gain correction is applied under the limiter. The limiter sits 0.3 dB under the ceiling, because AAC encoding overshoots it slightly.
- **Sound mix.** The speech, sound cues and an optional music bed from the project's audio files are mixed on three buses: voice, music and effects, each with its own level (defaults: music −14 dB, cues −6 dB). **Lower music under speech** compresses the music from the voice signal (light, medium or strong). The music fades in over 1 s and out over 2 s. **Clean up the voice** adds an 80 Hz rumble filter, FFmpeg's FFT noise reduction and gentle compression. **Export stems** writes one 24-bit WAV per bus beside the video (`<name>-voice.wav`, `-music.wav`, `-effects.wav`), taken before mastering. Every export checks that the audio and video streams start together and end within two frames of each other.

**Why each effect is placed** lists every event with its output and source times. **Render motion graphics** renders the cards and heading with HyperFrames as transparent WebM, plus the cue WAVs, into the project's assets, where Video Editor can also use them. Unchanged graphics are reused. The final export waits until every graphic is rendered. Cancelling the job stops HyperFrames and Chrome.

### Graphics

**Graphics** adds talking-head motion components. Each one starts on a transcript word, so it follows the speech through every cut. If that word is cut, it starts on the next spoken word, and the plan says so. Choose a type and edit its properties; the form is generated from the component's validated schema, so every property shown is one the renderer accepts:

| Type | What it shows | Main properties |
| --- | --- | --- |
| kinetic | Text that builds in word by word or letter by letter | text, word or letter split, blur, stagger, hold |
| glitch | Text with an RGB-split glitch | text, intensity 1–3 |
| comment | A comment card with likes and an optional reply | author, text, likes, reply author, reply |
| counter | A number counting up or down | start, end, decimals, locale (en-US, en-GB, de-DE, es-ES, fr-FR, hi-IN with lakh grouping, ja-JP), prefix, suffix, label |
| toggle | A switch that flips on or off | label, on, note |
| phone | A project image in a phone frame | image, caption |
| calendar | A month with one day circled | year, month, day, label |
| battery | A battery filling or draining | start and end level, label |
| orbit | Words or project images orbiting a centre | centre, items, images |
| before_after | A wipe between two project images | before, after, labels |
| bar_chart | Bars growing to their values | title, labels, values, unit |
| waves | A moving wave pattern across the frame | opacity |
| stamp | A stamp that slams down with a thud and settles at an angle | text, note, rectangle or circle, angle (±25°) |
| click | A cursor that glides to a button, presses it with a ripple, and the label changes | label, label after the click, cursor start |
| map | A route drawn between up to six pins that drop in, over a grid or a project image | title, places with across and down positions, route on or off, image |

**Start from a preset** fills a component for a common moment: stat callout, date callout, viewer question, headline hit, key phrase build, feature switch, progress meter, quick comparison, topic orbit, background waves, approval stamp, click to subscribe or route map. Each graphic's entrance gets a pop sound cue when sound cues are on.

All share font (Inter or Inter Tight, bundled under the SIL OFL, or a system font), text, accent and ink colours, and easing (smooth, snappy, bounce, linear). Without **Place it myself**, a graphic uses its default box and moves up or down to stay clear of the tracked face and the caption band; the plan names what it avoided. After **Find the presenter** (below), it also keeps clear of the presenter's body and hands: if its box overlaps the presenter in the frames where it is on screen, it moves across or down, then shrinks to 90–60%, and if nothing is clear it takes the position with the least overlap and the plan gives that share. Images must be files in the project. A graphic whose image is missing is left out with a warning instead of failing the render.

Components are plain HTML and CSS keyframes with escaped text, no scripts and no network, rendered by HyperFrames as transparent WebM. HyperFrames sets every frame from its own clock, so any frame renders the same on its own, which keeps the preview, the export and parallel render workers in step. GSAP is not used: its Standard License does not allow use in tools that let people build animations without code.

**Behind the presenter.** Check **Behind the presenter** on a graphic to put it between the background and the person, as in a title the presenter stands in front of. Choose **Find the presenter** in Face tracking first: it runs the PP-HumanSeg matte over the whole footage (see the [presenter guide](v10.1/presenter.md)) and saves a matte and a per-frame 12 × 12 coverage grid as a project export. The export renders the graphic, then lays the presenter back on top from the matte, cut for cut, so the matte follows every jump cut and trim. A behind graphic without a matte is drawn in front, with a warning.

![Graphics with a preset counter on a spoken word and the type or preset menu](v10.1/screenshots/auto-editor-graphics.png)

![Motion and sound with emphasized words, a heading checked against the transcript, and effect options](v10.1/screenshots/auto-editor-motion.png)

### Beat sync

With a music bed chosen, **Put cuts and effects on the music beat** measures the music's beats locally (`beats.py`: FFmpeg decode, onset strength, autocorrelation tempo with a comb over one to four beats, joint period and phase search). It changes the edit only when the music's pulse confidence reaches **Minimum beat confidence** (0.35 by default):

- **Cuts** move up to 0.3 s, and only inside their pause. A keep can grow into the silence before the next word or shrink back to 40 ms after its last word, so no kept word is clipped and no removed word comes back. Cuts without enough pause stay where they are.
- **Effects** (zooms, cards, B-roll, graphics and their sound cues) start on the nearest beat, up to 0.25 s early or 0.1 s late. A little early reads as in time; late does not.

The plan states the tempo, the confidence and how many cuts and effects moved, or that nothing moved because the confidence was too low. Gentle music often has a weak pulse: *Carefree* measures 96 BPM (the composer lists 96) but only 0.25 confidence, so it is not used unless you lower the minimum.

## Face tracking

**Track the face** samples the footage at 2 fps. FFmpeg decodes it with rotation metadata applied, and YuNet (MIT, from the OpenCV model zoo) finds face boxes with onnxruntime inside the Faster Whisper environment. The detections then become a presenter and a camera path:

- **Presenter.** Faces in consecutive samples are linked into tracks when they are within 1.2 face sizes of each other. The presenter at each moment is the track with the largest total face area that is on screen (or, with **Presenter: face nearest a point**, the track closest to the point you set). With several faces, the others are ignored, and the report counts the samples with more than one face.
- **Lost faces.** When a track is missed for up to 3 s but seen on both sides, its position is interpolated and the camera holds. If no face is found at all, the centre of moving pixels (frame difference above 25 levels) stands in for the subject.
- **Stable camera.** Positions are smoothed with a median of three, then a dead zone of 4% of the frame and a speed limit of 25% of the frame per second. When the presenter changes, at a shot change for example, the camera cuts instead of panning.
- **Framing.** **Vertical framing** is *Follow the presenter* (the fill crop pans along the camera path), *Centre* or *Manual* (your across and down point). **Zoom framing** chooses where keyword zooms centre: the tracked face, measured over their own words, or the manual subject point. The zoom intensity is the existing **Zoom strength** (up to 1.3×).
- **Same in preview and export.** The camera path is stored in the motion plan as crop keyframes, and both the 8-second preview and the final export apply the same FFmpeg crop expression.

The tracking report and its camera evidence (presenter share, tracks, camera cuts, bridged samples, multiple-face samples, and the camera's movement against the raw detections') are a project export. **Why each effect is placed** names the source, for example "presenter in 3 of 3 samples".

Install the model with `setup_manager.py face-model --approve-as "Your Name"`. The download is pinned to an opencv_zoo commit and checked against its SHA-256. Studio refuses to track until the approval record exists.

## B-roll and screenshots

In **4. Motion and sound → B-roll**, every project image and video except the footage and generated graphics is a candidate. Give each one a description, or choose **Describe with local vision model** (Gemma 3; labelled inferred). Then:

- **Match B-roll by meaning** (hybrid retrieval). The approved local embedding model `nomic-embed-text:v1.5` (Apache-2.0, 137M parameters, 336 MB of VRAM) embeds each transcript phrase, with its neighbouring phrases as context, and each asset's description, tags and meaningful file name. It also embeds up to eight talk topics per asset that the local writing model infers once from the description (a heart-shaped chocolate box gets *Valentine's Day*, *gifts*); placements that used inferred topics say so. A placement needs a similarity of at least 0.56 that also stands out. It must be at least 0.08 above the asset's typical similarity in this video and at least 0.02 ahead of every other asset for that phrase, and that phrase must be the asset's best one (mutual best). Shared distinctive words add a small bonus. Each placement shows its confidence, its evidence and up to three alternatives with **Use instead**. Matches from 0.50 are listed for review and never inserted. Embeddings and topics are cached per project, so a second match is instant.
- **Match by shared words**: a deterministic match on shared word stems, which needs no model.

**Layout** on each placement chooses **Full frame** or **Split screen with the presenter**. In a split, the asset fills the half under the captions and the presenter fills the other half, cropped around the face measured during those words (or your subject point), so the captions never cover the face. Zooms are skipped during a split. **Transition** chooses **Cut in and out** or **Slide in and out**: with a slide, the asset slides in from its nearer edge over 0.4 s with an eased start and stop, and in a split the presenter half glides from where the presenter stands into place, then both reverse at the end. Preview and export use the same FFmpeg expression.

Add **Tags** to an asset to give the matcher words you expect the speaker to use. Install and approve the embedding model with `setup_manager.py embedding-model --approve-as "Your Name"`; it checks the digest, the licence and the embedding capability first.

Both are validated: an asset is used once, placements do not overlap, the phrase must last at least 0.8 s, and at most eight are kept. The result is a proposal that lists the file, the phrase, its time and the reason. A placement is stored as the transcript words it covers, so it follows the speech through every cut. It lasts 1.5–5 s, videos and photos fill the frame, and screenshots are shown whole.

**Capture a website, product or GitHub screenshot** saves one page as B-roll. You give the HTTPS address, choose your basis for using it (own site, written permission, licence, Creative Commons or public domain) and confirm that the site's terms allow it. A GitHub screenshot must point at github.com or a github.io page. Capture uses puppeteer-core from the pinned HyperFrames engine with a fresh browser profile, so there are no cookies, logins or extensions. Every request must be HTTPS to a host that resolves only to public addresses. The PNG is saved with a `.provenance.json` record: requested and final URL, page title, HTTP status, time, viewport, rights basis, your note, SHA-256, browser version, request count and any blocked requests. The DNS check runs once per host, so DNS rebinding is not fully excluded.

## Requirement, revisions and snapshots

**Interpret requirement with local model** splits the saved creative requirement into clauses and turns each clause into operations on the actual transcript, timestamps and project assets:

- **Read from the wording** (no model needed): pace (*fast*, *snappy*, *tight*, *balanced*, *relaxed*), caption position, case, mode, colour, highlight, outline and size; timestamp ranges to remove or keep ("remove 0:31 to 0:34", "cut from 1:00 to 1:10 in the edit"); a zoom at a time ("zoom in at 0:40"); "emphasize / zoom on / highlight *word*"; "show the *asset* photo/screenshot when *subject* is mentioned"; and "remove/keep the opening, first or last sentence/question". Times are in the original footage unless the clause says *edit*, *output* or *final*.
- **Interpreted by the local model** (Qwen 3 4B): everything else, such as "remove the sentence about the meet and greet", "keep the sentence where they required statistics", "add a punch-in zoom on the sentence about protecting workers", or an opening heading from the speaker's words. The model returns steps in a fixed schema (remove or keep a sentence, B-roll, zoom, emphasis, effect, heading, unsupported). A clause it skips is asked about once more.

Studio then resolves and validates every operation:

- a sentence is found from the clause's own topic first ("the sentence about …"), then from the model's sentence number or quote. It must match one sentence; an ambiguous or missing match is rejected with the candidates;
- a remove step is accepted only in a clause that says remove, cut, delete or drop, and a keep step only in one that says keep, preserve or protect;
- timestamps must lie inside the footage (or the edit) and cut whole words only;
- removals that would cut more than half of the speech are refused;
- a mention must be in the kept speech, and the B-roll asset must exist and be described;
- the heading must use only the speaker's words;
- effects on a sentence are limited to a zoom or keyword card; anything else (slow motion, music volume) is listed as not supported.

The proposal shows every clause with its status (**Applied**, **Rejected** or **Not interpreted**), each operation with the exact sentence, words and times it touches, and whether it was read from the wording or by the model. Nothing is applied until you choose **Apply proposal**, and the edit still needs approval. A requirement clause is never dropped silently.

**Make keyframe snapshots** renders the saved revision once through the export pipeline. It keeps a still after every cut and at each heading, card, zoom and B-roll, each with its reason, then deletes the draft render. **Snapshots around *N* s only** renders only six seconds around the moment you are revising.

**Revise at a moment** targets one sentence, chosen in **Find the sentence by**: the time in the edit, the time in the original footage, or words from the sentence. The proposal names the target sentence before anything is applied:

- "cut this sentence", "remove this line", "delete this", "restore this sentence" and "move the captions to the top" are read from the wording and apply to the target sentence only. The same applies to any request that names one action and no words, such as "scrap this, we don't need it", "this isn't necessary", "make sure this stays in", "don't touch this one" or "make this pop". "Get rid of the doubled *and*", "trim the *yeah so* at the beginning", "spotlight *two incredible athletes*" and "use this as the title" are also read by rules;
- a request that names no change a revision can make gets a question back that lists what it can do ("make it better", "fix this"). So does a request to shorten that does not say which words ("could be tighter"). Music, speed, fonts and text size, colour, transitions, translation, voice, framing and reordering are reported as not supported. Neither kind changes anything;
- other requests go to the model, which sees only the target sentence and its neighbours. Its actions are fixed (cut, restore, emphasize, unemphasize, remove B-roll, caption position, heading). Cuts and restores are trimmed to the target sentence, and words outside the neighbours are rejected.

**Mark a region.** Drag a box on a snapshot to say what *this* means. A request over a graphic on screen at that moment acts on that graphic, using the box where the plan placed it: "remove this" takes the graphic out, "move this up", "down" or "to the middle" moves it, and "make this smaller" or "bigger" resizes it by a quarter around its centre. A request over a B-roll asset ("take this out") removes that B-roll, and one over the captions ("move these up") moves the captions. Code resolves these marks, not the language model, and the region is stored with the request. A graphic moved or resized this way keeps the box you asked for, even where it overlaps the presenter.

Free wording is split into parts ("cut the filler at the start and emphasize growth"), and each part is resolved by code where the wording allows it: "take out the part about X" cuts the clause that mentions X, "the filler at the start" cuts up to three filler words at the sentence edge, "protect this" restores and protects the sentence. Other parts go to Qwen as one intent with named words. Named words must be in the target sentence and unambiguous; a cut of the whole sentence needs wording that says so; and an intent that contradicts the request (a cut for "keep this", for example) is refused with the reason.

Each request is recorded in the edit with what it changed. **Revision history** lists every saved revision with its changes. **Undo** restores the previous revision, **Redo** reverses an undo, and **Restore revision N** any earlier one; all save a new revision, so nothing is lost. **Compare two revisions** lists what changed and, per sentence, the words cut, restored and re-marked.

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

`tests/acceptance_hyperframes.py` checks these protections on synthetic compositions, and `execution.compare_frames` measures per-frame PSNR for the comparisons. Run on 12 December 2026 with HyperFrames 0.10.35:

| Check | Result |
| --- | --- |
| Network | A composition that requests an image, a CSS background, a CSS import, `fetch`, an image beacon and a WebSocket from a local listener rendered, and the listener received **0 requests**. |
| Policy | A composition without the Studio content-security policy is refused before Chrome starts. |
| Outside files | References to a file outside the composition folder, by absolute `file://` path or by `../`, are refused by the strict check. |
| Chrome isolation | Chrome ran headless with a temporary profile, background networking off and DevTools over a pipe. No debugging port was opened. |
| Deterministic frames | The same stamp rendered with 1 and with 3 workers gave 33 of 60 frames bit-identical in ProRes, and the rest at 85.7 dB or higher (VP9, 53 dB or higher). |
| Deterministic seeking | 1.0–1.5 s rendered on its own matched those frames of the full render (48.8 dB or higher; both VP9). |
| Preview and export | The first second of a timeline preview matched the export (39.6 dB or higher; both H.264). |
| Cancellation | Killing a render mid-way left no Chrome process and no partial file. |

## Privacy

Use synthetic or licensed fixtures for development and CI. Use personal footage only for local acceptance testing that you authorize. Footage, references, transcripts, analyses, screenshots of private media and renders stay in the project folder and `.local-runtime`, which are both outside Git. The CI artifact patterns in `.github/workflows/tests.yml` upload only screenshots, probes and named media made from the synthetic browser fixtures. No analysis or transcript JSON is uploaded, and the GPU acceptance evidence stays in `.local-runtime/evidence`. The screenshots in this guide show a synthetic test card and voice.

## Measured results

### Real footage

Final run on 11 December 2026, on the committed code, on the Windows machine with an RTX 4050 Laptop GPU (6 GB), with Faster Whisper small, YuNet 2023mar, Qwen 3 4B and Gemma 3 4B, all local. The footage, stills and evidence stay in `.local-runtime`, outside Git.

| Clip (Wikimedia Commons) | Licence | Use |
| --- | --- | --- |
| [Commander, Fleet Activities Yokosuka Interview](https://commons.wikimedia.org/wiki/File:Commander,_Fleet_Activities_Yokosuka_Interview_(997782).webm), 60 s, 1920 × 1080 | Public domain (US Navy) | Two speakers with shot changes; the full production run |
| [RAI – Yokota Mental Health Radio Interview](https://commons.wikimedia.org/wiki/File:RAI_-_Yokota_Mental_Health_Radio_Interview_(996365).webm), 60 s | Public domain (US Air Force) | Two speakers, shot changes |
| [Science Speaks – Talking to Women in Science (Liz, Epidemiologist)](https://commons.wikimedia.org/wiki/File:Science_Speaks_-_Talking_to_Women_in_Science_(Liz,_Epidemiologist).webm), 283 s, 1280 × 720 | Public domain (NIOSH) | One presenter, B-roll cutaways |
| [Interview at Wikimania 2024 – What does Free Knowledge mean to you?](https://commons.wikimedia.org/wiki/File:Interview_at_Wikimania_2024_%E2%80%93_What_does_Free_Knowledge_mean_to_you%3F.webm), 83 s, 1080 × 1920 | CC BY 4.0 | Two people in frame, burned-in word captions |

Six stills from Wikimedia Commons (public domain, CC0 and CC BY 4.0) served as the B-roll library, and a Wikipedia main-page screenshot was captured with provenance.

| Check | Result |
| --- | --- |
| Presenter tracking (YuNet, 2 fps) | Navy: presenter in 87.5% of samples, 2 tracks, a camera cut at each of the 3 shot changes. RAI: 4 cuts, 5 samples bridged. NIOSH: 80 samples bridged across look-aways and cutaways, 0 cuts. Wikimania: 155 samples with two faces; the larger face (the interviewer) was chosen. |
| Camera smoothness | Mean camera movement per sample against the raw detections: navy 0 against 1.1%, RAI 0 against 0.74%, NIOSH 0.03% against 0.59%, Wikimania 0.55% against 1.4% of the frame. |
| Framing of a 16:9 interview in a 9:16 export | A face sat in the middle half of the frame in 100 of 101 samples with **Follow the presenter**, against 3 of 101 with a centred crop. A frame review showed each speaker framed and a clean cut at the shot change. |
| Preview against final export | The same moments differ by 0, 0 and 0.45 mean luma levels (of 255). |
| Full production (navy, 60 s → 50.6 s) | Requirement (pace, captions, a cut of the silent opening, ship B-roll on "ship"), automatic emphasis, heading, 4 presenter-centred zooms ("centred on presenter in 3–5 of 3–5 samples"), 4 cards, 6 sound cues, 14 keyframe snapshots in 83 s, a timestamp revision with 3 snapshots around it in 51 s, approval, an 8-second preview in 48 s and the final 1080 × 1920 H.264/AAC export in 79 s at −14.1 LUFS. An earlier run took 194 s for the snapshots, so expect these times to vary. |
| Requirements (21 requirements, 67 checks) | The 10 development requirements pass 31 of 31 checks. A first held-out set of 6 passed 15 of 21 checks on its first run; a second held-out set of 5, written after fixes for the first, passed 14 of 15. After fixing what they exposed, all 67 checks pass. Every clause that could not be carried out (background music, slow motion, a sentence about dinosaurs) was listed as rejected; none was dropped silently. Each run took 11–30 s. |
| Timestamp and sentence revisions (22) | 12 development revisions pass; held-out sets passed 5 of 6 and 3 of 4 on first run, and all 22 pass now. 21 of the 22 are read from the wording without the model. Every cut stayed inside its target sentence, and undo restored the previous edit exactly. |
| Free-form revisions, five outcomes (83 requests on 4 licensed clips: 32 development, 31 + 20 held out) | `tests/revision_cases.json`, scored by `tests/eval_revisions.py`. Each result is a correct execution, a safe refusal, an incorrect execution, unsupported or ambiguous. Unsupported and ambiguous count as successes only when the request was unsupported or vague; a safe refusal of an executable request is not a success. **Before:** development 17 of 30; held-out set 1, 16 of 31, with 2 wrong changes. **After tuning on development only** (phrase-aware action words, a whole-sentence reading when no words are named, stutter and edge-filler rules, a list of unsupported operations, and a question when the wording names no supported action): held-out set 1, first run, 29 of 31. That is 18 of 20 executable requests correct, 6 of 6 unsupported and 5 of 5 vague, with 1 over-broad emphasis and 1 safe refusal. Held-out set 2 was written after that and run once: 18 of 20. That is 12 of 13 executable requests correct, 3 of 4 unsupported and 3 of 3 vague; the misses were 1 caption move for a caption-size request and 1 question for an executable request. After fixing these, all 83 pass, but the held-out sets are no longer independent. Every miss was a wording rule or vocabulary gap, not a model limit, so no larger model was tried. Earlier sets (3 of 8 on held-out wording) used the previous guard. |
| Semantic B-roll, hybrid retrieval (8 clips, 32 licensed stills with neutral file names) | `tests/acceptance_broll_retrieval.py` uses four splits. **Development:** navy and NIOSH, 11 expected matches. **Validation:** AFN and Wikimania, 7. **Held-out-2:** Angel Tree and Tara, 11; scored once on 12 December 2026 (hybrid precision 0.33, recall 0.18), then their failures were studied, so they are no longer independent. **Held-out-3:** two new public-domain clips (a NIOSH engineer and a flu-season radio interview) with 5 new stills and 10 expected matches. The labels were written before any matcher ran, and thresholds were chosen on development and validation only. Automatic placements and the review list are scored separately. **Held-out-3, first run:** hybrid precision 0.50 (2 of 4), recall 0.20 (2 of 10), and 9 of 10 placed or offered for review. Embedding-only: precision 0.67 (4 of 6), recall 0.40, and 5 of 10 with review. Keyword-only: 1 of 1, recall 0.10. Two of the wrong placements are arguable but stay wrong under the fixed labels: a wrestling still for children wrestling at home, and a high-school still for “schools are a place where children learn”. **Development and validation, current thresholds:** precision 0.78 (7 of 9), recall 0.39. Two ideas were tried and removed. Reranking with the local models failed: on 12 development pairs, qwen3:4b said “does not fit” for all 12 and gemma3:4b “fits” for all 12. A picture written by qwen3:4b for each sentence and matched to the descriptions did not raise precision or review recall on development and validation, and cost several seconds per sentence. The 90% precision and 80% recall target is **not met**. |
| Semantic B-roll, earlier Qwen rating design (2 clips, 6 Gemma-described stills each) | Gemma describes the stills afresh on each run, so results vary. In the final run on the navy clip, the spring-festival photo was placed over "our spring festival" (correct). The chart, held at confidence 0.55, and the ship photo, at 0.35 over "ship tours", were listed for review and not inserted. In the run before it, the chart was placed over "food, entertainment" (wrong: Gemma had described it with those words). On the NIOSH clip nothing was placed in either run. The expected matches there (laboratory with research, classroom with teaching) need meaning that neither Qwen 3 4B nor word matching supplies. In earlier designs, Qwen 3 4B rated every phrase 0 or picked phrases at random, so its links can no longer place B-roll on their own. |
| Graphics on real footage (navy, 4 graphics) | Calendar, counter, letter-split kinetic text and a second calendar, each on its transcript word. With the face at 31% from the top, the counter and text moved to 46%, and both calendars shrank to 63–65% to fit between the face and the captions. A frame review showed all four clear of the face and captions. Rendering the two new graphics took 38 s. |
| Behind the presenter and body avoidance (12 December 2026, navy and wikimania) | Finding the presenter took 14.2 s on navy and 17.2 s on wikimania. A "YOKOSUKA" kinetic title set behind the presenter in a 9:16 fill render stayed behind both speakers across a jump cut, with the speakers' pixels unchanged (frame review). In a 16:9 fit render of navy, the counter moved to 14% across and 2% down and shrank to 70%, and the kinetic text moved to 4%, 2% and shrank to 60%, both clear of the body (frame review). On wikimania the presenter fills the frame, so the counter kept the least-overlap position and the plan reported the overlap. Stamp, click and map each rendered in 14–17 s with HyperFrames. |
| Component renders (12 types, 960 × 540 alpha WebM) | 12 of 12 visible mid-way and faded out by the last frame. Renders with one and two workers agree within VP9 noise (mean difference at most 0.1 of 255), so frames do not depend on render order. 14–34 s each. The visual review caught and fixed mid-word wrapping, an oversized counter and a clipped like badge. |
| Split screen (navy, ship still over "ship tours") | The presenter moved into the top half, centred at 32% from the tracked face (7 of 7 samples), and the ship filled the lower half under the captions for 3.4 s. Before and after, the frame was unchanged. A 5.4 s range rendered in 56 s. |
| Split-screen slide (navy, chart still, 12 December 2026) | In a 9:16 preview, the chart rose from the bottom edge between 9.34 s and 9.74 s while the presenter half glided up from 32%. It held under the captions, then slid back out before 11.1 s. Frames at 9.45, 9.55, 9.75, 10.2 and 10.9 s showed each stage. |
| Beat tracking (12 December 2026) | Synthetic beds (10 tempos from 72 to 170 BPM, with snare, sparse hats, noise or 4% drift): all 10 tempos correct, mean beat F-measure 0.994 (70 ms tolerance). Pulse confidence was 0.85–0.98 on these beds and 0–0.26 on white and pink noise, a held chord and speech, so none of the negatives would snap. On a development set of 16 licensed Kevin MacLeod excerpts (CC BY 4.0), 8 tempos were exact and 12 were within a metrical octave. On a **held-out set of 14 other excerpts**, scored once after freezing: 10 exact and 12 within an octave. 8 cleared the 0.35 minimum, and all 8 of those were within an octave. Reference tempos come from the composer's catalogue. |
| Beat sync on real footage (navy, *Delay Rock*, 112 BPM, confidence 0.67) | Without beat sync, the four cuts sat 161–201 ms from the nearest beat. With it, two cuts moved into their pauses onto the beat and a third followed onto a beat (3, 6 and 0 ms). The fourth stayed 135 ms off for lack of pause. The counter graphic started on a beat, and no word was clipped or removed. In the rendered preview, scene changes fall at 10.167 s and 17.7 s, the aligned cut times. |
| Region marks on real footage (navy, 9:16, 12 December 2026) | Four requests, each with a box drawn on the frame, all resolved by rules without the model: "Move this down" over the counter moved it from the top to the lower part of the frame. "Make this smaller" shrank it to 75%. "Move this" over the lower captions moved them to the upper third. "Remove this" over the chart B-roll removed it and cut no words. Frames from before and after renders at 16.2 s and 10.2 s show each change. |
| Sound mix (navy, synthetic chord bed) | Medium ducking lowered the music 9.4 dB during speech and 7.8 dB in short pauses. A −16 LUFS / −2 dBTP target measured −16.0 LUFS and −2.0 dBTP. Audio and video start and end together, the voice and music stems were written, and the export took 90 s. This run found and fixed a limiter setting that had raised every earlier master's peak to 0 dBFS. |
| Sound mix revalidated (navy, licensed music) | With "Carefree" by Kevin MacLeod (CC BY 3.0) as the music bed at the default levels: −16.3 LUFS and −1.7 dBTP (ceiling −1.5), no clipped samples, voice 9.6 dB over the music during speech, sound cues level with the voice (−0.1 dB), and music ducked 9.6 dB. The stems sum to the master with correlation 0.97 at 0 ms lag, and two renders were bit-identical in audio and video. Over Kokoro narration, the music ducked 15.5 dB under speech and recovered to 1.8 dB in pauses. This run fixed a 5 ms limiter delay, an end-of-stream race that made the last 90 ms differ between renders, and a 0.1 dB overshoot of the ceiling after AAC encoding. These are automated measurements only; nobody has listened yet. |
| Caption measurement | Wikimania's burned-in captions: lower, band 70.3–72.0% of the height, in 81% of frames, confidence 0.61 ("bright strokes"). The three clips without captions: "none", confidence 0.90–0.93. On a synthetic matrix of 225 clips (5 backgrounds, 3 positions, 3 sizes, 5 caption styles), 221 were correct (98%); the four failures are low-contrast text on a gradient. |
| Style from a real reference, reused | A style measured from the Wikimania captions and pauses (lower captions, margin 538, cut pauses over 0.37 s) was applied to two other projects, and approved feedback (caption size 84) carried into the second. On these very different sources, the colour grade reached its limits (saturation ×2.5), so check a graded preview. |
| Screenshot | Wikipedia main page: HTTP 200, 33 requests, 0 blocked, provenance with SHA-256. |

Run it with `.\.venv\Scripts\python.exe tests\acceptance_real_footage.py` after placing the clips and stills listed in `.local-runtime/fixtures/real/provenance.json`. It needs `STUDIO_LOCAL_INFERENCE=1`, Ollama with qwen3:4b and gemma3:4b, the approved YuNet model and HyperFrames.

### Synthetic fixtures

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

**Requirement, B-roll, screenshots, tracking and snapshots (Slice 4, before the real-footage work).** Run on 11 December 2026 with Qwen 3 4B and Gemma 3 4B through local Ollama, on the synthetic talking-head fixture plus three synthetic stills. The real-footage results above supersede these.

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

- Transcription and cut accuracy are scored on synthetic speech only. Real-footage runs show plausible transcripts, but no reference transcript was scored.
- Mistake detection is rule-based. It covers restarts, repeats, fillers and unheard words, not factual or semantic mistakes.
- Requirements and revisions in clear wording are resolved by code and were reliable on real footage. Freer wording depends on Qwen 3 4B, which is often wrong: it misses clauses, picks the wrong action and contradicts itself. Validation refuses what it can check and lists every clause it could not carry out, but a wrong operation that stays inside the target sentence (for example cutting more words than asked) is only caught by your review.
- Semantic B-roll misses most matches automatically on unseen footage (new held-out precision 0.50, recall 0.20), far short of the 90% / 80% target. The review list holds most of them: 9 of 10 were placed or offered for review. The approved 4B models cannot rerank candidates; an image-text embedding model or a cross-encoder reranker would need your approval. Uncertain matches go to review rather than the timeline, and descriptions and tags you write help more than vision-model descriptions.
- A free-form revision that names no supported change gets a question back, and an unsupported one (music, speed, fonts, transitions, translation, voice, framing, reordering) is named as unsupported. Neither changes anything. On unseen wording about 1 request in 25 still changed the wrong thing on first run, so review each proposal.
- With several faces, the presenter is the largest face seen longest, or the one nearest your point, not the person speaking. Active-speaker detection is not implemented.
- Following the presenter in a vertical crop of landscape footage cuts off the source's own on-screen graphics, such as lower-third name titles. Use **Centre** or **Fit** framing when those must stay visible.
- Caption measurement misses low-contrast text on gradients, and confidence below 0.5 leaves the position to you or the vision model's note.
- Cut frequency is measured and shown, but cuts in a talking-head edit come only from pauses, retakes and your requests.
- Screenshots capture public HTTPS pages only, without login. You confirm the rights and platform terms.
- Mix levels, ducking and stems are measured automatically on licensed music and real speech, but no human listening test has been run.
- Graphics avoid hands and body only through the person matte. A raised hand far from the body that the matte misses is not avoided, and with a presenter filling most of the frame the graphic keeps the least-overlap spot (the plan names the overlap). The matte's edges flicker on fast motion and soft hair (see the [presenter guide](v10.1/presenter.md#limits)).
- Split screens have two panels and a cut or slide transition. Wipes and more panels are not available.
- Avatars, lip sync, voice cloning, cinematic animation, generative video and Story Audit integration are not part of this preview. See the [capability ledger](v10.1/status.md#auto-video-editor) and the [plan](v10.1/auto-editor-plan.md).
