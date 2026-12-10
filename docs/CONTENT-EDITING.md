# V7 content intelligence and post-production

Nine upstream skill packs are recorded in integrations/skill-packs.json. They are reference-only; no third-party code, style assets or plugins copied or installed. Check exact revisions, licenses and dependencies before adoption. Official Remotion skills are the preferred upstream guidance. Remotion's own license is separate.

Local commands:

- python content_tools.py hooks hooks.txt
- python content_tools.py beats script.txt --wpm 150
- python video_tools.py silence PROJECT clip.mp4
- python video_tools.py grade PROJECT clip.mp4 graded.mp4
- python video_tools.py master PROJECT voice.wav mastered.wav
- python video_tools.py contact PROJECT clip.mp4 sheet.jpg
- python video_tools.py validate PROJECT clip.mp4 instagram-reel
- python social_tools.py card PROJECT cover.svg --title "A clear headline" --preset youtube-thumbnail

Import source assets using production.py asset. Silence detection produces suggestions only. Color grade is a mild SDR adjustment, not S-Log3 conversion. Loudness uses measured two-pass normalization with a -14 LUFS target; listen and independently measure final output. Contact sheets and SVG cards require human review. Hook scoring is a simple heuristic, not predicted engagement. Beat timing is an estimate. Feed preview is local and illustrative. For actual reels use execution.py timeline.

Retake selection, multicamera synchronization, rotoscoping, word-level animation, automated content research, full carousel rendering and reusable Remotion components are workflow guidance only. No account connections, scraping, automated messaging or publishing. No upstream runtime/license audit completed.