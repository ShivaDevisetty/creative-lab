---
name: quality-assurance
description: validation, packaging, review
---
# quality-assurance

Preferred engine category: ffmpeg. Read CREATIVE.md and project brief first.

Check actual output files, dimensions, durations, codecs, visual quality, licensing and delivery manifest.

Automated reviews that are not human review: `fact_check.py` (claims, advice and instructions, flagged for a person), `media_qc.py` (Gemma 3 defect checklist and SigLIP subject consistency; measured to catch 2 of 6 clearly defective frames) and `logo_vector.verify` (real vector paths). Report them as signals.

Deliver editable sources where applicable, preview, export, provenance and technical/visual review status. If the required engine is unavailable, report the blocker rather than inventing an output.
