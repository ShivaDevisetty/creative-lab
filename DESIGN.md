# Creative Lab Studio design

Creative Lab is a desktop-first, local creative production workspace. The shell keeps tool discovery, the active project, and the editing stage within reach. The same component vocabulary applies to settings, previews, catalogs and renders.

- The supplied Creative Lab logo is the only identity mark. Serve the original transparent raster assets locally from `studio-web/public/brand/`.
- Use Inter for the application, system controls for inputs and compatible Lucide icons for commands. Keep headings, row labels and metadata distinct with type and spacing.
- The nine appearance palettes are defined in `studio-web/src/themes.ts`. Palette primaries and secondaries feed semantic tokens. Foreground accents are adjusted for contrast on neutral and selected surfaces. Preserve existing project colors.
- Use shallow panels for lists and previews. Compact rows, search, the icon rail and collapse controls keep navigation usable in narrow spaces. Settings occupies a separate, searchable surface with stable deep links.
- Use shared buttons, fields, switches, notices and panels across routes. Match interactive controls with a visible label, accessible name, or tooltip. Keep drop zones, destructive confirmations, render status, and errors tied to real application state.
- Use short opacity and transform transitions for drawers, dialogs and notices. Respect both system and application motion preferences. Keep keyboard focus and user feedback available during reduced motion.

Telegram Web provided interaction reference for compact grouped navigation, searchable settings, and clear active states. Creative Lab uses its own layouts, app identity and source code.
