# Studio security and local data

See the [V9 security verification](v9/security.md) for provider, parser and archive controls, scan evidence and residual risks.

Studio listens on loopback and requires a same-origin browser session for the API. It checks the host, origin and browser fetch-site metadata. Mutations require the Studio request header and bounded request bodies. The frontend and media responses apply content security policies.

Validated project slugs and flat filenames restrict operations to project directories. Studio rejects traversal, linked roots or files, staging paths and reserved device names. Uploads check file size and media signatures before exclusive publication. Render commands use fixed arguments and validated specifications. The queue owns a single worker lock and reserves output names until jobs finish.

Cancellation stops the render process tree. Normal completion and cancellation clean supervised scratch files. Startup recognizes finished exports already linked into place before an interrupted database update. Other interrupted jobs are marked failed. A hard OS crash can leave private scratch data.

The trust boundary includes your operating-system account and locally installed executables. File signatures establish format candidates. Media decoders still process file contents. Keep FFmpeg and dependencies patched. Store project media, credentials, approvals and model weights locally. Use the dependency and HTTP checks in the [development guide](DEVELOPMENT.md) as evidence within their tested scope.
