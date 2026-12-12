# Local Ollama inference in Creative Lab V10

Creative Lab can reuse your installed Ollama service on `http://127.0.0.1:11434`. The built-in reviewed defaults are Qwen3 4B for planning and writing and Gemma 3 4B for visual analysis. Both reviewed builds use Q4_K_M. Studio checks the exact installed model digest and embedded license metadata before using either in its provider manager, planner, writing studio or reference pipeline.

| Default | Tasks | Terms |
| --- | --- | --- |
| `qwen3:4b` | Creative intent, engine recommendations, structured planning, scripts, ideas and writing refinement | [Apache 2.0](https://huggingface.co/Qwen/Qwen3-4B/blob/main/LICENSE) |
| `gemma3:4b` | Image observations, video keyframe analysis and optional text tasks | [Gemma Terms of Use](https://ai.google.dev/gemma/terms) |
| `nomic-embed-text:v1.5` (approval required) | Semantic B-roll matching in the Auto Video Editor; embeddings only, 137M parameters, 336 MB of VRAM | [Apache 2.0](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5) |

The embedding model is used only after `setup_manager.py embedding-model --approve-as "Your Name"` has pulled it, checked its digest, licence and embedding capability, and written an approval record.

**Settings → AI Models** shows the reviewed digests alongside installed-model discovery. A model with a changed digest requires a new registry review before it can be selected in the new production controls. Model files stay in Ollama storage. The registry ships no weights. [Reviewed model digests](../../integrations/ollama-models.json)

## Start on Windows

Start your existing Ollama service. Its local status endpoint must report cloud disabled. If it reports otherwise, set `OLLAMA_NO_CLOUD=1` on the Ollama process or set `disable_ollama_cloud` to `true` in Ollama's user `server.json`, then restart that service. [Official Ollama local-only setup](https://docs.ollama.com/faq)

From the Creative Lab repository in PowerShell, with the base app dependencies already installed:

```powershell
Invoke-RestMethod http://127.0.0.1:11434/api/status
ollama list
$env:STUDIO_LOCAL_INFERENCE = '1'
.\.venv\Scripts\python.exe studio_doctor.py --providers
.\.venv\Scripts\python.exe studio_api.py
```

The runtime must inherit the Studio opt-in variable when it starts. An already running Studio session keeps the configuration it had at startup. Studio requires the Ollama version to expose its effective cloud mode through `/api/status`. Discovery can remain available while inference is disabled. Paid calls, cloud models and downloads are outside these workflows.

## Choose a task profile

Open **Settings → AI Providers and Assistants**. Select **Ollama**, then expand **Advanced Configuration**. Choose the default models and a configuration mode. **Automatic** adjusts the requested context to the available NVIDIA GPU memory when possible. **Recommended profiles** use the tested starting budgets. **Manual per task** lets you save a separate context, token limit, temperature, Top-P and Top-K for each task.

| Task | Context tokens | Output tokens | Temperature |
| --- | ---: | ---: | ---: |
| Engine recommendations | 4,096 | 2,048 | 0.2 |
| Structured production planning | 8,192 | 4,096 | 0.2 |
| Scriptwriting | 8,192 | 4,096 | 0.7 |
| Creative brainstorming | 4,096 | 2,048 | 0.8 |
| Reference analysis | 8,192 | 2,048 | 0.3 |
| Writing refinement | 8,192 | 4,096 | 0.4 |

The input and output share the context. Studio budgets the estimated prompt and image tokens before sending, reserves space for the answer, and checks Ollama's returned counts. A long request may need a larger context or a shorter brief. Thinking starts off for supported models. If it is enabled and exhausts the budget, Studio can retry once with thinking disabled. It uses the final answer only. A response must finish with `done_reason: stop`, and a structured recommendation must also match the typed schema. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Ollama chat API](https://docs.ollama.com/api/chat)

Set the timeout and model keep-alive, choose whether to unload after inference, and save preferences. Use **Test model connection**, **Test text inference** or **Test image inference** to check saved settings. The image test uses a generated blue swatch. **Production History** records task, timing, token counts, GPU memory when reported, and completion status. It stores no prompt, response body or thinking text in the metrics history.

## Use local AI in a project

- In **Production Planner**, choose the configured planner or an installed reviewed alternative, then analyze the master requirement. Model suggestions can influence a compatible recommendation. Explicit project constraints and the app's eligibility checks govern the executable plan. If the model is unavailable or returns unusable output, Studio can still recommend engines using its local rules.
- In **Reference analysis**, select authorized local images or footage and choose **FFmpeg + Gemma** when available. Studio samples up to two visual files and records the video frame timestamps. It keeps measured FFmpeg results separate from model observations. Review both before saving `STYLE.md`. [Ollama image inputs](https://docs.ollama.com/capabilities/vision)
- In **Writing Studio** or **Prompt Library**, choose scriptwriting, brainstorming, refinement or **Remove AI writing patterns**. The last one finds patterns such as staged contrasts ("not just X, but Y"), inflated words, chatbot leftovers and dash overuse with rules adapted from [blader/humanizer](https://github.com/blader/humanizer) (MIT), rewrites with Qwen, and lists what remains. Text with no patterns is not sent to the model. Each draft gets a **before and after check** ([screenshot](../v10.1/screenshots/humanizer-check.png)).

  - **Blocks use of the draft:**
    - a protected fact from your text is missing or altered: numbers (including "eighty" for 80), URLs, e-mail addresses, code, commands, citations, versions, sources such as "research shows", or names;
    - links, commands or citations are added;
    - new numbers, names or claim words such as *guaranteed* or *best* appear;
    - a negation is added or dropped;
    - a hedged statement becomes certain ("may" → "will");
    - a sentence carrying facts is dropped.
  - **Listed for you to check:** reworded sentences, removed qualifiers and new sentences.
  - **Measured.** The check runs on an original dataset of 16 texts, each with a hand-written safe rewrite and labelled faulty rewrites (`tests/eval_humanizer.py`).
    - Dev split: 50 of 51 faulty rewrites blocked, 0 of 8 safe rewrites blocked.
    - Held-out test split: 50 of 50 blocked, 0 of 8 safe rewrites blocked.
    - 21 real Qwen 3 4B rewrites, checked by one reviewer: 4 of 5 unsafe drafts blocked, 0 safe drafts blocked. The blocked drafts are "1920" → "192:0", "24 hours" → "2 as a result of…", a dropped "Research shows", and a draft that echoed the instructions. The miss was "reviewed the findings with the board" → "presented the findings to the board". These drafts shaped three fixes, so they are not a held-out result.
  - **Limits.** The check compares words, not meaning. A changed verb, or "optional" turned into "do have to", can pass. A clean check means none of these rules fired; fewer patterns is not evidence of accuracy.

It is an editing aid; it does not score text against AI detectors. **AI Workflow Studio** can run existing local text nodes with the saved inference settings. The model does not generate commands or approve a final export.

Studio serializes its own GPU-heavy inference. Switching models releases the previous Studio-owned model. If available VRAM is too low, Automatic can reduce the context and CPU fallback is available when enabled. The NVIDIA check cannot reserve memory against independent applications. Keep-alive affects cold-start latency and memory use. If a provider is slow, use the measured load time and the task's completion status to decide whether to adjust limits.

## Verification on the RTX 4050 Laptop GPU

Ollama 0.40.21 reported cloud disabled. Doctor detected approximately 6 GiB VRAM and 16 GiB RAM. Both installed models reported 100% GPU offloading during the checks below.

| Local check | Result | Elapsed | Generated tokens | Throughput |
| --- | --- | ---: | ---: | ---: |
| Previous Qwen defaults, long writing request | `length`, 986 final characters and 3,793 thinking characters | 28.5 s | 1,024 | 60.5 tokens/s |
| Qwen writing profile, same request | `stop`, 9,835 final characters, 3,877,571,133 bytes reported in VRAM | 42.1 s | 2,023 | 58.9 tokens/s |
| Qwen structured JSON | Validated category and `stop` | 12.9 s | 10 | 30.5 tokens/s |
| Qwen with thinking enabled | Correct final answer and `stop` | 27.0 s | 576 including thinking | 47.8 tokens/s |
| Gemma text | Complete sentence and `stop` | 19.0 s | 16 | 43.0 tokens/s |
| Gemma image tests | Correct red and blue labels on two original swatches, each with `stop` | 20.0 s and 20.5 s | 2 each | 31.6 and 24.0 tokens/s |
| Qwen deliberately limited | `length`, rejected at 32 tokens | 16.0 s | 32 | 41.0 tokens/s |

During a keep-alive switch, Ollama reported Gemma as the only loaded model after Studio released Qwen. Gemma reported 2,886,677,298 bytes of VRAM in that test. Times include local overhead and cold model loading. These are observations on this host and these prompts.

The Chrome test changed and restored the default planning model, retained settings across reloads, ran the local text and image tests, generated a Qwen plan, reviewed a Gemma image observation, and generated a writing draft. The inference history recorded each project request and its actual completion status. [Advanced Configuration](screenshots/ollama-advanced-configuration.png) · [Model test output](screenshots/ollama-inference-tests.png) · [Engine selection](screenshots/ollama-engine-recommendations.png) · [Reference observations](screenshots/ollama-visual-reference.png)

An additional worker test used a generated two-second video. Gemma correctly identified the yellow rectangle on a blue background at 0.70 seconds, completing in 14.2 seconds at 56.5 tokens per second. A queued Qwen workflow text node then completed in 10.0 seconds at 59.1 tokens per second. Ollama reported full GPU offloading for both jobs.

With the test reporting zero available VRAM, the enabled CPU fallback completed a real Qwen request in 12.6 seconds at 16.7 tokens per second. Ollama reported zero VRAM for that request and returned `done_reason: stop`.

To rerun the live browser suite, start Studio with inference enabled in an isolated test workspace, then run the following with that server's address. The suite changes model preferences and creates a synthetic project. The normal CI browser suite runs without the live model test.

```powershell
$env:STUDIO_OLLAMA_LIVE_TEST = '1'
$env:STUDIO_EXISTING_SERVER = '1'
$env:STUDIO_TEST_URL = 'http://127.0.0.1:8766'
npm.cmd test --prefix studio-web -- ollama.spec.ts
```

Open-Higgsfield answered at port 8787 and reported DreamShaper 8. Its inference remains disabled. whisper.cpp, Piper, Blender and ComfyUI were unavailable during verification. The optional features that depend on them remain open. [V10 work-package status](status.md)
