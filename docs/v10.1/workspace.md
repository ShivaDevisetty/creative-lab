# Creative Lab V10.1 Preview 1

Start the local Studio with the [existing installation commands](../../README.md#install-and-start-on-windows). V10.1 uses the existing Python and npm dependencies. FFmpeg and ffprobe handle media. Keyed video also requires the FFmpeg libvpx VP9 encoder and decoder.

## Animated Short Film

1. Open a project and import the source assets in **Asset Library**. Open **Animated Short Film** and enter the idea, duration, frame rate and aspect ratio. Create a guided outline or choose **Draft with local model** if Ollama is enabled and its configured planning model is available.
2. Add the story and edit each shot. Enter its location, action, consequence, poses and props before and after the shot. Attach a motion clip and its starting offset for any shot you want to preview or render. Studio reports frame-total and written continuity issues.
3. Under **Character and references**, choose one composed opening image for single-frame handoff, or separate opening, identity and environment images for multiple-reference handoff. Review each actual asset and record its provenance and observations before approving. The ordered references can also include shot-specific final stills, props, vehicles, style and sound.
4. Save, then open **Prompts and assembly** and review the prompt package. The master prompt becomes available after the reference, story and continuity checks pass. Export the JSON to securely hand off with the approved references. Choose the external engine separately and check that it supports the target duration and reference roles before uploading anything.
5. Assign actual imported motion footage and choose the audio treatment. Confirm usage rights. Save again, then choose **Approve final assembly** and confirm the render. The queue offers playback and download. Inspect the output before delivery.

Drafts default to 30 seconds, 24 fps and 16:9. Choose 24 or 30 fps and 16:9, 9:16 or 1:1. Assembly uses imported moving clips and can preview one shot at half the final canvas size. A continuous take uses one clip. At 16:9, the final canvas is 1920 × 1080. Camera tests work on supplied 2D stills. Low angle and arc presets use the framing drawn into the supplied plate.

## Finishing Studio

- **Green and blue screen** exports an RGBA PNG from a still or transparent VP9 WebM from an even-sized clip up to 45 seconds. Select the screen color and set similarity, edge softness and despill. Studio decodes the resulting alpha and checks for usable foreground and cutout. Open the output over the checkerboard and inspect it before use.
- **Replace background** composites the keyed foreground over a separate imported still, with landscape, vertical and square canvases. Both sources require usage rights. Video composites keep available original audio and export H.264/AAC MP4.
- **Camera library** renders reusable 2D plate tests at 960 × 540, 24 fps. Inspect the supplied framing and movement before assembling footage.
- **Sound measurements** reads up to ten minutes of existing audio. Set the threshold and minimum duration for quiet intervals. The JSON report includes integrated loudness, range and true peak. Use it alongside Audio Studio and Video Editor to make and verify edits.

## Story Audit

Import a local CSV or JSON export with 4–250 rows or paste the data. Mark its provenance as authorized or synthetic. Compare a single platform, channel, topic, format and observation period, with optional publication and duration filters.

Required CSV columns are `id,platform,channel,topic,format,published,days_observed,seconds`. Add at least one rankable metric, such as `views`. Optional columns include `title,likes,comments,shares,saves,watch_minutes,average_seconds,completion,transcript`. Use ISO dates and a completion fraction from 0 to 1. To include timed excerpts, use a JSON array with the same fields and `segments` arrays containing `start`, `end` and `text`. Times are in seconds.

Studio shows higher and lower cohorts, excluded rows, missing metrics, their medians and transcript evidence. Likes per view uses rows with nonzero views and known likes. Cohort comparisons show associations. Keep the original script next to the chosen revision and export the audit JSON when approved. Optional local AI can suggest a revision using the configured writing model.

## Assistants and CLI

Claude Code can invoke the project command `/animate`. Codex and Gemini use the same film and audit endpoints via the Python CLI. Run these commands with the loopback Studio already running:

```powershell
.\.venv\Scripts\python.exe studio_animate.py PROJECT draft "A lantern is passed across a dark workshop" --seconds 30
.\.venv\Scripts\python.exe studio_animate.py PROJECT show
.\.venv\Scripts\python.exe studio_animate.py PROJECT save edited-film.json --revision 0
.\.venv\Scripts\python.exe studio_animate.py PROJECT prompts
.\.venv\Scripts\python.exe studio_animate.py PROJECT preview 1
.\.venv\Scripts\python.exe studio_animate.py PROJECT render --approve
.\.venv\Scripts\python.exe studio_animate.py PROJECT audit video-export.csv --source "Authorized channel export" --provenance authorized
```

Replace `PROJECT` with an existing project slug. Use the current revision from `show` when saving existing work. Browser assistants use a deliberate transfer of the approved package.

See the [capability ledger](status.md) for remaining work, [architecture](architecture.md) for the storage and rendering contract, and the [Ollama guide](../v10/ollama.md) for model availability and configuration.
