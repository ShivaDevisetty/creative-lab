# Creative Lab V10.1 capability status

V10.1 Preview 1 starts from GitHub `main` at `8e9e84b`, the verified V10.0 Preview 2.

| Verified | Partial | Blocked | Unimplemented | Total |
| ---: | ---: | ---: | ---: | ---: |
| 40 | 121 | 9 | 0 | 170 |

The [machine-readable ledger](capabilities.json) gives every numbered item an implementation scope, evidence references and remaining acceptance work. Blocked items also name the required engine, weight or approval. See [verification](verification.md) and the [source review](source-review.md).

## Local AI and planning

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| A01 | verified | Complete local text inference and measured runtime output. | — |
| A02 | partial | Task profiles and capability-aware request settings. | Cancel and budget enforcement across every engine remains open. |
| A03 | verified | Installed Ollama models, role dropdowns, persisted advanced profiles and tests. | — |
| A04 | partial | Measured installed Qwen and Gemma text and image profiles. | Repeatable benchmarks across the requested full task matrix are open. |
| A05 | partial | Qwen defaults for planning and writing, and Gemma for visual references. | Full task and profile coverage is open. |
| A06 | verified | Structured opt-in Qwen planning with deterministic engine eligibility checks. | — |
| A07 | partial | Original prompt, revisioned plan, alternatives and configurable previews persist. | Fully general model-derived constraints and every pipeline override are open. |
| A08 | partial | Installed model discovery, eligibility, preferences and measured inference telemetry. | Cross-engine saved pipelines and comparable benchmarks are open. |
| A09 | partial | Ollama/local image coordination, resource gates, unload and queue staging. Transcription uses the GPU only with 1.2 GB free VRAM and records any CPU fallback. | Unified reservations and peak GPU/RAM measurements across all engines are open. |
| A10 | partial | Loopback and cloud-off checks, authenticated project routes and bounded requests. | Independent process-wide egress enforcement is open. |
| A11 | partial | Shared local project formats and CLI with Codex, Claude and Gemini instructions. | External assistant clients and intentional handoff remain user-operated. |

## Animated film

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| F01 | verified | Timed one-idea outline, browser and animate CLI, 30-second defaults and configurable shots. | — |
| F02 | partial | Editable goal, obstacle, response, payoff, guided outline and model draft. | Template-specific causal checks and plot analysis are open. |
| F03 | partial | Frame-accurate planned timing, place, action, pose, consequence, sound and state. | Semantic next-beat and physical shot verification remain manual. |
| F04 | partial | Actual asset preview and recorded observations plus existing measured video analysis. | Automatic extraction of illustration attributes and motion continuity are open. |
| F05 | partial | Editable style bible, reference notes and negative constraints in the handoff. | Source-specific locks inside a generation engine are open. |
| F06 | partial | Ordered reference import, visual review, role approval and turnaround prompt. | Dedicated character variants, generation and keyed expression sheets are open. |
| F07 | partial | Written before/after prop ownership, position and mismatch detection. | Identity version controls, visual counts and stable body proportions require dedicated generation and review. |
| F08 | partial | Separate environment asset and standalone wide plate prompt. | Actual generation, layer authoring and independent day/night variants are open. |
| F09 | verified | Versioned ordered manifest with actual file digest, roles, per-shot scope, observations, provenance, approval and original asset linking. | — |
| F10 | partial | One composed opening or separate opening, identity and environment references, with optional additional rows. | Validated by-engine cast mapping and generated keyframes are open. |
| F11 | partial | Copyable plate prompts and handoff settings with timing, aspect, ordered attachments and readiness guidance. | No executable visual model is assumed. Engine-specific settings require an approved adapter. |
| F12 | partial | Shot-specific opening/closing reference roles, poses and review. | Automatic per-shot frame generation, extraction and cross-shot picture checks are open. |
| F13 | partial | Timestamped master package with ordered references, story, camera, sound, prop state and constraints. | Visual source adaptation and engine-specific compatibility remain manual. |
| F14 | blocked | Approved imported moving footage assembles in the existing worker. | Requires a reference-capable local video engine, weight/license approval and real motion inference. |
| F15 | verified | 2D rig editor: editable polygon and ellipse geometry on a joint hierarchy, eased keyframes with holds, drawing interpolation between redrawn outlines, cycles, planted contacts that move the character, spring follow-through, live preview of the computed frames, saved rig documents and HyperFrames renders (WebM with alpha or MP4) with measured contact slip. | No inverse kinematics or image parts; geometry is edited numerically (click to select, no drag handles). |
| F16 | partial | Twelve prompt, movement and framing presets with real plate output. | Separate layers, parallax, configurable paths and true viewpoint changes are open. |
| F17 | partial | Native audio, silent export or authorized music mix. | Editable stems and event-derived cue timing are open. |
| F18 | partial | Frame totals, props, cut warnings, picture playback and separate approval. | Visual, performance, weight, landing and identity checks remain manual. |
| F19 | partial | Project versions, prompt package, continuity report and 1080p playable film. | Dedicated archived plate packs, art variants and timed audio cue sheets are open. |

