# Creative Lab workspace

The updated shell starts at [Studio](http://127.0.0.1:8765/). Overview puts the active project, recent files, actual render work and engine readiness in one view.

| Previous Overview | Updated Overview |
| --- | --- |
| ![Previous V9 layout with promotional banner](screenshots/before-overview.png) | ![Updated V9 layout with recent work and production activity](screenshots/overview-light.png) |

See the [dark Overview](screenshots/overview-dark.png) and [dark Appearance panel](screenshots/appearance-dark.png). Browser verification captures every creative studio, mobile navigation and the command palette. [Reproduce verification](verification.md)

## Navigation

- **Workspace** groups Overview, Projects, Creative Workspace and Asset Library.
- **Creative Studios** contains the editing tools, including Storyboard Studio for measured reference-video cuts. The Logo and Graphic Design entry opens the existing logo route.
- **AI and Automation** opens the existing workflows, with provider and model management in Settings.
- **Resources** contains styles, templates, fonts, icons and prompts. Project-specific editing style bundles remain in Creative Workspace.
- **Production** groups Render Queue, Exports and Production History. History filters finished and interrupted jobs and shows the selected project's available CLI records.
- **System** groups Settings and Help and Documentation. Older hashes, including `#engine-manager`, remain usable.

Use **/** for sidebar search or **Ctrl/Cmd+K** for the command palette. Toggle a group's header to hide its tools. The star in the toolbar saves the current tool to Favorites. Recently opened tools appear above the main groups. For a narrow workspace, collapse the sidebar to icons or use the mobile drawer.

## Settings

| Category | What you can do |
| --- | --- |
| General | Select the project Studio restores at startup. |
| Appearance | Choose Telegram Blue, Ocean, Graphite, Emerald, Midnight, Copper, Rose, Monochrome, or Classic Purple. Set light, dark or system mode, apply a custom accent, adjust density, or restore the defaults. |
| Workspace and Projects | Set the inspector width and whether new graphics, storyboard, chart, cue and workflow editor sessions autosave. |
| AI Providers and Assistants / AI Models | Check loopback services and review reported models and terms. Follow documented local engine setup and assistant handoff. |
| Creative Engines | Check executable paths, the engine catalog and selected-project approval records. |
| Rendering and Export / Assets and Storage | Open per-project composition, delivery and resource controls. Inspect file counts and project media sizes. |
| Privacy and Security | Review local file, request and inference boundaries. |
| Notifications / Keyboard Shortcuts | Choose terminal render alerts and find working shortcuts. |
| Diagnostics and Performance / About | Check readiness, versions, reported CPU, GPU, memory and acceleration. Download the diagnostic JSON and view version and license information. |

Preferences use the existing local SQLite database. The additional fields have defaults, and existing clients can still read and update the original appearance, sidebar and project selection. Palette changes affect the application, while project render and design colors come from their own documents.

## Editing workspace

Graphics, timeline and cube preview offer a collapsible, resizable property inspector. The focus command fills the browser work area with the editor. Timeline and graphical editing retain existing project files, preview, operation-specific controls, and render presets.

Provider endpoint configuration, model storage, binary installation and inference opt-in are managed in the local service environment. Studio uses one active render worker. Settings exposes the state and controls supported by this installation. [Provider configuration](providers.md) · [Capabilities and limits](capabilities.md)

## Branding and references

The supplied multi-color spiral is used in the sidebar, header, startup screen, favicon, manifest, About page and README. The 128 px and 512 px transparent raster exports come from the matching local brand kit. The icons in the web manifest support browser and launcher use where the browser supports shortcuts. No service worker is required for the local site.

The separately reviewed GPLv3 Telegram Web A and K projects informed compact search, grouped navigation and selection affordances. The Studio redesign uses original Creative Lab code, layout and assets. [Telegram Web A](https://web.telegram.org/a/) · [Telegram Web K](https://web.telegram.org/k/) · [Web A source](https://github.com/Ajaxy/telegram-tt) · [Web K source](https://github.com/morethanwords/tweb)
