# V10 Production Planner and Preview Gallery

1. Create a project in **Creative Workspace** and import local footage, stills, overlays or audio in **Asset Library**.
2. Open **Production Planner** and enter the exact requirement. Choose the local project sources and confirm rights. Use the constraints fields to edit assumptions. Reference URLs are stored for handoff. Import authorized files to measure them.
3. Use **Analyze reference media** to measure cut candidates, colors, audio peaks and onsets. Review observations and edit the generated `STYLE.md` guidance. Choose the desired treatment in the style field. Studio reads the measured source analysis for cuts. Style guide prose is available for editorial use.
4. Use **Analyze requirement**, inspect or override eligible stages, then **Validate plan** and **Generate previews**. Video defaults to four variants. The actual quality and framing choices are recorded in each manifest.
5. In **Preview Gallery**, select two videos to synchronize and compare. Add a timed note, replace captions over a range, regenerate a slot or combine the timeline, treatment, audio and captions of compatible previews. **Open in Video Editor** archives the saved draft before loading an editable variant.
6. Choose **Approve final** when ready to render at the saved output dimensions. Download and check the result. **Exports** offers technical validation.

Changing the material requirement creates a new revision. Previous outputs remain visible in the gallery. Render Queue shows worker state and errors. Stages without a measurable percentage use indeterminate progress.

**Audio Studio** shows a decoded waveform with an adjustable trim region and fractional start/length fields. **AI Workflows** shows the graph of local analysis, waveform and approved text steps. Dependency checkboxes offer the same ordering as graph connectors. **Writing Studio** uses the configured local model for scripting, ideas and editing. **Settings → AI Providers and Assistants → Ollama → Advanced Configuration** controls the models and task profiles used by these tools. [Local inference guide](ollama.md)

## Assistant and prompt workflow

**Prompt Library** and **Instructions and Guides** share the versioned registry. Search, favorite, edit, copy, import or export a prompt. **Use in project** saves edited text in the project revision history.

Claude Code, Codex and Gemini CLI can run the same contract from the repository. Browser assistants need a deliberately shared, scoped copy. Studio runs its core jobs on your machine and requires no assistant billing credentials.

Start Studio and run the following with the appropriate Python environment and project slug.

```powershell
python studio_doctor.py --providers
python studio_plan.py your-project requirement .\creative-request.txt --footage source.mp4 --confirm-rights
python studio_plan.py your-project reference
python studio_plan.py your-project analyze
python studio_plan.py your-project validate
python studio_plan.py your-project previews
python studio_plan.py your-project show
python studio_plan.py your-project final <finished-variant-id> --approve
```

Supply `--confirm-rights` and `--approve` only after the project owner confirms them. The CLI exchanges validated JSON over loopback and uses the same production queue as the browser.

[Verification](verification.md) · [Architecture](architecture.md) · [Requirement status](status.md)