## Cinematic cameras

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| C01 | partial | Lateral pan over a single plate. | Independent foreground and background elements remain open. |
| C02 | partial | Proportional push-in with fixed focus. | Adjustable focus target and detailed character checks remain open. |
| C03 | partial | Shoulder framing guidance and real lateral plate test. | Independent foreground/subject layers remain open. |
| C04 | partial | Eased lateral whip preset and real plate motion. | Smear artwork, blur and timed action payoff remain open. |
| C05 | partial | Lateral profile tracking preset. | Contact cycles and separate layer scroll remain open. |
| C06 | partial | Curved 2D viewport path. | Drawn viewpoints and configurable keyframed architecture remain open. |
| C07 | partial | Low-angle framing renders the supplied foreshortened plate. | Controlled move and physical landing remain open. |
| C08 | partial | Plate scales forward with viewport bob. | Separate foreground layers and physical subject constraints remain open. |
| C09 | partial | Arc framing preset renders the supplied fixed view. | Supported true arc requires drawn viewpoint sequence or approved motion engine. |
| C10 | partial | Progressive pullback on a plate. | Independent layers and rendered subject-follow geometry remain open. |
| C11 | partial | Two-shot framing and real plate push-in. | Actor interaction remains supplied motion. |
| C12 | partial | Upward viewport translation with pullback. | Multiplane separation and timed wide hold remain open. |

## Talking-head motion and editing

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| T01 | verified | HyperFrames 0.10.35 pinned and isolated with telemetry off and a required CSP. Studio renders only its own generated compositions with escaped text as a queued job. Cancelling killed the process tree and left no partial file. Alpha WebM renders composite in the timeline. | — |
| T02 | verified | Inter and Inter Tight (SIL OFL 1.1, vendored with licences) for rendered graphics, plus Arial, Georgia and Impact; kinetic text by word or letter with blur, stagger, easing and hold, rendered with HyperFrames and placed on real footage. | — |
| T03 | verified | Split-text kinetic typography (word or letter, words never broken across lines), optional blur, stagger 0.01-0.4 s and smooth, snappy, bounce or linear easing, as editable properties rendered by HyperFrames. | — |
| T04 | partial | Ten talking-head scene presets (stat callout, date callout, viewer question, headline hit, key phrase build, feature switch, progress meter, quick comparison, topic orbit, background waves) that fill a component's properties and timing; geometry (box), easing and every property stay editable, with entrance animations and a fade-out on leave. | Saving your own presets and choosing separate enter and exit transitions are open. |
| T05 | partial | Frame-timed RGB-split glitch text with three intensities, rendered deterministically (stepped CSS keyframes). | A presenter reveal preset (masking the presenter in or out) is not built; the segmentation it needs is now available (T11). |
| T06 | verified | Plate framing and deterministic moves export rendered previews. Presenter anchors (measured head per frame), timed crop transforms and matched wide/close crops render from the presenter crop sequence. | — |
| T07 | verified | Graphics avoid the tracked face (YuNet) and the caption band, and, after 'Find the presenter', the presenter's body and hands from the person matte inside each graphic's window: moved across or down, shrunk to as little as 60%, or the least-overlap spot with the overlap reported; your own box overrides. Measured on licensed real footage. | Hands the 192x192 matte misses (thin or fast, far from the body) are not avoided; no dedicated hand landmark model is approved. |
| T08 | verified | Comment cards, toggles, stamps (slam and settle, rectangle or circle) and click scenes (cursor glide, press ripple, label change), timed to transcript words with schema-generated property forms and presets. | — |
| T09 | verified | Counters from start to end with eased stepping, decimals, prefix, suffix, label and locale grouping (en-US, en-GB, de-DE, es-ES, fr-FR, hi-IN lakh, ja-JP), tied to a transcript word and rendered on real footage. | — |
| T10 | verified | Orbit, phone mockup, calendar, battery, before/after wipe, bar chart, waves and an animated map (route drawn between up to six dropping pins over a grid or a project image), layered as transparent HyperFrames renders; every frame renders independently of worker order. | — |
| T11 | verified | Presenter segmentation without a green screen (PP-HumanSeg, Apache-2.0, CPU): temporally stabilised matte, transparent presenter layer plus saved lossless matte, text (any HyperFrames text component) rendered behind the presenter in the Presenter tool and in Auto Video Editor exports (cut for cut), timed rectangle corrections, per-frame reports; measured on licensed interviews and covered by browser tests. | Mattes are 192x192 scaled up, so hair and fast hands stay soft; corrections are rectangles, not brushes. |
| T12 | verified | Split-screen layout on any B-roll placement, with a cut or an eased slide transition (the asset slides in from its edge while the presenter half glides into place), editable in the placement list, rendered identically in preview and export: presenter half cropped around the tracked face, asset half under the captions, timed to the spoken words. | Wipes and more than two panels are not built. |
| T13 | partial | Keyword cards, zooms, cues and the twelve graphic components are placed at measured, remapped word times and follow the speech through cuts (a cut start word moves to the next spoken word, with a note); each graphic's entrance gets a pop cue within the shared spacing and cap. | Multi-component scenes are authored one graphic at a time. |
| T14 | partial | Existing media sequencing, trims, caption and audio tracks remain functional. | Overlapping video tracks, effects, interchange, full undo/redo and track controls are open. |

