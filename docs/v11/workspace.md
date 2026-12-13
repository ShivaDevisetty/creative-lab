# Creative Lab V11: conversational creation

V11 makes the chat the front door: **describe → choose the AI → generate → review → revise → export**. Everything still runs on this computer by default. Cloud AI providers are optional, use your own keys, and stay off until you allow them.

![The V11 home: one composer, quick actions, the AI and model pickers](screenshots/v11-home.png)

## What runs where

| Part | Job | Where it runs |
| --- | --- | --- |
| **AI provider** (Ollama, or a cloud provider you allow) | Understands the request, writes prompts, scripts, storyboards and revisions | Ollama on this computer; a cloud provider only with your key and permission |
| **ComfyUI v0.48.0** with **SDXL base 1.0** | Images: text to image, image to image, region edits, variations, logo concepts | This computer (GPU), loopback only |
| **ComfyUI** with **Wan 2.1 VACE 1.3B** | Video: text to video and reference image to video | This computer (GPU) |
| **Kokoro-82M** | Narration | This computer (CPU) |
| **Faster Whisper** | Transcripts and word timing | This computer |
| **FFmpeg** and **HyperFrames** | Assembly, captions, motion graphics, measurements | This computer |
| **SigLIP base** | B-roll picture matching | This computer (CPU) |

Each assistant message in the chat says which provider did the reasoning and which engine rendered it. No AI provider generates video: Claude, GPT or Gemini plan and write, and ComfyUI renders.

## Chat

- **New Creation** opens the composer. Pick a mode (Auto, Image, Video, Reel, Logo, Animation, Audio, Writing, Editing), or let Auto decide from your words. Attach images, video or audio; they are saved to the conversation's project.
- Each conversation gets its own project, created on the first message. Generated files are ordinary project exports, so every advanced editor can open them.
- **Recent conversations** in the sidebar can be searched, renamed, pinned, archived and deleted. Deleting asks first and removes the conversation, not the files it made.
- Requests the Studio cannot honestly fulfil (upscaling, frame interpolation, voice cloning, lip sync, posting to social platforms) are named in the reply instead of being faked.

### Images

![An image conversation: the first render, a region edit, and four variations](screenshots/v11-image-chat.png)

Every image has **Variations**, **Regenerate**, **Edit a region** (drag a box, then describe the change), **Revise** (describe a change to the whole image) and **Download**; **Open in editor** selects the project and opens Image Studio (videos open the Video Editor). A region edit regenerates only the selected area through an SDXL inpainting mask; the rest of the image is kept.

Measured on an RTX 4050 Laptop GPU (6 GB): a 1344×768 SDXL image renders in about 40 s once ComfyUI is warm (the first request adds about a minute of model loading); four variations take about 2.5 minutes; a region edit takes about 40 s. Peak VRAM was 4.9 GB.

**Logos.** "Design a logo for …" returns four 1024×1024 marks in about 2 minutes. The marks are drawn without lettering and the brand name is kept out of the image prompt, because SDXL misspells names; add the name as real type in Logo Studio. The marks are raster images; vector tracing is not offered.

### Video

Wan 2.1 VACE 1.3B makes short clips: 832×480 (16:9), 480×832 (9:16) or 624×624, 16 frames per second, up to 5 seconds. A 3-second clip took 416 s with 5.05 GB peak VRAM. Attach a photo and say "animate this photo …": the photo becomes the first frame and the model generates the rest, so the scene is kept (measured SSIM to the photo 0.97 on the first frame and 0.94 on the last; 424 s for 3 s). The motion is gentle, such as a head turn or running rain; large movements are not offered. Longer or higher-resolution video is not offered on 6 GB.

### Reels from one prompt

![A reel in the chat with its automated checks](screenshots/v11-reel-chat.png)

“Create a 30-second Instagram reel about …” runs the whole pipeline: the AI provider writes a title, scenes, narration and visuals; Kokoro narrates; SDXL renders one picture per scene; FFmpeg assembles a 1080×1920 video with a title card and word-by-word captions. Automated checks then measure decoding, size, length against your request, audio, black stretches and loudness. They are measurements only, so watch the result. A 9-scene reel took about 7 minutes.

Revise in plain words: “change the second tip to …”, “remove the last scene”. The provider first names the scenes your request is about and then rewrites only those; every other scene, its picture and its narration take are reused. Changing one scene took 85 s instead of 7 minutes. Removals happen only when you ask to remove something.

### Narration, writing and editing

- “Narrate: "…"” reads quoted text with Kokoro; otherwise the provider writes the script first.
- Writing requests (scripts, captions, taglines) are answered by the chosen provider.
- “Edit this video …” with an attached clip queues the Auto Video Editor's analysis (transcript, retakes, pauses) and links to the editor for review.

## AI providers and credentials

![AI Providers & Engines](screenshots/v11-providers.png)

**AI Providers & Engines** (also Settings → AI Providers) lists Ollama, Anthropic Claude, OpenAI, Google Gemini, OpenRouter, Groq, Hugging Face, Replicate and any OpenAI-compatible endpoint. Claude Code, Codex CLI and Gemini CLI are shown when installed; they use their own sign-in and work with project files.

