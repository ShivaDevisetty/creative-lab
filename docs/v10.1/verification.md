# V10.1 verification

Baseline `8e9e84b9ee78fc870b3b1aa394c4fa6ec1037309` on GitHub `main`. Release checks use isolated project and queue databases, except when confirming health of the live local portal. The existing SQLite database passed a backup and in-memory restore. All 43 copied project documents matched their originals after deployment, and the live Studio still listed 18 projects.

| Workflow | Evidence |
| --- | --- |
| Animated Short Film | Chrome created a project, imported media, rejected a missing-reference handoff, approved a source plate, generated a timestamped package without queueing a job, and submitted an approved FFmpeg export. The downloaded MP4 decoded to 1920 × 1080, 24 fps, 48 video frames with an audio stream. |
| Camera and assembly fixture | The Python suite rendered all twelve plate presets at 960 × 540, 24 fps. It also assembled twelve five-second shots with an explicit written prop transfer. FFprobe confirmed 1920 × 1080, 1,440 frames and a 60-second duration. The test uses synthetic imported moving footage. |
| Compositing | Chrome requested a still and clip key, downloaded RGBA PNG and VP9 WebM, verified foreground and background values after alpha decode, and checked a 720 × 1280 composite against a distinct blue backdrop. It also verified reuse of the same unchanged key job. |
| Sound | The verified 2.5-second test file measured −22.24 LUFS and −17.36 dBTP. Its measured quiet interval begins at 1.399977 seconds and reaches the end of the source. |
| Story Audit | Browser CSV import produced comparable cohorts and kept the edited script after reload. Python verified timed JSON evidence, observation filtering, duplicate/invalid input rejection and audit revision recovery. |
| Existing workflows | Python and Chrome regression suites cover project assets, appearance and navigation, local render/export, V9 studios, and V10 planner, compare, combine and open-timeline workflows. The project writer was updated after detecting transient Windows contention. |
| Ollama | With local inference explicitly enabled, Chrome verified Qwen3 text, structured engine suggestions, a 240-frame film outline, and Gemma image inference. A repeat run exposed a short rewrite that exhausted its token budget. A validated single-draft response fixed the tested rewrite path. The portable suite skips host-specific inference. See the [Ollama guide](../v10/ollama.md) for configuration. |

[Approved film prompt and render](screenshots/v101-film.png) · [Local Qwen film outline](screenshots/v101-ollama-film.png) · [Keyed foreground and composite queue](screenshots/v101-finishing.png) · [Saved Story Audit](screenshots/v101-story-audit.png)