## Avatar, keying and speech

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| V01 | blocked | No authorized/runnable local avatar engine was adopted. | Requires a reviewed avatar engine, approved identity inputs/weights and actual inference evidence. |
| V02 | verified | Measured full-body, medium, close-up and custom crops from the head (top to neck) and body bounds in every frame, smoothed over about a second, anchored to keep the head in view, rendered as a shot sequence with eased transitions on 9:16, 4:5, 1:1 or 16:9; per-keyframe crop rectangles, per-shot bounds, scale and frame-limit share and the coordinate mapping are saved with the render. | With several people the highest head is framed; others need a custom crop. |
| V03 | blocked | No local avatar line-generation and batch continuation. | Depends on a working authorized avatar engine and verified identity/voice continuity. |
| V04 | partial | RGBA PNG, selectable key color, softness, despill, and decoded-alpha/browser checks. | Manual cleanup, edge recovery and separate floor-shadow extraction are open. |
| V05 | partial | Transparent VP9 WebM with bounded clip length and sampled alpha checks. | Temporal stabilization, separate shadow matte and per-edge tracking are open. |
| V06 | partial | Actual background replacement with foreground alpha on three export canvases (chroma key), plus automatic non-chroma presenter mattes, a transparent presenter layer and text-behind-presenter layers. | A one-step background replacement from the segmentation matte and mask tracking beyond timed rectangles are open. |
| V07 | partial | Faster Whisper 1.2.1 with the approved small model in an isolated environment; word timestamps refined against measured silence. Synthetic English fixture: 1.6% WER, 96.7% of word starts within 150 ms, 3.4 s on the RTX 4050. | Acceptance on human-recorded speech, accents and noisy rooms remains open. |
| V08 | partial | Speech-aware trim: cuts only measured silence between kept words, protects ranges and kept words, frame-aligns and reports clipped words. Editable retakes and pauses. | Deliberate hold authoring and real talking-head footage acceptance remain open. |
| V09 | partial | Word timestamps are remapped through every cut and verified by transcribing the final render again (0% WER on the kept script). | A hold map editor remains open. |
| V10 | verified | Kokoro-82M local narration: script to sentences, 28 US/UK English voices, speed, per-sentence takes with regenerate and preview, mastering, Faster Whisper alignment and WER, captions, timeline and film insertion, cancellation. English only; out-of-dictionary words are skipped and flagged (inline pronunciations supported). | — |
| V11 | blocked | No consent-based active lip-sync and alignment runtime. | Requires an authorized working model, timed words and mouth/audio evidence. |
| V12 | partial | Existing Writing Studio can use the configured local model. | Dedicated timing-driven voice script template and validation are open. |

