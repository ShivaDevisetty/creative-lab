# V6 execution

Local timeline: import real media with production.py asset, edit templates/execution-timeline.json or open preview-studio/timeline.html, then run python execution.py timeline PROJECT MANIFEST OUTPUT.mp4. Clips are ordered and trimmed, source audio is discarded; import separate audio tracks for narration/music/effects. Captions are burned in from supplied timestamps. FFmpeg needs libx264 and libass. This is a local manifest editor, not a full real-time NLE.

Local speech: V11 removed the Piper CLI adapter after a migration review; narrate with Kokoro (Audio Studio, the chat, or `narration.py`).

Blender: python execution.py blender PROJECT scene.png renders the trusted bundled synthetic scene with CPU Cycles. Custom scenes require separate reviewed scripts.

Optional adapters: python optional_engines.py hyperframes PROJECT APPROVAL.json output.mp4; remotion uses the same pattern. Only local reviewed JS entry points are supported, with exact hash. Verify the upstream CLI contract for your pinned version; these adapters have not been runtime-tested. Motion Canvas remains a candidate. ComfyUI: start a reviewed local server at 127.0.0.1:8188, prepare and review an API workflow, set its hash in the approval record, and use python optional_engines.py comfyui PROJECT APPROVAL.json output.png --workflow workflow.json. It submits the approved graph, polls, retrieves matching local output and probes it. Local custom nodes are executable code; this is not a sandbox. Model weights and workflow must be reviewed and installed separately. No cloud service is used.

Setup: python setup_manager.py install-wheels PROJECT MANIFEST installs approved hash-matched local wheels in an isolated venv without dependency downloads. Supply all dependencies. python setup_manager.py verify-model PATH checks a local file against an approval sidecar. GPU discovery and advisory reservation helper are NVIDIA-only, cooperating processes only; not wired into remote/local model schedulers. No automatic weight downloads or external installation.

MCP execution is opt-in via CREATIVE_LAB_ENABLE_EXECUTION=1. Only manifest-based local composition and existing fixed production queue tools are exposed, not arbitrary shell, installation or external calls.

See ROADMAP.md for remaining runtime evidence and security limitations. Do not mark optional engines tested until real outputs have been reviewed.