- **Keys** go to Windows Credential Manager (`CreativeLab/provider/<id>`), never to browser storage, project files, settings files, logs or exports. The browser only sees a masked hint such as `sk-…WXYZ`. Replace, remove and test are on each card, with a link to the provider's key page. Elsewhere than Windows, saving a key fails closed.
- **Permissions:** a cloud provider is used only after you tick *Allow cloud processing*; sending attachments needs a second tick. **Local-only mode** blocks every cloud provider.
- **Routing:** the chat header picks the provider and model for the conversation; the default provider is set in AI Providers. A fallback is used only if you choose one. Studio never switches to a paid provider on its own.
- **Usage & Costs** (Settings) counts requests and tokens per provider and month. A cost is shown only when the provider reports one (OpenRouter); otherwise check the provider's billing page. Optional monthly request and token budgets stop requests when reached.
- A test Studio database keeps its own provider settings and its own Credential Manager namespace, so tests never touch your real keys.

## Tools for assistants

The chat, the CLI and MCP share one typed tool set: `create_project`, `generate_image`, `edit_image`, `generate_logo`, `generate_video`, `create_reel`, `generate_voice`, `write`, `get_job_status`, `cancel_job`, `search_assets`, `export_project`. Every tool validates its arguments against a strict schema; none runs shell commands.

```
python creative_tools.py list
python creative_tools.py call generate_image "{\"project\": \"my-project\", \"prompt\": \"a lighthouse at dawn\"}"
```

`call` talks to the running Studio on loopback, so jobs share its queue. `mcp_server.py` exposes the same tools as `list_creative_tools` and `creative_tool`.

## Hardware

One GPU job runs at a time. ComfyUI and Ollama share a lease: before ComfyUI renders, Ollama models are unloaded, and ComfyUI frees its memory afterwards. SigLIP, Kokoro and the B-roll matcher run on the CPU.

## Installing the engines

All installs are explicit, pinned and hash-checked; nothing installs itself.

```
python setup_manager.py install-comfyui
python setup_manager.py comfy-models sdxl --approve-as "Your Name"
python setup_manager.py comfy-models wan-vace --approve-as "Your Name"
python setup_manager.py siglip-model --approve-as "Your Name"
```

ComfyUI is pinned to v0.48.0 (commit 96489a7, GPL-3.0) and runs in its own environment with custom nodes and API nodes disabled. SDXL base 1.0 (CreativeML Open RAIL++-M) and Wan 2.1 VACE 1.3B (Apache-2.0) are fetched at fixed revisions and checked against SHA-256 before an approval is recorded. Real-ESRGAN (academic-only training data) and RIFE (no published checksums) are held.

## B-roll matching

The Auto Video Editor can match B-roll by description (`hybrid`), by the picture itself with SigLIP (`siglip`), or by both (`fusion`). Thresholds were chosen on the development and validation clips only and then scored once on the held-out clips:

| Held-out set | hybrid | SigLIP | fusion |
| --- | --- | --- | --- |
| held-out-3 (new clips and stills) | precision 0.50, recall 0.20 | precision 0.71, recall 0.50 | precision 0.75, recall 0.30 |
| held-out-2 (studied earlier) | precision 0.20, recall 0.09 | precision 0.67, recall 0.18 | precision 0.17, recall 0.09 |

No method reaches 90 % precision and 80 % recall, so B-roll stays review-first: matches are proposals you accept or reject. Reproduce with `python tests/acceptance_broll_retrieval.py --held-out` (labels SHA-256 2750424b…).

## Navigation and consolidation

The sidebar is grouped as Workspace, Create, Production and System. Specialised tools live under the Create hubs (Images & Branding, Video & Reels, Animation & Film, Audio & Voice, Writing & Intelligence), Templates and Advanced Tools; each keeps its own page and address, and the command palette (Ctrl K) reaches every one.

| Change | Status |
| --- | --- |
| Image and Logo studios under Images & Branding; Data Visualization beside them | consolidated |
| Storyboards under Animation & Film | consolidated |
| AI Workflows, 3D Studio, Finishing Studio, Overview and history under Advanced Tools | consolidated |
| Duplicate provider screen (Settings → AI Providers was a second local-provider panel) | consolidated into AI Providers |
| Piper speech operation | removed after migration review (not installed, no model, no stored jobs); Kokoro narrates |
| InvokeAI, Motlab | not adopted; ComfyUI and HyperFrames cover them |
| Detector evasion | never offered; the Humanizer improves clarity and does not score text against detectors |
| Advertisement and Social as templates | deferred: Social Media Studio stays a tool under Video & Reels |
| Brand kits with approved creative memory | deferred: Brand Kits & Styles uses the existing per-project style manager |

The engine registry (`engines/registry.json`) and the integration registry (`integrations/v10-registry.json`) record each entry's decision: integrated, consolidated, removed, deferred, held or reference.

## Verification

- `python -m unittest discover -s tests` (unit and API tests, including `tests/test_v11.py`: routing, typed tools, masked keys, permissions, conversation lifecycle, reel revisions and ComfyUI graphs).
- `npm run typecheck`, `npm run lint`, `npm run build` and the Playwright specs in `studio-web/e2e`, including `chat.spec.ts` and `providers.spec.ts`.
- Live generation (SDXL, Wan, reels) needs the approved engines and is verified on the development machine, not in CI.