## Sound and finishing

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| S01 | verified | Voice, music and effects buses with independent levels, per-track fades, cue deduplication by content, and cues anchored to word and motion events with a reason each (at most 12). | — |
| S02 | partial | Seeded procedural cues and separate 24-bit WAV stems per bus with SHA-256. | A wider sound palette and human listening checks are open. |
| S03 | verified | An events map from emphasized words to zooms, cards, heading, B-roll and sound cues with output and source times. Emphasis can be chosen automatically from measured evidence with the reason shown. On real footage the map placed 3 presenter-centred zooms, 4 cards, 6 cues, a heading and B-roll in an approved export. | — |
| S04 | verified | Measured LUFS, dBTP and range; loudnorm mastering to a chosen target under a true-peak ceiling with a measured correction pass (within 0.5 LU) and 0.3 dB codec headroom; revalidated with licensed music and real speech: -16.3 LUFS, -1.7 dBTP, no clipping, bit-identical repeat renders. | — |
| S05 | partial | Existing FFmpeg look and grading controls remain available. | Requested enhancement sequence and adjustable grading and skin checks are open. |
| S06 | partial | Presenter segmentation (PP-HumanSeg, Apache-2.0) reviewed, approved, installed and tested on real footage. | Real-ESRGAN and Practical-RIFE were reviewed and held: the Real-ESRGAN weights are trained on DIV2K (academic research only), and the Practical-RIFE weights come from an unpinned Google Drive source (the verifiable ncnn build is 431 MB). Approving either is your decision; artifact tests follow approval. |
| S07 | verified | Studio-authored HTML compositions rendered by pinned HyperFrames under a required content-security policy, strict outside-file refusal and isolated headless Chrome; seekable ranges, per-frame comparison (execution.compare_frames) and measured determinism, preview/export agreement and cancellation. | Frames are near-identical rather than bit-identical across worker counts (encoder and rasteriser differences under 0.1% of pixel range). |
| S08 | partial | H.264/AAC, transparent intermediates, three canvases, actual stream/frame validation and an approved 1080 × 1920 Auto Video Editor export. | Audio-only lossless stream copy and the full custom delivery matrix are open. |
| S09 | partial | Project drafts, revision lineage, queue artifacts, document bundles and per-bus stems with hashes beside each export. | Voice/hold maps and redistribution checks per export remain open. |
| S10 | verified | Measured beat tracking with pulse confidence, confidence-gated beat snapping of cuts (inside their pauses) and effects, measured audio paths, pause reports and sidechain ducking of music under the voice (9.4 dB measured at medium). | Gentle or rubato music often falls below the confidence minimum and is left unsnapped; metrical-octave and 3:2 tempo errors remain on some real tracks (12 of 14 held-out within an octave). |

## Story Audit

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| D01 | verified | Project workspace, canonical skill, local CLI, and date/observation/format filters. | — |
| D02 | partial | Validated CSV/JSON, duplicate IDs, provenance, optional metrics and timed transcript JSON. | Header mapping, SRT/VTT joining and video ingestion are open. |
| D03 | partial | Ordered actual source timestamps are retained and used in evidence. | Batch automatic transcription and quality editing are open. |
| D04 | partial | Ranked cohorts, time and content comparability, denominators, tables, ranges and medians. | Distribution graphs, uncertainty and controlled confounder weighting are open. |
| D05 | partial | Opening evidence, question patterns and source timestamps when supplied. | Measured retention curves, story/pacing taxonomy and multi-stage narrative comparison are open. |
| D06 | partial | New deterministic Story Audit and existing content tools remain callable. | Integrated reusable hooks, beat sheets and brand-profile stages are open. |
| D07 | partial | Evidence-conditioned optional local rewrite and persisted editable before/after scripts. | Formal diff, brand variants, beat-sheet export and model evaluation remain open. |
| D08 | blocked | Actual CSV/JSON import works locally and remains the default; signed-in analytics requirements reviewed per platform. | Each platform needs an app, OAuth consent and review created by the account owner (YouTube Analytics API, Instagram insights, TikTok Display API); no connector can run or be verified without them. |
| D09 | partial | Cohort comparison and script reopen in Chrome; JSON evidence timestamps and rejected invalid inputs in Python. | Richer findings, retention and source acquisition are open. |

