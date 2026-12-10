# Motion production

Use the original procedural SVG prototypes as editable starting points. They are simplified illustrations, not copies of third-party styles, not AI-generated footage, and not photorealistic 3D. Render video with local FFmpeg and its SVG decoder. No network needed. Run:

```
python studio.py new motion-demo
python motion.py styles
python motion.py preview motion-demo hologram --title "Data pipeline"
python motion.py render motion-demo stat-chart --title "Illustrative metrics" --values 10 15 22 30 --seconds 3
python motion.py batch-plan --count 30 --theme "Cloud education" --audience "Engineers" --output reels-plan.csv
```

Open the exported SVG in a browser. The video renderer creates individual deterministic SVG frames, then uses FFmpeg to encode MP4; missing SVG decoder or H.264 encoder is a blocker. Rendered media requires ffprobe validation and human review. Chart values must be supplied and verified for real use; map-route is an abstract diagram not a geographic navigation route. Do not represent synthetic layers as real product internals.

HyperFrames is a high-priority external candidate: use its official documentation to install a pinned reviewed release in an isolated workspace, author HTML compositions, preview and render via its documented CLI. Its adapter and actual integration tests remain pending. Lemo-Opuscar and Claude Video Effects remain optional, license-review required; do not redistribute their style packs. ReelFactory and Higgsfield are disabled external references, no sign-in, remote installer or spend performed. Before any paid run require the exact current quote, concurrency limits, account authorization, maximum budget and explicit approval. Do not attempt to evade provider moderation. Raw generated clips are not finished reels.

The uploaded starter guide inspired general production techniques: hook, short script, script review, timed captions, licensed voice/music/SFX and final QA. No paid guide text or external prompt collections copied. Original recipes are in reel-factory/. Word timing and beat alignment require actual audio analysis or supplied timings. This release includes cue planning and a CSV batch planner, not automated voice, music or external inference.