The tests use original synthetic fixtures. GitHub Actions attaches generated media, probes, screenshots and job evidence to the run for the release commit. [Creative Lab checks](https://github.com/ShivaDevisetty/creative-lab/actions/workflows/tests.yml)

The Windows verification used Python 3.14.7, Node.js 26.9.0, Chrome 158.0.8127.107 and FFmpeg 9.1. The local Ollama run reported cloud disabled and these measured results for the JIT-loaded models on the RTX 4050 Laptop GPU.

| Task and model | Wall seconds | Prompt / generated tokens | Ollama completion |
| --- | ---: | ---: | --- |
| Recommendations with Qwen3 4B | 7.009 | 150 / 41 | stop |
| Reference image with Gemma 3 4B | 9.430 | 319 / 39 | stop |
| Script refinement with Qwen3 4B | 6.906 | 58 / 20 | stop |
| Film outline with Qwen3 4B | 9.053 | 105 / 196 | stop |

The local Python suite passed 52 tests. The portable Chrome run passed all six applicable workflows. The separate Ollama run passed both configuration and installed-model tests.

## Auto Video Editor Preview (slices 0–4)

Every result in this section comes from synthetic fixtures. Real talking-head footage has not been tested, so that acceptance is still pending.

These checks follow the [consolidated plan](auto-editor-plan.md). The fixture is a 32.6-second Windows System.Speech voice over a synthetic test card, with a deliberately restarted sentence. Its source text is the reference transcript, and its speech events give the reference word times.

| Check | Evidence |
| --- | --- |
| Engines | FFmpeg 9.1 is found after the Windows PATH refresh. Faster Whisper 1.2.1, CTranslate2 4.9.2, the approved `small` model, yt-dlp 2026.12.6 and HyperFrames 0.10.35 report ready in Doctor. |
| Transcription | 1.6% WER. 96.7% of word starts fall within 150 ms (maximum 160 ms). GPU float16 takes 3.4 s, CPU int8 7.9 s, with a peak of 795 MB VRAM. |
| Plan | The retake was removed with the text and times of both takes. The plan cut 32.6 s to 21.5 s in 6 segments, with no clipped words. |
| Approval | The final export was refused before approval, and the approved render completed in 17.8 s. |
| Output | 1080 × 1920 H.264/AAC, with 21.5 s of video and audio and no decode errors. Transcribing the export again matched the kept script with 0% WER, and 100% of 53 caption boundaries fell within 150 ms. |
| Browser | Chrome ran footage selection, analysis, the evidence review, axe WCAG 2.2 AA, the preview, approval and the final export. A probe then confirmed the output. |
| References and composition | yt-dlp downloaded a public-domain Wikimedia Commons file and wrote its provenance record. HyperFrames rendered a 1080 × 1920 VP9 alpha WebM, and a composition without the CSP was refused. |

[Plan review](screenshots/auto-editor-plan.png) · [Approved export](screenshots/auto-editor-export.png) · [Guide and limitations](../auto-editor.md)

**Slice 2, personal editing styles.** Two synthetic references were measured, with Gemma notes, in one project. The resulting style was applied in a second project. All eight local acceptance targets passed:

- The references were measured.
- The model notes are labelled inferred.
- The style was reused in the second project.
- The render changed measurably: the colour distance to the target fell by 90.6% for luma and 98.7% for saturation.
- Both portrait exports are valid, with no clipped words.
- Approved feedback was saved and reused in a third project.
- Rollback restored revision 1.

Chrome measured references, created and rolled back a style, passed axe, and applied the style in a second project. This browser test needs only FFmpeg, so it also runs on CI. [Style guide and history](screenshots/auto-styles.png)

**Slice 3, motion and sound.** The verified scope is listed here:

- Python tests checked that zoom frames change only inside their event.
- Mastered output measured within 1.5 LU of −14 LUFS.
- A VP9 alpha WebM overlay kept its transparency.
- A real HyperFrames render produced a transparent keyword card.
- Motion must be rendered before export, and the hook guard rejects added numbers and claims.
- Chrome selected keywords, took the heading from the transcript, rendered the HyperFrames graphics and cues, passed axe, and exported a mastered vertical MP4.
- A cancelled motion job left no renderer processes.

[Motion and sound](screenshots/auto-editor-motion.png)

**Slice 4, model-assisted editing.** This slice ran on synthetic fixtures and a public-domain portrait. Slice 4.1, below, adds real footage.

- Python tests (20, plus one that needs the model file) check:
  - validation of the requirement and revision proposals, including explicit wording overriding the model, grounded cuts, and timestamp cuts trimmed to one sentence;
  - B-roll validation and matching;
  - keyframe selection and served snapshot stills;
  - framing from tracking, mapped through rotation and fill;
  - caption bands measured in pixels;
  - context-aware zoom, card and sound placement;
  - screenshot guards.
- A further style test applies one style, learned from two projects, in a third.
- Local acceptance with Qwen 3 4B and Gemma 3 4B:
  - The model alone mislabelled pace twice and invented phrase numbers. Validation corrected or rejected each one.
  - Two of three timestamp revisions were applied correctly. The third was rejected because it targeted the wrong sentence.
  - The model placed B-roll correctly in two of three cases.
  - Shared-word matching was correct in two of two.
  - Screenshots of a public page and a GitHub page were captured with provenance, and a loopback URL was refused.
  - Ten keyframe stills were made from one draft in 18.8 s.
  - The YuNet runner tracked a panned portrait in 12 of 12 samples, with at most 0.34% error.
  - Caption bands were measured on both style references in 10 of 10 frames.
- The YuNet model is not approved yet, so the Studio tracking route is blocked.
- Chrome ran the following, passed axe on the proposal and the revision, and exported the result:
  - shared-word B-roll;
  - a Qwen requirement proposal;
  - keyframe snapshots;
  - a timestamp revision.

[Requirement proposal](screenshots/auto-editor-proposal.png) · [Snapshots and B-roll](screenshots/auto-editor-snapshots.png) · [Measured results and limitations](../auto-editor.md#measured-results-synthetic-fixtures-only)

CI runs on Ubuntu without the transcription engine. There it checks the planner, captions, rotation, API guards and the browser path for when the engine is not ready. The GPU acceptance script `tests/acceptance_auto_editor.py` runs only locally.

## Reproduction

Run with the local Python environment and FFmpeg on `PATH`.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe studio_animate.py --help
npm.cmd run lint --prefix studio-web
npm.cmd run build --prefix studio-web
npm.cmd test --prefix studio-web
npm.cmd audit --prefix studio-web --audit-level=high
```

The checked dependency advisories reported no known vulnerabilities in the pinned npm and Python requirements at the time of the check. Gitleaks reported no findings in the staged files, and the Impeccable detector reported no findings in the changed web UI. FFmpeg fixture outputs use the local CPU. See the [capability ledger](status.md) for unresolved production acceptance.

**Slice 4.1: real footage, face tracking and intelligent editing.**

`tests/acceptance_real_footage.py` is a local acceptance run and is not part of CI. Each expectation is written before the run, and every result is recorded in `.local-runtime/evidence/auto-editor-real.json`, outside Git. It used:

- four Wikimedia Commons talking-head videos (three public domain, one CC BY 4.0);
- six stills;
- the approved Faster Whisper, YuNet, Qwen 3 4B and Gemma 3 4B models.

No personal footage was used. Sources, licences and measured results are in [docs/auto-editor.md](../auto-editor.md#real-footage).

- **AE09 verified.** Presenter tracking and the follow crop were checked on all four clips:
  - the camera is smooth;
  - cuts fall at shot changes;
  - two-face clips are handled;
  - gaps are bridged;
  - a face sat in the middle half of a 9:16 crop in 100 of 101 samples;
  - preview and export frames matched.
- **S03 verified.** The events map drove presenter-centred zooms, cards, sound cues, a heading and B-roll in an approved export at −14.1 LUFS.
- **AE01 partial.** 21 requirements pass 67 of 67 checks; held-out sets passed 15 of 21 and 14 of 15 on their first run. Free wording still depends on a 4B model.
- **AE10 verified.** 22 of 22 revisions pass, with cuts confined to their target sentence. Undo and selective snapshots work, and region marks are verified on real footage. Free-form requests are scored with five outcomes on 83 cases (`tests/eval_revisions.py`). On first run, held-out sets passed 29 of 31 and 18 of 20, with 2 wrong changes in 51 requests; both causes are fixed.
- **AE08 partial.** Benchmarked on development, validation and two held-out sets. On the new held-out set, 2 of 4 automatic placements were correct and 2 of 10 expected matches were found; 9 of 10 were placed or offered for review. The 90%/80% target is not met. Reranking with the approved 4B models and per-sentence written pictures were tried and removed.
- **AE05 partial.** One real captioned reference was measured correctly, and 221 of 225 synthetic variants.
- **Unit tests.** 115 Python tests pass.
- **Browser test.** The Chrome test passed with YuNet approved: tracking, save, requirement coverage with an applied and a rejected clause, snapshots, preview and approved export.

[Requirement proposal](screenshots/auto-editor-proposal.png) · [Keyframe snapshots](screenshots/auto-editor-snapshots.png)