## Integration, workspace and security

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| I01 | partial | Existing V10 inventory retained. Companion materials and selected upstream reviewed. | Full source and transitive license reassessment of upstream registry remains open. |
| I02 | partial | Animated Short Film, reference management, plate camera library, finishing and Story Audit are functional. | The requested avatar, speech-driven motion and sound design studios remain open. |
| I03 | partial | Versioned typed film and audit manifests, source fingerprints and existing queue artifacts. | Fully generalized typed DAG, masks, stems and restartable caching remain open. |
| I04 | partial | Existing prompt resources, canonical skills and film prompt export. | General standalone prompt versioning and executable presets are open. |
| I05 | partial | Writing Studio 'Remove AI writing patterns': twelve patterns adapted from blader/humanizer (MIT) found locally, local rewrite, and a before/after fact check that blocks use when facts, names, links, commands, citations, sources, negation or certainty change; measured on an original labelled dataset (held-out 50/50 faulty blocked, 0/8 safe blocked) and 21 real drafts (4/5 unsafe blocked, 0 false blocks). | Meaning changes that keep the facts (a changed verb, 'optional' -> 'do have to') pass the lexical check; a semantic check is open. |
| I06 | partial | Provider/model discovery and settings, V10.1 status linked from About, and Doctor readiness for the local transcription, download and composition engines. | Expanded guarantees and benchmark filters remain open. |
| I07 | partial | Shared themes, commands, accessibility controls and new desktop-first workspaces. | Editor-wide resizing, undo, large-project performance and full manual accessibility are open. |
| I08 | partial | Loopback, authenticated sessions, bounded typed input and approved source snapshots. | Process sandbox for authored HTML/JS and full external engine review remain open. |

## Auto Video Editor

