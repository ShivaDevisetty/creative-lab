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
- Requests the Studio cannot honestly fulfil (voice cloning, lip sync, posting to social platforms) are named in the reply instead of being faked. Upscaling and smoother motion are separate steps: press **Enhance** under a finished image or video.
- The **Brand kit** picker in the chat header applies a kit to every request in the conversation (see Brand kits below).

### Images

![An image conversation: the first render, a region edit, and four variations](screenshots/v11-image-chat.png)

Every image has **Variations**, **Regenerate**, **Edit a region** (drag a box, then describe the change), **Revise** (describe a change to the whole image) and **Download**; **Open in editor** selects the project and opens Image Studio (videos open the Video Editor). A region edit regenerates only the selected area through an SDXL inpainting mask; the rest of the image is kept.

Measured on an RTX 4050 Laptop GPU (6 GB): a 1344×768 SDXL image renders in about 40 s once ComfyUI is warm (the first request adds about a minute of model loading); four variations take about 2.5 minutes; a region edit takes about 40 s. Peak VRAM was 4.9 GB.

**Logos.** "Design a logo for …" returns four 1024×1024 marks in about 2 minutes. The marks are drawn without lettering and the brand name is kept out of the image prompt, because SDXL misspells names; add the name as real type in Logo Studio, or press **Export SVG** under a mark (see Logo vectors below).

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

The chat, the CLI and MCP share one typed tool set: `create_project`, `generate_image`, `edit_image`, `generate_logo`, `vectorize_logo`, `generate_video`, `create_reel`, `enhance_media`, `generate_voice`, `write`, `get_job_status`, `cancel_job`, `search_assets`, `export_project`. Image, logo, video and reel tools take an optional brand `kit`. Every tool validates its arguments against a strict schema; none runs shell commands.

```
python creative_tools.py list
python creative_tools.py call generate_image "{\"project\": \"my-project\", \"prompt\": \"a lighthouse at dawn\"}"
```

`call` talks to the running Studio on loopback, so jobs share its queue. `mcp_server.py` is a standard-library MCP server (stdio, JSON-RPC) that offers every typed tool by name, plus read-only engine discovery and readiness; set `CREATIVE_LAB_STUDIO_URL` for a Studio on another loopback port. Register it with an assistant, for example `claude mcp add creative-lab -- python mcp_server.py`.

## Hardware

One GPU job runs at a time. ComfyUI and Ollama share a lease: before ComfyUI renders, Ollama models are unloaded, and ComfyUI frees its memory afterwards. SigLIP, Kokoro and the B-roll matcher run on the CPU.

## Installing the engines

All installs are explicit, pinned and hash-checked; nothing installs itself.

```
python setup_manager.py install-comfyui
python setup_manager.py comfy-models sdxl --approve-as "Your Name"
python setup_manager.py comfy-models wan-vace --approve-as "Your Name"
python setup_manager.py siglip-model --approve-as "Your Name"
python setup_manager.py comfy-models esrgan --approve-as "Your Name"   # optional upscaling, 67 MB
python setup_manager.py install-vtracer                                # logo vector export
```

ComfyUI is pinned to v0.48.0 (commit 96489a7, GPL-3.0) and runs in its own environment with custom nodes and API nodes disabled. SDXL base 1.0 (CreativeML Open RAIL++-M) and Wan 2.1 VACE 1.3B (Apache-2.0) are fetched at fixed revisions and checked against SHA-256 before an approval is recorded. Real-ESRGAN x4plus (BSD-3-Clause, 67 MB) is pinned to its v0.1.0 release file, whose SHA-256 matches the copy kept in Git LFS by lllyasviel/Annotators; its training data includes DIV2K, published for academic research, so check before commercial use. VTracer 1.0.0 (MIT or Apache-2.0) installs as a hash-pinned binary wheel. RIFE stays held: its weights have no pinned source or checksum.

## B-roll matching

The Auto Video Editor can match B-roll by description (`hybrid`), by the picture itself with SigLIP (`siglip`), or by both (`fusion`). Thresholds were chosen on the development and validation clips only and then scored once on the held-out clips:

| Held-out set | hybrid | SigLIP | fusion |
| --- | --- | --- | --- |
| held-out-3 (new clips and stills) | precision 0.50, recall 0.20 | precision 0.71, recall 0.50 | precision 0.75, recall 0.30 |
| held-out-2 (studied earlier) | precision 0.20, recall 0.09 | precision 0.67, recall 0.18 | precision 0.17, recall 0.09 |

