# Studio development

The [development registry](../integrations/development-tools.json) records pinned commits, licenses, intended uses, dependencies and verification. The [creative registry](../registry.json) covers media production briefs and assets.

- For UI work, use Impeccable audit and critique, UI/UX Pro Max spacing and control guidance, and Taste Skill visual and browser checks. Use screenshots with synthetic assets.
- For interaction changes, use Emil's animation review. Keep frequent keyboard actions immediate, use short transitions for drawers and dialogs, and preserve feedback under reduced motion.
- For framework changes, use public Context7 documentation and confirm recommendations against the pinned dependency version.
- For reviews, use Ponytail reuse-first guidance and ECC testing patterns. Test the concrete user flow and existing security boundary.
- Use optional Graphify for source-only architecture analysis. Use VS Code workspace TypeScript and the existing typecheck command.

## Install selected project skills

Impeccable, review-animations, Ponytail, ECC e2e-testing and UI/UX Pro Max live under `.agents/skills/`. To reproduce the installation, use the Codex skill-installer helper with `--repo OWNER/REPO --ref REVISION --path SKILL_PATH --dest .agents/skills`. Obtain the exact values from the registry. Claude Code and Gemini read the same registry and selected skill files through their project instructions.

The upstream copies are local and ignored by Git. Preserve upstream licenses and notices before redistributing any copies. Studio startup requires no skill packs, hooks, MCP server or external account.

## Verify and measure

Use the lint, build, Python and Playwright commands in the [README](../README.md). The frontend build typechecks before Vite. Run `npm run typecheck --prefix studio-web` separately as needed. The browser suites check existing Studio routes and Settings categories with axe WCAG A and AA tags through 2.2. They save synthetic screenshots, an MP4 and media probe evidence. The redesign suite also verifies text contrast for all nine palettes in light and dark modes. Automated scans and keyboard checks do not establish full assistive-technology conformance.

Run `npm audit --prefix studio-web` and `python -m pip check`. In an isolated tool environment, use `pip-audit --no-deps --disable-pip -r requirements-v8.txt`. See the [V9 performance evidence](v9/performance.md) for the benchmark and its scope.

For a code graph, install `graphifyy==0.9.129` in an isolated development environment. Stage only reviewed Python files and `studio-web/src/` in a new ignored directory. Exclude projects, runtime state, dependencies, builds, models and secrets. From the staged directory run `graphify extract . --code-only` with `GRAPHIFY_BACKEND=none`.
