# V9 license and dependency inventory

V9 adds no production dependency package or model weight. The existing npm lockfile pins the frontend dependency graph. The Python lock lists the FastAPI application and test dependencies at exact versions.

| Component | Version or source | License and release scope |
| --- | --- | --- |
| Creative Lab and original V9 code | This repository | No root license was located. Third-party terms apply to their respective dependencies |
| React, React DOM, Zustand, Radix primitives, Tailwind and Vite | Exact versions in the npm lock | MIT. Distributed frontend dependencies |
| Lucide | 0.577.0 | ISC |
| Inter via Fontsource | 5.2.8 | SIL Open Font License 1.1 |
| resvg-js | 2.6.2 | MPL-2.0. Reused unmodified via npm for SVG rasterization |
| FastAPI, Starlette, Pydantic and Uvicorn | Exact versions in the Python lock | See installed distributions for individual MIT/BSD terms |
| FFmpeg and ffprobe | System tools reported by Doctor | Exact licensing depends on build and enabled components. No binaries redistributed |
| Open-Higgsfield | Local checkout 0d3ca015337493acf3c98c91d45332ab0de646cd | MIT for the reviewed application checkout. Separate weights and provider terms |
| DreamShaper 8 | Existing provider catalog and local file | Weight rights were unclear in that catalog. Inference and redistribution were deferred |
| Ollama, llama.cpp, Piper, whisper.cpp, ComfyUI, Blender | Optional locally installed tools | Verify exact runtime and weight terms separately before production or redistribution |
| Playwright, axe, Gitleaks and Bandit | Development and evidence only | Excluded from the Studio application runtime |

The supplied Creative Lab logo is published as two transparent raster exports from the matching local brand kit. Telegram Web A and K served as interaction references under their respective GPLv3 source terms. The Studio redesign uses original code and Creative Lab assets. [Reference and branding details](workspace.md)

Source and dependency evidence is available in the [npm lockfile](../../studio-web/package-lock.json), [Python lock](../../requirements-v8.txt), [provider review](providers.md) and [security report](security.md). Generate a CycloneDX Node inventory with `npm sbom --prefix studio-web --sbom-format cyclonedx` and a Python inventory with `python -m pip inspect` in the Studio environment.

Screenshots, test videos, waveforms and cues are synthetic. Production projects need their own provenance, commercial-use terms and approval records. The nested SCORE and rea-video archives and their media are excluded from distribution.
