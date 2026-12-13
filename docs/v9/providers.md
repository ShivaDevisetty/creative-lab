# Local providers and hardware

This inventory records the V9 verification baseline. See the V10 guide for the installed Qwen3 and Gemma models, active inference settings and Windows startup. [V10 Ollama guide](../v10/ollama.md)

Studio starts with providers offline. Set provider addresses through the Studio process environment before launching. Addresses must be plain HTTP on literal loopback IPs with an explicit port and no credentials, extra path or query.

| Provider | Default | Selected role |
| --- | --- | --- |
| Ollama | `http://127.0.0.1:11434` | Local installed model discovery and opt-in bounded text generation |
| llama.cpp | `http://127.0.0.1:8080` | Model discovery and opt-in OpenAI-shaped local text generation |
| ComfyUI | `http://127.0.0.1:8188` | Browser connectivity check. Existing approved workflow CLI remains separate |
| Open-Higgsfield | `http://127.0.0.1:8787` | Connectivity and opt-in PNG generation with a separately reviewed text-to-image model |
| whisper.cpp | Executable on PATH | Optional segment-timed transcription through the existing local adapter (V11 removed the Piper narration adapter; Kokoro narrates) |

Optional environment variables follow `STUDIO_OLLAMA_URL`, `STUDIO_LLAMA_URL`, `STUDIO_COMFYUI_URL` and `STUDIO_OPEN_HIGGSFIELD_URL`. Enable inference with `STUDIO_LOCAL_INFERENCE=1` only after configuring the chosen service for offline operation. For Ollama, enable its own local-only control `OLLAMA_NO_CLOUD=1` on the provider process and review the model before use. Studio checks discovered local models and rejects remote model aliases. The producer must control egress of the independently running service.

For Open-Higgsfield images, set `STUDIO_OPEN_HIGGSFIELD_IMAGE_MODEL` to a reviewed local checkpoint ID supported by this integration. The adapter verifies installed and ready status, supplies an explicit `local/` model ID, and retrieves an allowed local PNG only. External worker cancellation is best-effort. Cancel stops Studio retrieval, and the upstream process may continue independently. Set `STUDIO_PIPER_MODEL` and `STUDIO_WHISPER_MODEL` to existing files with the approved hash sidecars accepted by `execution.py`.

## Compatibility inventory

The verification machine reported a GeForce RTX 4050 Laptop GPU, 6,141 MiB dedicated VRAM, 5,920 MiB free at inspection and driver 621.01. Free GPU memory is dynamic. There were no reachable Ollama, llama.cpp or ComfyUI servers when inspected. The installed Open-Higgsfield checkout responded at loopback.

| Candidate | Model and resource decision | Evidence |
| --- | --- | --- |
| Qwen, Gemma, Phi, Llama, Mistral, DeepSeek | Start with a small quantized text model if installed and licensed. Context and KV cache add memory beyond file size | No local model measured here. Adapter exercised against a loopback fixture |
| DreamShaper 8 | Existing 2,132,625,894-byte local file. The installed catalog reports unclear licensing at its pinned source. Require separate terms review | Connectivity observed. No image generation authorized for that file |
| SDXL, Z-Image, FLUX, Qwen-Image | Model weight, text encoder and VAE requirements must be considered together | No matching reviewed runtime and weights verified |
| Wan, LTX, HunyuanVideo, CogVideo, AnimateDiff | Large video inference requires its own runtime, compatible checkpoint and memory measurement | No verified local video model. No downloads performed |
| whisper.cpp and Piper | Use approved local model and tool versions. Transcript formats carry segment cues | Inference not verified here. Subtitle round-trip verified with authored cues |

Model throughput requires a separate measurement for each runtime and checkpoint. Reserve headroom for the operating system, browser and context. Do not infer a license from repository code terms.

[Ollama local settings](https://docs.ollama.com/faq) · [Ollama API](https://docs.ollama.com/api/chat) · [whisper.cpp](https://github.com/ggml-org/whisper.cpp)