New IDs from the [consolidated plan](auto-editor-plan.md). See the [Auto Video Editor guide](../auto-editor.md).

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| AE01 | partial | Guided Auto Video Editor with footage, pacing preset or personal style, analysis, editable plan, preview, explicit approval and export. The creative requirement is split into clauses; clear wording (pace, captions, timestamp ranges, named sentences, emphasis, B-roll, effects) is resolved by code and the rest by local Qwen3, then every operation is resolved against transcript sentences, timestamps and assets and validated. Each clause is shown as applied, partly applied, rejected or not interpreted before you apply it. On real footage 21 requirements pass all 67 checks; held-out sets passed 15 of 21 and 14 of 15 on first run. | Requirement wording still depends on the 4B model; the same requirement can be applied fully or partly on different runs. Each clause's status is shown before you apply it. |
| AE02 | verified | Rotation metadata and the legacy rotate tag are read; manual rotation, fill/fit framing and portrait, landscape or square output. | — |
| AE03 | partial | Restarted-sentence retakes, stutters, filler words and unheard words, each with transcript text, timestamps and rule evidence. | Semantic mistake detection and acceptance on human-recorded footage remain open. |
| AE04 | verified | Suggestions are toggled, protected or added as manual cuts in a revisioned edit with archived versions, conflict checks and an approval reset on change. | — |
| AE05 | partial | Measured cuts per minute, shot length, pauses, luma, saturation and contrast spread across references with a rights basis. Burned-in caption position, band edges, coverage and a confidence are measured from pixels with two channels (changing edges, bright strokes) and set the style's caption position and margin only at confidence 0.5 or more; Gemma notes stay labelled inferred. 221 of 225 synthetic caption variants and the real Wikimania captions (lower, 70-72%) were measured correctly; a style from that reference was reused in two projects with feedback. | Low-contrast captions on gradients are missed; acceptance on more real edited references. |
| AE06 | verified | Named workspace styles with a Markdown guide and skill front matter, machine-readable parameters, archived revisions and rollback. Applying a style sets pacing and captions and a measured eq grade; the acceptance render moved luma and saturation more than 90% of the way to the target. | — |
| AE07 | verified | Settings from an approved edit are saved to a style only on request, with a note and a diff. One style learned from two projects in turn and a third project reused both lessons, while earlier projects kept the revision they used. | — |
| AE08 | partial | Described project images, videos and authorized page screenshots are matched to transcript phrases by hybrid retrieval: local nomic-embed-text v1.5 similarity between each phrase (with its neighbouring phrases as context) and the asset's description, tags, talk topics inferred once per description by the local writing model, and meaningful file name; its lift over the asset's typical similarity in the video; its margin over the next-best asset; shared distinctive words; and a mutual-best rule (only an asset's best phrase, where no other asset is closer, is placed). Embeddings and topics are cached per project. Each placement shows its confidence, evidence and up to three alternatives you can swap in; uncertain matches are listed for review, never inserted; video assets must outlast the words they cover. Keyword-only matching stays available. Benchmarked on development, validation and a new held-out set. | Measured far below the 90% precision / 80% recall target: on new held-out clips, 2 of 4 automatic placements were correct and 2 of 10 expected matches were found, though 9 of 10 were placed or offered in the review list. The approved 4B models cannot rerank candidates, and per-sentence written pictures did not help, so better automatic retrieval needs an image-text embedding model or a cross-encoder reranker, which would need your approval. Descriptions and tags you write help most. |
| AE09 | verified | YuNet presenter tracking with track linking, gap bridging, multiple-face handling and a manual subject point drives a smoothed, speed-limited follow crop with cuts at shot changes, and zooms up to 1.3x centred on the presenter during their own words. On four real clips the camera moved 0-0.55% of the frame per sample against 0.59-1.4% in the raw detections, a face stayed in the middle half of a 9:16 crop in 100 of 101 samples (3 of 101 centred), and preview and export frames matched. | — |
| AE10 | verified | Keyframe snapshots of the whole edit or around a moment; region marks on a snapshot (graphics, B-roll and captions) verified on real footage; revisions by edit time, original time or quoted words that never change another sentence; free wording split into parts, read by phrase-aware rules (whole sentence when no words are named, stutters, edge fillers, phrases, headings), then one checked model intent; unsupported requests (music, speed, styling, transitions, translation, voice, framing, reordering) are named and vague ones get a question listing the supported operations, with nothing changed; history, undo, redo, rollback and per-sentence comparison. Free-form held-out sets passed 29 of 31 and 18 of 20 on first run, five-outcome scoring. | 2 of 51 held-out requests changed the wrong thing on first run (both fixed); every proposal still needs your review before you apply it. |
| AE11 | partial | The opening sentence, or a local Qwen rewrite, becomes the heading only if every content word and number appears in the transcript. Three Qwen runs were accepted; added numbers and claims are rejected. | The guard checks vocabulary, not meaning; you still review the heading. |

## Original V10 package crosswalk

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| P01 | verified | Baseline branch and SQLite restore checked and regression suite rerun. | — |
| P02 | partial | Existing consolidated registry and selected upstream review retained. | Full dependency and license reassessment remains open. |
| P03 | verified | Existing product identity, theme palettes, custom accent and navigation preserved in browser regression. | — |
| P04 | partial | Existing split editor layouts and keyboard/focus controls retained. | General independent panel resizing and undo are open. |
| P05 | partial | Existing local asset importer, safe project paths and new referenced-asset deletion checks. | Collections, tags, usage graph and virtualization are open. |
| P06 | partial | Shared local contracts and three assistant instructions. | Verified live Claude and Gemini sessions require their locally configured clients. |
| P07 | partial | Real model configuration, inference and results verified for installed models. | Full model/provider and task matrix is open. |
| P08 | partial | Exact prompts, validated model and deterministic choices persist. | Comprehensive open-ended brief extraction remains open. |
| P09 | partial | Existing deterministic renderer eligibility. | Feedback-driven weights and evaluated rankings are open. |
| P10 | verified | FFmpeg Fit/Fill, compatible variants and editable timeline handoff retained. | — |
| P11 | partial | Existing project manifest, immutable render snapshots and versioned film documents. | General external planner imports and restartable stage graph are open. |
| P12 | partial | Existing local reference analysis and optional image model, plus guarded yt-dlp reference acquisition: HTTPS, public addresses only, no cookies or playlists, size and duration caps, a rights basis and a provenance record. Personal styles measure cut rate, pauses and colour across references. | Pixel-level caption and typography measurement remain open. |
| P13 | partial | Editable style bible, look controls and separate rendering settings. Auto Video Editor styles compile into pacing, captions and a measured colour grade. | Free-form interpretation across all renderers remains open. |
| P14 | partial | Local writing inference and editable revisions. | Formal semantic comparison and reviewed Humanizer workflows are open. |
| P15 | partial | Existing measured local video paths. | Runtime integration with third-party real-video tools and rich annotations are open. |
| P16 | blocked | Motlab reviewed at bb640f5 (licence, runtime, formats) with a recorded decision. | Not adopted: its scenes are agent-written JavaScript (generated code execution) and the verified HyperFrames engine already meets the requirement; revisit only for a requirement HyperFrames cannot meet. |
| P17 | partial | Existing graphic/SVG editor and raster outputs. | Full professional vector/canvas editing and interchange remain open. |
| P18 | partial | Existing editor and FFmpeg timeline retained. | Track overlap, crossfades and interchange are open. |
| P19 | verified | Measured audio and pause report, existing waveform editing, word-safe automatic trimming and beat automation: cuts and effects placed on confident music beats. | — |
| P20 | partial | Word-by-word ASS captions with a highlighted spoken word, remapped after trimming and editable in Video Editor; final re-transcription matched 100% of 53 checked boundaries within 150 ms. | Human-recorded footage acceptance and kinetic caption presets remain open. |
| P21 | partial | Waveform editor, real loudness reports, voice/music/effects buses, ducking, mastering targets and stems. | Editing individual cues on a timeline is open. |
| P22 | verified | Timeline beat measurement with tempo, per-beat strength and overall confidence, and beat alignment of cuts and effects gated by that confidence, scored on synthetic and held-out licensed music. | Tempo is wrong by a metrical octave or 3:2 on 2 of 14 held-out tracks. |
| P23 | partial | Existing procedural motion renders and new plate tests. | Safe authored scene/keyframe runtime is open. |
| P24 | partial | Editable film plans, character/reference handoff and actual assembly. | Character rig, active generation and verified speech remain open. |
| P25 | partial | Existing advertisement engine selection and shapes/brand elements retained. | Complete configurable ad demo and production acceptance are open. |
| P26 | partial | Existing Open-Higgsfield discovery and review gates remain intact. | Licensed inference and weight-specific enablement remain open. |
| P27 | blocked | Actual motion footage can be imported and assembled. | Video model and verified generation adapter remain open. |
| P28 | blocked | Imported footage remains usable. | Verified avatar generation, consent and editor remain open. |
| P29 | blocked | Existing local speech contracts retained. | SadTalker and MuseTalk were reviewed and held: both animate a real person's identity (consent needed) and pull further weights that need their own licence review; local image generation is a 4-23 GB download awaiting your choice. |
| P30 | partial | Chroma-key and real background replacement. | Restoration and interpolation are held for your decision (Real-ESRGAN training-data terms; Practical-RIFE source and size). Presenter segmentation is available through PP-HumanSeg (T11). |
| P31 | partial | Existing workflow graph and new typed film/audit specs. | General artifact ports and restartable use across studios are open. |
| P32 | partial | Existing storyboard and new written shot continuity. | General canvas, layers and linked timeline views remain open. |
| P33 | partial | Existing editable 3D example remains reachable. | Mesh import and verified Blender render remain open. |
| P34 | partial | Existing editable data visualizations remain reachable. | CSV, animated exports and source tracking remain open. |
| P35 | partial | Existing social layout, aspect and feed tools retained. | Current channel policies and full asset variants remain open. |
| P36 | verified | Existing actual media variations and comparable output regression. | — |
| P37 | verified | Real configurable rendered previews and playable media regression. | — |
| P38 | verified | Synchronized playback, time-range annotations, keyframe snapshots, region marks on a frame (graphics, captions and B-roll), sentence- or timestamp-specific revisions, history, undo, redo, rollback and revision comparison, verified on real footage with rendered before and after frames. | — |
| P39 | verified | Compatible look, audio, video and caption combination and rerender regression. | — |
| P40 | partial | Current project packages and skill prompts preserved. | Cross-project pipeline presets and exchange are open. |
| P41 | partial | Existing prompt registry and revisioned film handoff. | Standalone prompt revisioning and generic execution remain open. |
| P42 | partial | Canonical local project skills and companion source review. | Full skill-pack review and source-by-source tests are open. |
| P43 | partial | Ollama role/model settings and measurements, plus measured Faster Whisper CPU (7.9 s) and GPU (3.4 s, 795 MB peak VRAM) transcription of a 30 s fixture. | Full performance and hardware matrix is open. |
| P44 | partial | Existing registry and source metadata, plus pinned lock files, licences and versions for Faster Whisper, CTranslate2, yt-dlp, HyperFrames and the small model revision. | Complete transitive terms and general runtime provenance remain open. |
| P45 | partial | Existing local model coordination retained. | Full VRAM reservations and contention benchmark are open. |
| P46 | partial | Queue staging, cancellation and retry, plus source-fingerprinted finishing reuse. | Resumable stage cache across every workflow is open. |
| P47 | partial | Fixed media readers, typed boundaries and available supply-chain scans. | All optional dependencies and model license reviews are open. |
| P48 | verified | Relevant installed project skills consulted and actual browser workflows exercised. | — |
| P49 | partial | Existing automated axe and appearance/keyboard evidence. | Manual assistive-tech and editor-scale performance matrix are open. |
| P50 | partial | New camera, media, audit and film regressions plus existing workflow tests. | Full advanced engine and preview/editor parity matrix remains open. |
| P51 | partial | Updated README, real workflow screenshots and current release limitations. | Documentation for pending engines and studio paths remains open. |
| P52 | partial | Versioned acceptance ledger, release verification and GitHub workflow artifacts. | This preview leaves separate V10.1 acceptance items open. |

## Acceptance tests

| ID | Status | Delivered scope | Remaining acceptance work |
| --- | --- | --- | --- |
| E01 | partial | Local isolated Windows build, SQLite backup restore, existing-tool verification and stale Windows PATH refresh for FFmpeg. | Fresh OS bootstrap and cross-platform manual validation are open. |
| E02 | partial | Real installed model integration and existing controls/tests retained. | Full ad/film prompt matrix, malformed responses, restarts and resource contention matrix are open. |
| E03 | partial | Edited shot planner, guided and optional local AI outline, approved references, timestamped prompt and CLI. | Automated plate generation, engine mapping and detailed visual continuity are open. |
| E04 | partial | Twelve genuine plate renders and an actual 12-shot, 60-second 1080p assembly using synthetic imported motion. | Reference-controlled actor motion, on-twos and event-timed sound remain open. |
| E05 | partial | An editable talking-head reel on real footage: word-tied graphics placed clear of the face and captions, zooms, cards, captions, a ducked music bed, voice clean-up, -16 LUFS / -2 dBTP master and stems, exported at 1080 x 1920. | A human listening check of the mix remains. |
| E06 | partial | Actual still/video keying, decoded alpha, composite and cache reuse. | Floor shadow, robust temporal/matte evaluation and production footage are open. |
| E07 | partial | Approved local transcription with measured word timing on a synthetic fixture. | Consent-based voice cloning and lip-sync evidence remain open. |
| E08 | partial | Browser CSV, cohorts, actual script edit/reopen and Python JSON, timed evidence and invalid/duplicate/mismatched items. | Measured retention and richer uncertainty and story analysis remain open. |
| E09 | partial | Production browser regression exercises real previews, combinations, timeline editing and delivery. | Full interruption recovery, frame/region selection and broader model/fixture matrix are open. |
| E10 | partial | Existing unit and browser coverage regressed; old manifests and output behavior retained. | New advanced editors and interchange coverage remain open. |
| E11 | partial | Actual desktop Chrome workflow tests and existing appearance/keyboard/axe regression. | Manual assistive-technology, full resizing/undo and large-load measurements are open. |
| E12 | partial | Regression checks for project boundaries, local engines, typed paths and initial scan workflow. | Authored-content sandbox, all upstream dependencies and optional weight licenses are open. |

## V11 additions

The same [ledger](capabilities.json) now carries items V11-01 to V11-21 for conversational creation (chat, providers and credentials, typed tools, SDXL images, Wan 2.1 video, reels, revisions, B-roll picture matching, navigation and hardware) and three more statuses: **consolidated**, **removed** and **deferred**. Before V11 the ledger held 40 verified, 121 partial and 9 blocked items; after V11 it held 50 verified, 125 partial, 9 blocked, 4 deferred, 1 consolidated and 2 removed. The V11 quality and acceptance closure added V11-22 to V11-27 (reel length, claims, picture review, logo vectors, performance, preservation) and updated providers, MCP, logos, reels, B-roll, brand kits and enhancement: the ledger now holds 56 verified, 127 partial, 9 blocked, 2 deferred, 1 consolidated and 2 removed. See the [V11 guide](../v11/workspace.md#quality-and-acceptance-closure).
