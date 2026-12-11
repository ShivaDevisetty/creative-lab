# V10 preview requirement status

[V10.1 Preview 1 capability status and acceptance ledger](../v10.1/status.md) tracks the follow-up release. This page records the V10 baseline.

This preview implements the local production workflow in a single branch. The full V10 acceptance gate remains open. “Partial” means that a usable part of the work exists and the requirement still has an open acceptance item.

| Package | Status | Implementation and evidence | Open acceptance item |
| --- | --- | --- | --- |
| P01 Audit | Verified | Local and remote baseline matched at `cdb699d`. SQLite was backed up and checked before changes. | — |
| P02 Integration reassessment | Partial | `integrations/v10-registry.json` consolidates 253 records and documents metadata checks for 208 upstream GitHub repositories. | Remaining source, compatibility and terms reviews are recorded as unresolved. |
| P03 Branding and themes | Verified | Existing logo, palettes, light, dark and system themes are shared by the planner and gallery. | — |
| P04 Resizable workspace | Partial | Existing sidebar, palette, inspector preference and focus view are retained. | Editor-wide independently resizable panels and undo/redo. |
| P05 Projects and assets | Partial | Shared project picker and path-scoped uploads, previews and exports exercised in browser. | Asset collections, usage graph and virtualization. |
| P06 Assistant compatibility | Partial | `studio_plan.py`, `CREATIVE.md` and per-agent instructions use the common project contract. | Separate live Claude and Gemini sessions were outside local verification. |
| P07 Local AI | Verified for Ollama | Qwen3 4B and Gemma 3 4B completed live text and image requests with the exact reviewed Q4_K_M builds. | Other optional engines still require their own installation and review. |
| P08 Detect intent | Partial | Qwen provides validated intent and framing suggestions. The planner preserves explicit constraints and falls back to local rules on failure. | Deeper constraint extraction and semantic evaluation. |
| P09 Recommend tools | Partial | Local model suggestions guide eligible choices. The engine selector shows the resulting reasons, blockers and heuristic scores. | Tunable weights and measured quality feedback. |
| P10 Defaults and alternatives | Verified | Browser selects FFmpeg Fit or Fill and the render manifest records the actual choice. | — |
| P11 Orchestration | Partial | Typed local plans, validated snapshots, immutable job inputs and actual staged FFmpeg execution. | External planner documents, general artifact graph and restartable stage cache. |
| P12 Reference analysis | Partial | FFmpeg measures local cuts, colors and audio. Gemma describes selected images and sampled keyframes, with observations reported separately from measurements. | Remote acquisition, full-video understanding and dense text extraction. |
| P13 Style guide | Partial | Measured report and editable project `STYLE.md` generated in browser. | Compiling free-form style instructions into selected render controls. |
| P14 Writing | Partial | Writing Studio, Prompt Library and queued projects use local scripting, brainstorming and refinement profiles. | Broader editorial evaluation and independent fact checking. |
| P15 Claude Real Video | Partial | Local analysis adapts the visual evidence workflow with FFmpeg. | Upstream runtime, richer annotations, transcripts and remote sources. |
| P16 Motlab | Open | Reviewed upstream license and runtime instructions. Local procedural intros render independently. | Validated Motlab adapter and safe authored workflow/runtime integration. |
| P17 Graphics editor | Partial | Existing editable SVG text/shapes/images and resvg output preserved, with planned vector previews. | Konva/Fabric transforms, multiselect, gradients, groups and crop round-trip. |
| P18 Video timeline | Partial | Existing editor gains overlay, framing, speed, source audio, clip fades, and animated captions. Handoff verified in browser. | Professional overlapping base tracks, crossfades, OTIO, clip locks and full undo. |
| P19 Automatic editing | Partial | Consumes measured project cut candidates and selects alternate cut points, footage order and looks. | Speech-aware editorial choices, pauses, story structure and automatic beat alignment. |
| P20 Captions and transcripts | Partial | Real FFmpeg captions and ASS motion, targeted textual revision, existing local transcription adapter. | whisper.cpp model unavailable on verification host and word timing unverified. |
| P21 Waveform editor | Partial | WaveSurfer plots measured waveform data, adjustable trim and fractional audio export. | Track-level clip mixing controls and measured loudness UI. |
| P22 Beat synchronization | Partial | Reports measured waveform transients and their timestamps. | Tempo confidence and beat-aligned editing. |
| P23 Motion | Partial | Original procedures and title-card stages render through FFmpeg. | General scene/keyframe authoring and Motlab runtime. |
| P24 Cartoon | Partial | Built-in original character scene rendered a verified 2-second H.264 preview. | Editable character rig, scene direction and narration pipeline. |
| P25 Advertisement | Partial | Rendered a 2-second H.264 ad preview from synthetic footage and a real procedural title. | Product scene controls and complete ad acceptance suite. |
| P26 Local images | Partial | Existing reviewed Open-Higgsfield adapter and readiness UI retained. | Verification host checkpoint awaits exact license review. |
| P27 Local video generation | Open | Candidates and requirements recorded in the integrations inventory. | No approved compatible inference adapter or weights on this machine. |
| P28 Avatar | Open | Prompt and candidate decisions are visible. | No avatar runtime, authorized inference proof or avatar editor. |
| P29 Voice and lip sync | Partial | Existing opt-in Piper speech and queue retained. | Piper and voice weights unavailable, lip sync adapter absent. |
| P30 Enhancement | Partial | Existing FFmpeg conversions, resize and grading preserved. | Advanced restoration, segmentation, enhancement and interpolation adapters. |
| P31 Visual workflows | Partial | React Flow editor, position persistence, dependency validation and real local execution. | Typed artifact ports and per-node execution and error display. |
| P32 Storyboards | Partial | Existing editable keyed shot cards and cut-candidate import preserved. | General board canvas and linked timeline editing. |
| P33 3D | Partial | Existing interactive cube camera and material and CLI Blender hook. | Imported meshes, complete scene editor and Blender absent locally. |
| P34 Data visualization | Partial | Editable bar, line and donut chart workflow retained and tested. | ECharts/CSV and animated chart exports. |
| P35 Social | Partial | Existing SVG social exports and feed preview route retained. | Current platform-by-platform policy and preset revalidation. |
| P36 Multiple styles | Verified | Video planning creates bounded variants with differing edits and look. | — |
| P37 Four playable previews | Verified | Browser plays four MP4 exports and checks that their bytes differ. | — |
| P38 Compare and annotate | Verified | Gallery displays two videos, a synchronization control and saved timed notes. | — |
| P39 Combine | Verified | Browser combines compatible timeline, look, audio and captions, then renders the result. | — |
| P40 Reusable pipelines | Partial | Existing executable workflow documents persist and can be packaged. | Cross-project pipeline presets and portable template management. |
| P41 Prompt system | Partial | Canonical registry, search, favorites, import/export, editing and use-in-project. | Standalone prompt revision history and direct execution per template. |
| P42 Skills and resources | Partial | Existing canonical registry plus production skill and reviewed references. | Wider skill-pack and source-level audit. |
| P43 Engine manager | Partial | Advanced Ollama model configuration, live connection/text/image tests, VRAM checks and the exact-digest model registry. | Expanded readiness for the other adapters. |
| P44 Registry and website | Partial | Searchable category, status and type filters. Exact observed upstream versions where available. | Full source provenance and transitive terms for unselected candidates. |
| P45 Hardware scheduling | Partial | Local inference serializes Studio workloads, measures GPU memory, releases replaced models, and supports configurable CPU fallback. | GPU memory management across independent applications. |
| P46 Queue, cache, exports | Partial | Actual persisted phases, cancellation/retry, content-keyed analysis cache and export staging. | Resumable execution cache for every stage. |
| P47 Security and licensing | Partial | Local session controls, project scoping, approved types, size limits and named-source reviews. | Full dependency/engine and model-weight licensing clearance. |
| P48 Development skills | Verified | Repository skills used for implementation, interface review, animation and E2E. | — |
| P49 Accessibility and speed | Partial | V9 and new pages covered by axe. Heavy graph and waveform library chunks load on demand. | Full manual assistive-technology audit and editor-scale performance measurements. |
| P50 End-to-end verification | Partial | See test evidence and actual export probe in [Verification](verification.md). | Full editor parity and unready model scenarios remain unverified. |
| P51 Documentation | Partial | README, architecture, usage, integration status and requirement evidence updated. | Additional guides depend on the outstanding tools. |
| P52 GitHub delivery | Tracked | Use the linked GitHub Actions run and artifacts for delivery status. | A complete V10 release remains gated by the rows above. |

## Runtime selection and source reviews

| Integration | Decision and evidence |
| --- | --- |
| React Flow 13.1.0 (MIT) | Adopted for the workflow graph. Existing schema and worker remain authoritative. |
| WaveSurfer.js 8.1.2 (BSD-3-Clause) | Adopted for measured waveform display, seek and trim selection. The worker uses FFmpeg for decoding and export. |
| Humanizer (MIT) and Humanize (MIT) | Reviewed for editorial direction. Local editorial cues cover stock phrasing and repetition. Neither upstream runtime is included. |
| Claude Real Video (MIT) | Reference for local evidence-based editing. Studio uses FFmpeg analysis of authorized project files. |
| Unslop (CC BY 4.0) | Reference for UI review. No upstream script or source asset included. |
| Motlab (Apache 2.0) | Reviewed as an independent motion engine. Shipping an adapter requires verified result formats and a safe rendering boundary for generated code. |

[Integration register with URLs and revisions](../../integrations/v10-registry.json) · [Existing engine and license inventory](../v9/licenses.md)
