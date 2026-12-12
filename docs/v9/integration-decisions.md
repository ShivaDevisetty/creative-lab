# V9 integration decisions

The implementation pack is a research library. The supplied CSV, PDF guides and nested source archives were reviewed locally. Ten supplied SHA-256 checks matched. The directory PDF was image-only, so its linked candidate inventory was reviewed from the CSV. V9 uses the repository's existing pinned frontend and Python runtime. No source assets or executable skill files from the pack entered the release.

| Candidate | Decision | Reason |
| --- | --- | --- |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Defer | Local import is supported. Remote ingestion needs an authorized source and egress controls. |
| [Whisper](https://github.com/openai/whisper) | Defer | The chosen approved speech adapter covers segment-timing needs. Extra alignment or speech backend needs a verified model/fixture. |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | Adapt | Existing approval-gated local speech path. Tool and weights require local verification. |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Defer | The chosen approved speech adapter covers segment-timing needs. Extra alignment or speech backend needs a verified model/fixture. |
| [FFmpeg](https://github.com/FFmpeg/FFmpeg) | Reuse | Core FFmpeg/ffprobe media pipeline and existing tests. |
| [FFmpeg Skill](https://github.com/kajisho5/ffmpeg-skill) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [Claude FFmpeg Skill](https://github.com/ychol-kr/claude-ffmpeg-skill) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [Ghost Editor](https://github.com/kurbaitaev/ghost-editor) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [Claude Shorts](https://github.com/agricidaniel/claude-shorts) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [Three.js Skills](https://github.com/cloudai-x/threejs-skills) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [Three.js Claude Skill](https://github.com/impertio-studio/threejs-claude-skill-package) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [Motion Skills](https://github.com/iart-ai/motion-skills) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [Motion Graphics](https://github.com/Barty-Bart/motion-graphics) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [Motion Graphics Skill](https://github.com/mattypark/Motion-graphics-skill) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [MotionClone](https://github.com/LPengYang/MotionClone) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [MotionClone alternative](https://github.com/Bujiazi/MotionClone) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | Reuse | Existing CLI approval-gated path or reviewed reference. Actual tool/model readiness is checked independently. |
| [Awesome Claude Video Skills](https://github.com/zhuyansen/awesome-claude-video-skills) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [Remotion](https://github.com/remotion-dev/remotion) | Reuse | Existing CLI approval-gated path or reviewed reference. Actual tool/model readiness is checked independently. |
| [Claude Motion](https://github.com/whaleyxbt/claude-motion) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [rea-video](https://github.com/JuneYaooo/rea-video) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [Earshot](https://github.com/Leonxlnx/earshot) | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| SCORE pack | Reject reuse | Pack had no usable code/asset license in the reviewed source archive. Use original procedural cues. |
| [Ollama](https://github.com/ollama/ollama) | Adopt | Allowlisted loopback model discovery and opt-in adapter. Runtime/models installed separately. |
| [Playwright](https://github.com/microsoft/playwright) | Reuse | Browser workflow, automated accessibility integration, screenshots and delivery evidence. |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | Defer | Local reporter uses bounded frame differences. Tracking and richer detection need fixtures, model and license review. |
| [Gitleaks](https://github.com/gitleaks/gitleaks) | Adopt | Isolated release verification scanner. Excluded from application runtime. |
| [Semgrep](https://github.com/semgrep/semgrep) | Defer | Desktop verification uses package-manager audits and the selected scanners. Reassess coverage for a hosted or container deployment. |
| [OSV-Scanner](https://github.com/google/osv-scanner) | Defer | Desktop verification uses package-manager audits and the selected scanners. Reassess coverage for a hosted or container deployment. |
| [Trivy](https://github.com/aquasecurity/trivy) | Defer | Desktop verification uses package-manager audits and the selected scanners. Reassess coverage for a hosted or container deployment. |
| [OWASP ZAP](https://github.com/zaproxy/zaproxy) | Defer | Desktop verification uses package-manager audits and the selected scanners. Reassess coverage for a hosted or container deployment. |
| [Bandit](https://github.com/PyCQA/bandit) | Adopt | Isolated release verification scanner. Excluded from application runtime. |
| [Context7](https://github.com/upstash/context7) | Defer | Local development tools and scoped skill set cover the verified work. Additional tooling needs a concrete use case and review. |
| [Impeccable](https://github.com/pbakaus/impeccable) | Reuse | Existing development-only skill for scoped edits, UI checks or design review. |
| [Emil Kowalski skills](https://github.com/emilkowalski/skills) | Reuse | Existing development-only skill for scoped edits, UI checks or design review. |
| [Cloudflare security skill](https://app.notion.com/Cloudflare-s-Security-Audit-Skill-42dc0ab952598029bfd8f09ecf672717?pvs=21) | Defer | Local development tools and scoped skill set cover the verified work. Additional tooling needs a concrete use case and review. |
| SkillSpector | Defer | Local development tools and scoped skill set cover the verified work. Additional tooling needs a concrete use case and review. |
| Trail of Bits Skills | Defer | Local development tools and scoped skill set cover the verified work. Additional tooling needs a concrete use case and review. |
| OpenMontage | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| SupoClip | Reference | Review selected workflows and concepts. V9 uses original code and existing Creative Lab adapters. |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | Adopt | Allowlisted loopback model discovery and opt-in adapter. Runtime/models installed separately. |
| [LocalAI](https://github.com/mudler/LocalAI) | Defer | Selected local text protocols cover the adapter scope. |
| [GPT4All](https://github.com/nomic-ai/gpt4all) | Defer | Selected local text protocols cover the adapter scope. |
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) | Adapt | Additional loopback readiness check for the existing approved CLI adapter. |
| [Open-Higgsfield](https://github.com/synvia-corp/Open-Higgsfield) | Adopt | Allowlisted loopback model discovery and opt-in adapter. Runtime/models installed separately. |
| [Stable Diffusion WebUI](https://github.com/AUTOMATIC1111/stable-diffusion-webui) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [InvokeAI](https://github.com/invoke-ai/InvokeAI) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [Diffusers](https://github.com/huggingface/diffusers) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [Stable Diffusion CPP](https://github.com/leejet/stable-diffusion.cpp) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [Wan](https://github.com/Wan-Video/Wan2.2) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [LTX Video](https://github.com/Lightricks/LTX-Video) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [HunyuanVideo](https://github.com/Tencent-Hunyuan/HunyuanVideo) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [CogVideo](https://github.com/THUDM/CogVideo) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [AnimateDiff](https://github.com/guoyww/AnimateDiff) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [Wan2GP](https://github.com/deepbeepmeep/Wan2GP) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [Piper](https://github.com/OHF-Voice/piper1-gpl) | Adapt | Existing approval-gated local speech path. Tool and weights require local verification. |
| [Kokoro](https://github.com/hexgrad/kokoro) | Adopted in V10.1 | Local English narration engine; see [docs/v10.1/narration.md](../v10.1/narration.md). |
| [PP-HumanSeg (OpenCV Zoo)](https://github.com/opencv/opencv_zoo/tree/main/models/human_segmentation_pphumanseg) | Adopted in V10.1 | Presenter matte (Apache-2.0, 6.2 MB, CPU) for text behind the presenter and measured crops; see [docs/v10.1/presenter.md](../v10.1/presenter.md). rembg and SAM 2 stay deferred because one verified engine covers the requirement. |
| [WhisperX](https://github.com/m-bain/whisperX) | Defer | The chosen approved speech adapter covers segment-timing needs. Extra alignment or speech backend needs a verified model/fixture. |
| [Demucs](https://github.com/facebookresearch/demucs) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [Audacity](https://github.com/audacity/audacity) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [AudioCraft](https://github.com/facebookresearch/audiocraft) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [ACE-Step](https://github.com/ace-step/ACE-Step) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [GFPGAN](https://github.com/TencentARC/GFPGAN) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [CodeFormer](https://github.com/sczhou/CodeFormer) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [rembg](https://github.com/danielgatis/rembg) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [Segment Anything 2](https://github.com/facebookresearch/sam2) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [RIFE](https://github.com/hzwer/ECCV2022-RIFE) | Defer | Generation/enhancement needs a reviewed tool, exact weights and hardware validation. |
| [OpenCV](https://github.com/opencv/opencv) | Defer | Local reporter uses bounded frame differences. Tracking and richer detection need fixtures, model and license review. |
| [Pillow](https://github.com/python-pillow/Pillow) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [ImageMagick](https://github.com/ImageMagick/ImageMagick) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [React Konva](https://github.com/konvajs/react-konva) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Konva](https://github.com/konvajs/konva) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Fabric.js](https://github.com/fabricjs/fabric.js) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [miniPaint](https://github.com/viliusle/miniPaint) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Penpot](https://github.com/penpot/penpot) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [OpenCut](https://github.com/opencutvideo/OpenCut) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [React Video Timeline Editor](https://github.com/Ektie/react-video-timeline-editor) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Kdenlive](https://github.com/KDE/kdenlive) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Mediabunny](https://github.com/Vanilagy/mediabunny) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Motion Canvas](https://github.com/motion-canvas/motion-canvas) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [WaveSurfer.js](https://github.com/katspaugh/wavesurfer.js) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [React Resizable Panels](https://github.com/bvaughn/react-resizable-panels) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [dnd kit](https://github.com/clauderic/dnd-kit) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [TanStack Virtual](https://github.com/TanStack/virtual) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Uppy](https://github.com/transloadit/uppy) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [React Flow](https://github.com/xyflow/xyflow) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Excalidraw](https://github.com/excalidraw/excalidraw) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Three.js](https://github.com/mrdoob/three.js) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [PixiJS](https://github.com/pixijs/pixijs) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Lottie Web](https://github.com/airbnb/lottie-web) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Blender](https://github.com/blender/blender) | Reuse | Existing CLI approval-gated path or reviewed reference. Actual tool/model readiness is checked independently. |
| [Apache ECharts](https://github.com/apache/echarts) | Defer | Existing SVG, FFmpeg, native controls and document formats cover the selected scope. Review if a concrete unmet workflow requires it. |
| [Ponytail](https://github.com/DietrichGebert/ponytail) | Reuse | Existing development-only skill for scoped edits, UI checks or design review. |
| [ECC](https://github.com/affaan-m/ECC) | Defer | Local development tools and scoped skill set cover the verified work. Additional tooling needs a concrete use case and review. |
| [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | Reuse | Existing development-only skill for scoped edits, UI checks or design review. |
| [Taste Skill](https://github.com/leonxlnx/taste-skill) | Defer | Local development tools and scoped skill set cover the verified work. Additional tooling needs a concrete use case and review. |
| [Graphify](https://pypi.org/project/graphifyy/) | Reuse | Existing repository development graph tooling. Optional and excluded from runtime. |
| [TypeScript Language Server](https://github.com/typescript-language-server/typescript-language-server) | Defer | Local development tools and scoped skill set cover the verified work. Additional tooling needs a concrete use case and review. |

[Claude Motion](https://github.com/whaleyxbt/claude-motion) informed the contact-sheet and procedural cue approach. V9 implements its own waveform, cues and preview code. The verified Open-Higgsfield checkout is documented in the [license inventory](licenses.md).
