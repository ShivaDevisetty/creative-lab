# Auto Video Editor: consolidated execution plan

This plan replaces two longer briefs: the V10.1 gap-closure specification and the Intelligent Auto Video Editor enhancement. It does not restart V10 or V10.1. The [capability ledger](capabilities.json) and [status page](status.md) stay authoritative. Existing IDs are reused where a requirement already exists. New `AE` IDs cover only genuinely new behaviour.

## Approved scope

- Reuse the installed FFmpeg, Ollama, Qwen3 4B and Gemma 3 4B.
- Run Faster Whisper in a separate Python environment once its compatibility has been checked. Start with the `small` model and benchmark it on the RTX 4050 Laptop GPU (6 GB).
- Install and integrate yt-dlp. It only fetches references the user is authorized to use. It never bypasses access controls or platform restrictions, and it never runs implicitly.
- Integrate a pinned, reviewed HyperFrames release and its applicable skills.
- Use local, free tools by default. Paid services are never required.

## Privacy rules

- Development and CI use synthetic fixtures generated locally from known text.
- Personal footage is used only for explicitly authorized local acceptance runs.
- Private footage, reference media, transcripts, screenshots and derived assets never enter Git, public CI artifacts or public documentation.
- The CI artifact upload rules are reviewed along with `.gitignore`.

## Slices

Each slice must be verified end to end before the next one starts.

### Slice 0: Dependency readiness

| Work | Ledger |
| --- | --- |
| Reliable FFmpeg/FFprobe detection, including a stale Windows process PATH | E01 |
| Faster Whisper compatibility check, isolated environment, `small` model license and resource review, benchmark | V07, P20, A09 |
| yt-dlp install, version pin, authorized-use guard | P12 |
| HyperFrames review, pin, isolated install, real render | T01 |
| Doctor, setup manager and engine registry report actual versions, licenses, readiness and blockers | P43, P44, I06 |

### Slice 1: Auto Video Editor core

| Work | Ledger |
| --- | --- |
| Guided workspace: import → style → requirement → analyze → review plan → preview → approve → export | AE01 |
| Raw footage import and orientation correction (rotation metadata, sideways footage, portrait output) | AE02 |
| Word-level transcription with measured timestamps | V07, P20 |
| Speech-aware silence removal that protects words and intentional pauses | V08, P19 |
| Duplicate retake and mistake detection with transcript and timestamp evidence | AE03 |
| Editable suggested cuts, reversible and non-destructive | AE04 |
| Word-by-word captions kept in sync after trimming; SRT/VTT import and export | P20, V09 |
| Existing plan, preview, comparison and approval flows | P36–P39 (reuse) |
| Validated 1080×1920 H.264/AAC MP4 | S08 |

### Slice 2: Personal editing styles

| Work | Ledger |
| --- | --- |
| Several authorized reference videos per style; measured cut frequency, pacing, colour and caption placement | P12, P15, AE05 |
| Gemma-assisted keyframe observations, labelled as inferred | A05, AE05 |
| Named style profiles with a human-readable guide, machine-readable render parameters, version history and rollback | AE06, P13 |
| Approved feedback saved to a profile, never silently; profile reused in a second project | AE07 |
| Style rules compiled into real render controls that measurably change output | AE06 |

### Slice 3: Professional motion graphics

The HyperFrames runtime (T01) must be verified before anything that depends on it.

| Work | Ledger |
| --- | --- |
| Kinetic typography, animated captions and headings | T03, T13 |
| Semantic B-roll placement with reason, source and transcript segment | AE08 |
| Authorized website and product screenshots | AE08 |
| Speech-synchronized graphics and keyword-triggered zooms that keep the subject framed | S03, AE09 |
| Overlays and transitions; context-aware sound effects; audio mastering | S01–S04, S07 |
| Keyframe snapshots and timestamp-specific revisions | AE10, P38 |
| Hook enhancement that keeps the original meaning and adds no claims | AE11 |

## Acceptance targets

These are targets to measure against, not results.

| Target | Measured how |
| --- | --- |
| Word error rate ≤ 10% on clear English | Synthetic speech fixture with its exact source text as the reference transcript |
| No clipped spoken words after trimming | Every kept word lies fully inside a kept segment; the trimmed output is transcribed again |
| Caption timing within 150 ms on ≥ 95% of checked word boundaries | Word boundaries placed by the fixture generator compared with transcribed boundaries |
| Every retake removal shows transcript and timestamp evidence | Schema validation and a unit test |
| Intentional pauses and meaningful silent footage are protected | Protected ranges survive automatic trimming |
| B-roll placement has a reason, source and transcript segment | Schema validation |
| Hook enhancement keeps the meaning and fabricates nothing | Content check plus human review |
| Keyword zooms keep the subject framed with minimal movement | Bounded scale and anchor checks |
| Final output is a playable 1080×1920 MP4 with valid video and audio | ffprobe streams, full decode, duration |
| Approved style settings measurably change later renders | Measured difference between renders with and without the style |
| Preview matches final export | Frame comparison at matching timestamps |
| Processing time, resource use and limitations recorded | Timings, nvidia-smi peak, reported limits |

## Deferred

These stay open in the ledger, unchanged: AI avatars (V01–V03, P28), lip sync (V11), voice cloning (V10), local generative video (F14, P27), advanced character animation (F15), twelve-shot film production (C01–C12, E04), advanced enhancement models (S06), Story Audit enhancements (D-series), and Humanizer/Humanize (I05).

## Delivery after each slice

- Run the Python, frontend, browser and security checks.
- Update the README, the install guide, the engine registry, the ledger and real UI screenshots of synthetic fixtures.
- Commit and push, then confirm GitHub Actions passes.
