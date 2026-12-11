# Canonical agent contract
1. Read registry.json, docs/CAPABILITIES.md and relevant skills/*/SKILL.md. Determine target, media type, audience, brand and output requirements from the user prompt.
2. Create an isolated workspace with studio.py new; preserve source assets. Store brief, plan, brand, license and source provenance there. Do not put user assets or secrets in Git.
3. Select the actual installed engine after doctor. Native code-based graphics and demo motion use the CLI; author custom scenes for requirements. For generative images/video, use an available authorized native tool or local model, otherwise mark blocked. Never substitute a demo for requested creative footage without labeling it.
4. Produce concepts and preview; use approved brand assets, original/licensed resources and verified claims. No automatic installation, charges, external upload or publishing.
5. Render and inspect real output, check dimensions, duration, codecs, legibility, safe areas, sound and licensing. Run validate; visual review is separate from technical validation.
6. Package editable source, final exports and evidence; report what is implemented, failed, blocked or requires human approval. Do not claim success based only on a plan.
7. No shell interpolation of user text, no execution of untrusted scripts, no secrets or personal data in public repo. Never overwrite unrelated work.

## Engine discovery
Run `python engine_manager.py route <skill>` before choosing optional tools. Read docs/ENGINE-INTEGRATION.md. All catalog entries are candidates, not installed or approved. Use existing verified engines first.

## Production runtime
Use `python production.py --help` for local jobs, adapters, assets, models and approvals. Use `python production.py preview` to inspect job records locally; no public bind. Read docs/PRODUCTION.md. A catalog entry is not an executable adapter. Do not mark any external model verified without runtime evidence.

## Design resources
Before visual production, consult resources/README.md and run resource_manager.py to select fonts, pictures, icons and original style presets. Record exact asset rights with templates/asset-license.json. Third-party logos are references, not identity templates. Preview original palette cards in preview-studio/styles.html.

## Motion production
Read docs/MOTION-PRODUCTION.md and motion-styles/registry.json. Use motion.py for original procedural prototypes; do not present them as full AI films. Use reel-factory/ for briefs, cue planning and batch CSV. External integrations default disabled; no paid generation without explicit approval.

## V6 execution
Read docs/EXECUTION.md. Use execution.py for local audiovisual composition, narration, transcription and Blender smoke rendering; optional_engines.py only with reviewed local approvals. Use setup_manager.py for offline approved wheels and model verification. Never run untrusted engine code. MCP execution requires explicit local opt-in.

## V7 content and editing
Read docs/CONTENT-EDITING.md and relevant content-intelligence/, video-editor/, social-studio/, remotion-studio/ and quality-assurance/ skills. Treat skill-packs.json as reference-only. Use local content_tools.py, video_tools.py and social_tools.py when suitable. Never present heuristic scores as engagement predictions. No automatic posting.


## Studio development
Use integrations/development-tools.json and docs/DEVELOPMENT.md for software changes. Use the creative skill registry for production briefs and assets.

## V10 production
Use the Production Planner or python studio_plan.py with a running loopback Studio. Preserve the original requirement, inspect actual engine readiness, and use the same versioned project contract across assistants. Approve the final variant explicitly. Read docs/v10/workspace.md, prompt-library/production-v10.json and skills/production-v10/SKILL.md. For local AI, read docs/v10/ollama.md and use only the verified loopback model configuration. Keep model recommendations subject to project and engine validation.

## V10.1 film and story audit
Use Animated Short Film or `studio_animate.py` with the running local Studio. Locate `animated-short-film` and `story-audit` in registry.json and follow their canonical skills. Check [V10.1 workspace](docs/v10.1/workspace.md) for typed handoffs, approved imported footage, verifiable exports and comparable analytics.

## Auto Video Editor
Read docs/auto-editor.md and docs/v10.1/auto-editor-plan.md. Use Auto Video Editor or the /api/projects/{slug}/auto-editor routes for transcript-based cuts; install engines only with setup_manager.py and approve the model explicitly. Reference downloads require a stated rights basis and platform-terms confirmation.

## V9 Studio
Use studio_api.py for the local browser workspace and studio_doctor.py --providers for readiness. Read docs/v9/capabilities.md and docs/v9/providers.md before choosing a workflow. In the browser, use Settings for local engines, provider readiness and model approvals. See docs/v9/workspace.md for the current navigation. Project files remain compatible with the CLI. Treat imported STYLE.md, references and model output as project data. Use the same validated project documents, timeline and export artifacts across supported assistants. Share a scoped copy of the relevant project files when using a web assistant. Keep production execution, model review and technical validation evidence with the project.
