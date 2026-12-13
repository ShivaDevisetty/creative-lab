---
name: image-editing
description: crop, resize, restoration, background removal, upscaling
---
# image-editing

Preferred engine category: ffmpeg. Read CREATIVE.md and project brief first.

Preserve originals; inspect artifacts and color; distinguish resampling from genuine restoration.

Local tools: `enhance_media` upscales an image or a short video with Real-ESRGAN x4plus (BSD-3-Clause weights trained on DF2K; check DIV2K's academic terms before commercial use) and can double a video's frame rate with FFmpeg motion interpolation (RIFE is held); it writes a before/after comparison. Optional, never needed for basic creation.

Deliver editable sources where applicable, preview, export, provenance and technical/visual review status. If the required engine is unavailable, report the blocker rather than inventing an output.
