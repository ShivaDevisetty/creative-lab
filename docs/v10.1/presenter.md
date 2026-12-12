# Presenter segmentation

Finishing Studio → **Presenter** separates the presenter from the background in every frame, without a green screen. From that
matte it renders:

- **Presenter layer**: a transparent WebM of the presenter (VP9 with alpha) for compositing elsewhere. The lossless matte
  (`<output>.matte.mkv`) is saved beside it.
- **Text behind the presenter**: a HyperFrames motion component (Kinetic text by default) drawn over the background, with the
  presenter laid back on top so the words pass behind their head.
- **Measured crops**: full-body, medium, close-up and custom crops sized from the measured head and body in every frame. They
  play as a shot sequence with eased transitions on a 9:16, 4:5, 1:1 or 16:9 canvas.

Each result has a report (`<output>.json`; summary in **Open result**) with per-frame bounds, speed, mask stability and, for
crops, the crop rectangle per keyframe and its coordinate mapping.

## Install and approve (once)

```
python setup_manager.py install-faster-whisper        # provides onnxruntime; skip if already installed
python setup_manager.py segment-model --approve-as "Your name"
```

The model is PP-HumanSeg 2023mar from OpenCV Zoo, pinned to commit `f12e127`:

| Check | Result |
| --- | --- |
| File | `human_segmentation_pphumanseg_2023mar.onnx` (Git LFS object) |
| Size | 6,163,938 bytes |
| SHA-256 | `552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24`, verified before the file is kept |
| Licence | Apache-2.0 for the model directory and its code (PaddlePaddle authors, ported by OpenCV); commercial use permitted |
| Runtime | onnxruntime (MIT), already in the Faster Whisper environment; no new packages |
| Hardware | CPU only; no GPU or VRAM used |

Approval writes `human_segmentation_pphumanseg_2023mar.onnx.approval.json` under `.local-runtime/models/pphumanseg/`. Every job
re-checks the hash and the approval. The weights stay out of Git.

## How it works

1. FFmpeg decodes every frame at 192 × 192. PP-HumanSeg returns a person probability for each pixel.
2. **Temporal stabilisation** (0–0.9, default 0.5) blends each frame with the previous matte. Where the probability jumps by
   more than 0.5 (real motion), the new value is kept, so moving hands do not leave trails.
3. **Corrections** force a rectangle into (*keep*) or out of (*remove*) the presenter over a time range. Use them for a
   microphone, a chair back or a missed hand. Up to 20 per job.
4. The matte is scaled to the frame with a contrast curve (**Edge sharpness**, default 2.5) and used as alpha.
5. For crops, the runner measures the head from the top of the matte down to the neck: the narrowest row after the head's
   widest point, before the shoulders. Head position, head height and subject bottom are smoothed over about one second
   (median, then mean). Shot heights are 2.5 head heights (close-up), 4.4 (medium) and the whole subject plus margin (full),
   with headroom above the head. When the frame cannot hold a shot, the crop keeps the head in view, and the report shows the
   share of frames that were *limited by frame*. Transitions use smoothstep between the two shots' crops.

**Coordinate mapping:** `output_xy = (source_xy - [x, y]) / [w, h] × canvas`, with `x, y, w, h` taken from the keyframe at that time
(fractions of the source, listed under `crops.sequence` and per shot under `crops.variants`).

## Measured (2026-12-12, CPU)

Fixtures:
- An 18-second cut of a public-domain U.S. Navy interview (1080p, two speakers, one cut).
- 14 seconds of a CC-licensed Wikimania 2024 vertical interview (two people standing).
- A 60-second NIOSH interview.

All three are from Wikimedia Commons, kept locally and not in Git.

| Measurement | Result |
| --- | --- |
| Segmentation speed | 3.8–4.2 ms per frame (about 8× faster than real time at 30 fps) |
| Peak memory of the segmentation process | 88 MB (FFmpeg not included) |
| Frame-to-frame mask change, raw → stabilised | 0.37 % → 0.22 % (Navy cut); 3.8 % → 2.5 % (Wikimania); 5.3 % → 4.1 % (NIOSH, 60 s) |
| Text behind presenter: pixels changed inside the graphic box | 0.0 % on the presenter (matte > 90 %); 16.2 % on the background (the letters); 0.0 % outside the text window |
| YuNet faces inside the matte | 89 % mean of the face box (Navy, 36 faces); 91 % (Wikimania, 56 faces). The face box includes some background at its corners |
| Head measured | 481 of 506 presenter frames (Navy, first 20 s); 600 of 600 (Wikimania) |
| Crops: face found in sampled frames of every shot | 100 % (four renders, 9:16, 16:9 and 4:5) |
| Crops on Wikimania (4:5) | close-up face height 0.31 of the canvas; medium 0.16; full 0.15 (width-limited, heads kept in view) |
| Job wall time (18 s, 1080p) | matte layer 29 s (VP9 alpha encode dominates); text behind 44 s (includes HyperFrames); crop sequence 12–14 s |
| Cancel during segmentation | cancelled in about 4 s; no staged output or temporary folder left |

The browser test `e2e/presenter.spec.ts` runs the panel end to end: rights gate, a correction, text behind the presenter,
a 1:1 crop sequence, both reports and an axe check. The screenshot is at
[screenshots/presenter.png](screenshots/presenter.png).

## Limits

- No pixel ground truth was available for these clips, so accuracy is measured with the proxies above. The OpenCV Zoo README
  reports mIoU 0.8996 on its own evaluation set; that is not reproduced here.
- The matte is 192 × 192 scaled up, so hair, fingers and fast hand edges are soft. Corrections are rectangles, not brushes.
- With several people the matte covers everyone, and crops frame the highest head. Use a custom crop for anyone else.
- Graphics in the source (lower thirds) that sit over the presenter count as foreground.
- A wide source cropped to a close-up is enlarged. The report lists each shot's scale and marks above 1.5× as soft.
- Clips up to 120 seconds (45 seconds for the transparent WebM layer).
