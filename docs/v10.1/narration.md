# Narration with Kokoro-82M

Audio Studio → **Narration with Kokoro** turns a script into a mastered, word-aligned narration WAV on this
computer. Nothing is uploaded.

![Narration panel after a render](screenshots/narration.png)

## Install and approve (once)

```
python setup_manager.py install-kokoro
python setup_manager.py kokoro-model --approve-as "Your name"
python setup_manager.py engines        # "kokoro": {"ready": true, ...}
```

- `install-kokoro` creates `.local-runtime/engines/kokoro/venv` from `engines/kokoro-requirements.txt`.
  - The base Python must be 3.10–3.13. Set `STUDIO_KOKORO_BASE_PYTHON` if Studio runs on a newer one.
  - Every wheel is hash-pinned and installed with `--no-deps`. That includes CPU-only `torch 2.6.0+cpu` from the PyTorch index.
  - The download is about 250 MB.
- `kokoro-model` downloads `hexgrad/Kokoro-82M` at revision `f3ff357…`: `config.json`, `kokoro-v1_0.pth` and the English voices, about 340 MB.
  - It refuses weights that do not match SHA-256 `496dba11…ad1e4`.
  - With `--approve-as`, it records the reviewer, licence, source, size and voice hashes in `kokoro-v1_0.pth.approval.json`.
- Weights and environments live under `.local-runtime/`, which is ignored by Git.

### Licences

- Kokoro 0.9.4, misaki 0.9.4 and the Kokoro-82M weights: Apache-2.0.
- spaCy and `en_core_web_sm`: MIT.
- num2words: LGPL-2.1, used unmodified as a library.
- `misaki[en]` would also install `phonemizer-fork` and espeak-ng, both GPL-3.0. They are **deliberately not installed**. Kokoro's convenience pipeline imports them, so `engines/kokoro_runner.py` calls misaki's dictionary G2P and the model directly.

## What it does

| Step | Behaviour |
| --- | --- |
| Script | **Split into sentences** splits on line breaks and sentence-ending punctuation. Each sentence stays editable. |
| Voice, language, speed | 28 English voices: American (`a…`) and British (`b…`), female and male. Speed is 0.5–2×. |
| Pronunciation | Write `[Nakamura](/nˌɑkəmˈʊɹə/)` to set a word's phonemes. Words missing from the dictionary are **skipped**, and listed under the sentence and in the report. |
| Takes | Each sentence is cached by text, take number, voice and speed. **Regenerate** makes a new take of that sentence only. **Generate sentence previews** synthesizes missing takes for listening. |
| Render | Joins the takes with the chosen pause and masters them. Mastering is two-pass `loudnorm`, then `alimiter`, at 48 kHz, to the LUFS target (default −16) with a −1.5 dBTP ceiling. |
| Alignment | Faster Whisper transcribes the master. The report shows, per sentence, what was heard and the word error rate (WER) against the script, plus captions timed per word. |
| Timeline | **Insert into timeline** copies the WAV into project media, then adds it on the **voice** bus at the chosen start. If the timeline has no captions yet, it also adds the aligned captions. The timeline needs footage first. |
| Films | Animated Short Film has an optional **Narration** track. It plays on the voice bus, and music, if present, is ducked under it. |
| Cancel and cleanup | Cancel stops the job and the Kokoro process. Only finished takes are kept. Takes the saved narration no longer uses are deleted when it is saved. |

The same features are available over the API:

- `GET /api/narration/status`
- `POST /api/narration/split`
- `GET` and `PUT /api/projects/{slug}/narration`
- `POST /api/projects/{slug}/narration/takes`, `…/render` and `…/insert`
- `GET …/narration/takes/{file}` and `…/narration/report/{output}`

## Measured (2026-12-12, CPU only, RTX 4050 laptop)

| Measure | Result |
| --- | --- |
| Speed | Real-time factor 0.29–0.35: 140 s of speech synthesized in about 43 s. A render of 5 sentences took 26.5 s wall time, including alignment. |
| Model load | 7–11 s per job |
| Peak memory | 1.3 GB for 5 sentences; 1.9 GB for 30 sentences in one job |
| Loudness | −16.35 / −16.23 / −16.14 / −16.0 LUFS and −1.48 to −1.5 dBTP against a −16 / −1.5 target |
| Accuracy, 5 sentences with pronunciation hints | WER 0 after normalisation ("Dr." = "Doctor", "16" = "sixteen") |
| Accuracy, 30 varied sentences, no hints, 2 voices | WER 5.7% over 318 words (details below) |
| Regeneration | Changing one of 5 sentences: 1 take generated, 4 reused |
| Cancellation | Cancelled 4 s into a 20-sentence job: no output and no partial takes |
| Timeline | Narration plus 9 aligned captions inserted on the voice bus; 30 s 1080×1920 export rendered |

Breakdown of the 5.7% WER on the 30-sentence set:

- **Real errors:**
  - 4 words skipped as out-of-dictionary: Kubernetes, Okonkwo, Rodriguez and npm. All four were flagged.
  - "PyTorch" was heard as "Torch".
  - "27 percent" was transcribed without "percent". This has not been checked by listening.
- **Formatting differences between script and transcript:**
  - "3.2.1" and "321"
  - "e-mail" and "email"
  - "kilometres" and "kilometers"
  - "dot com" and ".com"

Evidence is kept locally in `.local-runtime/evidence/narration-kokoro.json`, outside Git.

**No human listening test has been run.** The WER above measures intelligibility to Faster Whisper, not naturalness. Listen before publishing.

## Limits

- English only. Other languages need the GPL espeak-ng phonemizer. Installing it requires its own licence approval.
- No voice cloning. Only Kokoro's bundled synthetic voices are used. Chatterbox stays pending.
- Kokoro runs on CPU. The GPU stays free for Whisper and Ollama.