No method reaches 90 % precision and 80 % recall, so B-roll stays review-first: matches are proposals you accept or reject. In the closure, Gemma 3 4B was asked to look at each of SigLIP's candidates and confirm it before placing: on development and validation it confirmed too many wrong pictures (placed precision fell from 0.75 to 0.38 and from 1.0 to 0.50, recall with review unchanged), so it was removed without spending the held-out set; thresholds and text-only prompts were not tuned again. Reproduce with `python tests/acceptance_broll_retrieval.py --held-out` (labels SHA-256 2750424b…).

## Quality and acceptance closure

Everything below was measured on the development machine (RTX 4050 Laptop GPU, 6 GB; 15.7 GB RAM) with synthetic briefs and generated or licensed media. Automated reviews are signals for a person, not proof of quality.

### Reels that hit the requested length

![A branded 30-second reel in the chat: 30.0 s of 30 s requested, checks passed](screenshots/v11-brand-reel.png)

The length is settled before anything is rendered. The provider is asked for a word budget that leaves room for the title, pauses and ending; Kokoro then speaks the script, and if it does not fit, Studio first adjusts the title, pauses and ending, then the speaking speed (0.92–1.12, learning how Kokoro's speed really changes the length), and finally asks the provider to reword only the scenes it may change (all scenes of a new plan, only the named scenes of a revision). Words are never cut; clips are cut on the frame grid, so the video ends exactly on the planned length. Quality checks fail a reel more than 0.5 s from the request.

Live: a 30-second Fernhill Bakery reel came back with a 21-word script after its claims were corrected; Studio reworded it to 58 words, spoke it at 0.949 and delivered **30.000 s** (earlier unfitted reel: 32.03 s). Without a fit (for example a given plan with no editable scenes) the reel is still rendered, and the length check fails visibly.

### Claims, advice and instructions

Before narration, the provider lists the script's factual statements, advice and instructions with a verdict (sound, doubtful, wrong, unsafe, unverifiable). Flagged lines in scenes Studio may change are rewritten once and reviewed again; whatever is still flagged is shown under the reel as **Check these claims before publishing**. Your brief and any links you paste count as sources, so your own statements about your business are not "corrected"; fiction is labelled and not fact-checked, but in a factual script a claim cannot escape by being called fiction. On six deliberately wrong and six correct lines, qwen3:4b flagged all six wrong ones and none of the correct ones (two runs, about 25 s each). It has no web access: an unflagged claim is not proven.

### Pictures that look wrong

Each scene picture is reviewed by Gemma 3 4B (a checklist: requested elements visible, malformed hands or faces, fused or impossible objects, unnatural colours, things out of place) and by SigLIP (does the picture match its own scene description better than the others'). A flagged scene is regenerated once with a new seed and the better result is kept; anything still flagged is listed under the reel. On 12 SDXL frames labelled beforehand, Gemma caught 2 of 6 clearly defective frames and flagged none of 4 clean ones; SigLIP ranked every frame's own description first. So it catches some defects and misses most: watch the reel.

### Brand kits

![A brand kit: colours, typography, style, captions, voice, logos, watermark and platform templates](screenshots/v11-brand-kit.png)

**Brand Kits & Styles** keeps several kits. Each has colours, heading and body fonts, card lettering (sans-serif, serif, monospace), heading case and size, an image style and an avoid list, caption font, colours, position and size, a watermark logo with corner and opacity, a narration voice and speed, uploaded logos and reference media (checked by FFprobe, up to 64 MiB), and lengths and shapes for Instagram, TikTok, YouTube Shorts, YouTube, LinkedIn and Instagram posts. Pick a kit in the chat header: image, logo, video and photo-animation prompts get the style and avoid list, logos use its colours, and reels use its palette, lettering, captions, voice, watermark and platform template. In the live reel above the kit's colours, serif uppercase title, caption highlight, British voice and corner watermark were all applied. A logo in use as the watermark cannot be deleted.

### Logo vectors

![Export SVG under a logo mark: path-only SVG, knockouts and lockups](screenshots/v11-logo-vector.png)

**Export SVG** under a logo mark traces it with VTracer into colour paths and writes: the SVG, a transparent PNG, dark and light one-colour knockouts (light shapes become holes, not white paint), a brand-colour version when a kit is chosen, and side-by-side and stacked lockups in which the brand name is live `<text>` you can edit. Every SVG is checked to contain paths and no embedded raster. On an SDXL test mark: 22 paths, SSIM 0.978 to the source, 2.6 s; on a wheat mark generated in the chat with the Fernhill Bakery kit and exported from the browser: 83 paths, similarity 0.975, nine files ([the variants and lockup](screenshots/v11-logo-vector-files.png)). The lockup canvas is sized generously and then trimmed to what actually renders, so a long bold name is never clipped. Potrace was not adopted (GPL-2.0, one colour only).

### Enhancement (optional)

![Enhance under a reel: upscale 2× or 4× and optional smoother motion](screenshots/v11-enhance.png)

**Enhance** under an image or video upscales it 2× or 4× with Real-ESRGAN x4plus through ComfyUI's own upscale nodes, and for video can also double the frame rate with FFmpeg motion-compensated interpolation (not RIFE, which stays held). It writes the result and a before/after comparison (the source resized with Lanczos on the left). Frames are upscaled one at a time, ComfyUI halves its tile size on a GPU out-of-memory, inputs are limited to about one megapixel, 4096 px output and 160 frames, and the job takes the shared GPU lease. Measured: a 1024 px image to 2048 px in 17 s (4.4 GB VRAM peak) and to 4096 px in 18 s; a 49-frame 832×480 Wan clip to 1664×960 at 32 fps in 279 s (5.7 s per frame, 4.2 GB VRAM); interpolation alone in 5 s. Edges are crisper; fine texture is smoothed into a slightly painted look, which is typical of this model, so compare before keeping it. ComfyUI must have been started after the model was installed; otherwise Studio says so instead of failing obscurely.

### Assistants over MCP

Claude Code 2.1 connected to `mcp_server.py` (a temporary `--mcp-config`, only the Creative Lab tools allowed) and, through tool calls alone, created a project, generated an SDXL image (done in about 35 s) and polled it to completion; its enhance call then failed because the running ComfyUI predated the upscale model, which is why that check now exists. Gemini CLI 0.60 is installed but signed in with an API key that is not configured here (HTTP 401), and Codex CLI is not installed, so neither was tested live.

### Providers

A test runs local fake OpenAI, Anthropic and Gemini servers and checks the real adapters end to end: each provider's model list is discovered, each request goes to the right endpoint with the right key header and the key never appears in a reply, attachments need the second permission and are then refused for cloud providers (cloud vision is not wired), Ollama failing with no fallback configured sends nothing anywhere, and a failing cloud model moves on only to the fallback you listed and says so. No live cloud call was made: no keys or spending authorization were provided. Cloud image and video generation is not wired; local engines render all media.

### Performance

Measured on a separate ComfyUI instance with the same seeds and prompts, before and after starting it with `--fast fp16_accumulation`:

| Job | Before | After |
| --- | --- | --- |
| SDXL 1344×768, one image including model load | 35.0 s, 37.3 s | 31.8 s |
| SDXL, two images | 62.4 s, 61.2 s | 57.6 s |
| Wan 2.1 VACE 1.3B, 3-second clip | 418.6 s, 419.0 s | 383.5 s |

Peak VRAM stayed at 5.1–5.7 GB. Pictures are visually equivalent side by side (SSIM to the baseline 0.993 and 0.893 for two SDXL subjects, 0.905 for Wan: the same composition with small texture differences). Studio now starts ComfyUI with these flags; a ComfyUI that was already running keeps its old settings until it is restarted. Keeping models in system RAM between jobs was not adopted, because RAM already peaks at 15.2–15.4 of 15.7 GB during these jobs.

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
| Brand kits | built: several kits with logos, colours, fonts, captions, watermark, voice, references and platform templates, applied from the chat; creative memory learned from approvals is not built |

The engine registry (`engines/registry.json`) and the integration registry (`integrations/v10-registry.json`) record each entry's decision: integrated, consolidated, removed, deferred, held or reference.

## Verification

- `python -m unittest discover -s tests` (unit and API tests, including `tests/test_v11.py`: routing, typed tools, masked keys, permissions, provider routing against local fake APIs, conversation lifecycle, reel length fitting, claim review, reel revisions, ComfyUI graphs, brand kits, logo vectors and enhancement).
- `npm run typecheck`, `npm run lint`, `npm run build` and the Playwright specs in `studio-web/e2e`, including `chat.spec.ts`, `providers.spec.ts` and `brand-kits.spec.ts`.
- Live generation (SDXL, Wan, reels) needs the approved engines and is verified on the development machine, not in CI.
