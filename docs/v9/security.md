# V9 local security verification

Studio is a single-user application bound to loopback. Its browser boundary covers foreign origins, DNS rebinding hostnames and cross-site requests. The operating-system account, local browser profile and installed tool executables participate in the trust boundary.

| Severity | Finding or boundary | Control and verification | Residual risk |
| --- | --- | --- | --- |
| Medium | Existing SVG validation accepted document types | V9 rejects DTDs, caps document size and checks the namespace in a streaming parser. Regression tests cover malformed XML and UTF-16 entity declarations | Visual and rights review remain separate |
| Medium | Local media, filenames and archives cross the HTTP boundary | Filename allowlists, project path checks and linked-file rejection. Style import reads a small manifest and style file in memory with strict bounds. API tests cover traversal and project-scoped records | Media decoders and project storage remain within the local operating-system boundary |
| Medium | Optional AI services can implement their own cloud inference and redirects | Studio accepts literal loopback HTTP only, uses no proxy or redirects, allowlists model calls and rejects known remote metadata and image URLs. Negative tests use loopback fixtures | Configure independent providers for offline operation before inference |
| Medium | Long-running operations consume resources | Serialized queue, input caps, FFmpeg timeouts, staged publication and process-tree cancellation. Browser regression covers cancellation, retry and error reporting | A hard crash can leave private scratch files. Independent inference workers may continue after Studio cancels retrieval |
| Low | Browser styles use dynamic values | CSP allows self-origin scripts and stylesheets, with inline style attributes for geometry and progress. SVG files get a sandbox policy | Reassess the boundary for any remote deployment |
| Low | One Studio session can access all projects available to the account | Same-origin session cookie, mutation header, parameterized queries and independent route validation | Multiple users and tenant isolation are outside the deployment model |

## Reproduce

- `gitleaks git --log-opts=--all --redact=100 .` with Gitleaks 8.30.1. For uncommitted changes, use `gitleaks dir --redact=100 <reviewed-source-snapshot>` with an explicit snapshot of release files.
- `bandit -ll -ii -f json <runtime-python-files>` with Bandit 1.9.4. The initial run identified the SVG parser finding described above. The rerun passed with zero medium-or-higher findings at medium-or-higher confidence.
- `npm audit --prefix studio-web --audit-level=high` and `pip-audit --no-deps --disable-pip -r requirements-v8.txt`. Both audits reported zero known vulnerabilities at verification time.
- `npm sbom --prefix studio-web --sbom-format cyclonedx`. The generated SBOM stays in the ignored local runtime directory. CI has read-only repository permissions and uploads synthetic browser evidence.
- `python -m unittest discover -s tests -v` for origin, session, CSRF, input and provider boundary tests.

The SQLite backup API preserved the existing local database before V9 restarted. V9 uses the existing database location and schema. Project folders, approvals and media stay in the original workspace.

Hosted TLS, accounts, payments, webhooks, cloud storage, remote ingestion and container scanning are outside this deployment. The review used the listed scanners, targeted negative tests and source review. See [license inventory](licenses.md) and [local provider controls](providers.md).
