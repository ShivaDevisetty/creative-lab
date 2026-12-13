import { lazy, Suspense, useState, type ReactNode } from 'react';
import { ChevronRight, ExternalLink, Search } from 'lucide-react';
import { defaults, preferences, projectPath, readableBytes, useResource, useStudio, type Media, type Project } from './data';
import { Button, Empty, Field, Loading } from './ui';
import { logo, palettes, themePreview, useResolvedTheme, type Palette } from './themes';
import { DoctorPanel, ProviderPanel, useProvider } from './v9';
const AIProviders = lazy(() => import('./ai-providers').then(module => ({ default: module.AIProviders })));
const UsageCosts = lazy(() => import('./ai-providers').then(module => ({ default: module.UsageCosts })));
import { OpenSourceIntegrations } from './production-resources';
import { settingSections, type Page, type SettingsSection } from './navigation';
import packageInfo from '../package.json';

const OllamaSettings = lazy(() => import('./ollama-settings').then(module => ({ default: module.OllamaSettings })));
const OllamaModelRegistry = lazy(() => import('./ollama-settings').then(module => ({ default: module.OllamaModelRegistry })));
const repo = 'https://github.com/ShivaDevisetty/creative-lab';
const shortcuts = [
  ['Open command palette', 'Ctrl / Cmd + K'],
  ['Search sidebar tools', '/'],
  ['Toggle editor focus', 'Alt + Shift + F'],
  ['Close a dialog, menu, or focus mode', 'Esc'],
  ['Move through command results', '↑ / ↓'],
  ['Open the selected command', 'Enter'],
  ['Reach controls in order', 'Tab / Shift + Tab'],
] as const;

function SettingsPanel({ title, detail, children }: { title: string; detail?: string; children: ReactNode }) {
  return <section className="panel settings-panel">
    <div className="settings-panel-head"><h2>{title}</h2>{detail && <p className="muted">{detail}</p>}</div>
    <div className="settings-panel-body">{children}</div>
  </section>;
}

function Toggle({ label, detail, value, change }: {
  label: string; detail?: string; value: boolean; change: (checked: boolean) => void;
}) {
  return <label className="setting-row"><span><strong>{label}</strong>{detail && <small>{detail}</small>}</span>
    <input type="checkbox" role="switch" checked={value} onChange={event => change(event.target.checked)} /></label>;
}

function Appearance() {
  const prefs = useStudio(state => state.prefs);
  const [custom, setCustom] = useState(prefs.custom_accent || palettes[prefs.palette].primary);
  const theme = useResolvedTheme(prefs.theme);
  return <SettingsPanel title="Appearance" detail="Apply a theme across every Studio workspace.">
    <div className="settings-fields">
      <Field label="Appearance"><select value={prefs.theme} onChange={event => preferences({ theme: event.target.value as typeof prefs.theme })}>
        <option value="system">Follow system</option><option value="light">Light</option><option value="dark">Dark</option>
      </select></Field>
      <Field label="Interface density"><select value={prefs.density} onChange={event => preferences({ density: event.target.value as typeof prefs.density })}>
        <option value="comfortable">Comfortable</option><option value="compact">Compact</option>
      </select></Field>
    </div>
    <fieldset className="theme-picker"><legend>Color theme</legend>
      <div className="theme-grid">{Object.entries(palettes).map(([id, palette]) => {
        const selected = id === prefs.palette;
        return <label key={id} className="theme-card">
          <input type="radio" name="studio-palette" checked={selected} onChange={() => {
            preferences({ palette: id as Palette, custom_accent: null }); setCustom(palette.primary);
          }} />
          <span style={themePreview(id as Palette, theme)} className="theme-preview" aria-hidden="true"><i /><b><em /><em /></b></span>
          <strong>{palette.name}</strong>
        </label>;
      })}</div>
    </fieldset>
    <form className="accent-controls" onSubmit={event => { event.preventDefault(); preferences({ custom_accent: custom }); }}>
      <Field label="Custom accent color"><input type="color" value={custom} onChange={event => setCustom(event.target.value)} /></Field>
      <div className="actions"><Button type="submit" disabled={custom.toLowerCase() === prefs.custom_accent?.toLowerCase()}>Apply accent</Button>
        {prefs.custom_accent && <Button type="button" variant="ghost" onClick={() => { preferences({ custom_accent: null }); setCustom(palettes[prefs.palette].primary); }}>Use preset accent</Button>}</div>
    </form>
    <Toggle label="Collapse desktop sidebar" value={prefs.collapsed} change={collapsed => preferences({ collapsed })} />
    <Toggle label="Reduce motion" detail="Uses static transitions throughout Studio. System reduced-motion settings also apply." value={prefs.reduce_motion} change={reduce_motion => preferences({ reduce_motion })} />
    <div><Button onClick={() => {
      preferences({ theme: defaults.theme, palette: defaults.palette, density: defaults.density, collapsed: defaults.collapsed,
        reduce_motion: defaults.reduce_motion, custom_accent: null });
      setCustom(palettes[defaults.palette].primary);
    }}>Reset appearance</Button></div>
  </SettingsPanel>;
}

function LocalModels() {
  const connection = useProvider();
  return <div className="stack">
    <ProviderPanel connection={connection} title="Installed models" />
    <Suspense fallback={<p role="status">Loading model registry…</p>}><OllamaModelRegistry /></Suspense>
    <SettingsPanel title="Model requirements">
      <p>Connect a local provider to see reported models, sizes, and license information. Generation models (SDXL, Wan 2.1, SigLIP) are installed with <code>setup_manager.py</code> after you review and approve their exact licence and checksum.</p>
      <DocLink path="docs/v10/ollama.md">Provider setup and hardware requirements</DocLink>
    </SettingsPanel>
  </div>;
}

function Storage({ project, navigate }: { project?: Project; navigate: (page: Page) => void }) {
  const url = project ? projectPath(project.slug) : null;
  const assets = useResource<Media[]>(url && url + '/assets');
  const exports = useResource<Media[]>(url && url + '/exports');
  return <SettingsPanel title="Project storage" detail="Saved project files and rendered media are stored in your Creative Lab repository.">
    {project && <code>{'projects/' + project.slug + '/'}</code>}
    {!project && <Empty title="No project selected" detail="Open a project to see its storage usage." />}
    {([['Source media', assets, 'Asset Library'], ['Finished exports', exports, 'Exports']] as const).map(([label, data, target]) =>
      <Loading key={label} {...data} retry={data.refresh}>{data.data && <div className="setting-row">
        <span><strong>{label}</strong><small>{data.data.length} files · {readableBytes(data.data.reduce((sum, item) => sum + item.bytes, 0))}</small></span>
        <Button onClick={() => navigate(target)}>Open {target}</Button>
      </div>}</Loading>)}
    <DocLink path="docs/v9/architecture.md">Project files and backup locations</DocLink>
  </SettingsPanel>;
}

export function DocLink({ path, children }: { path: string; children: ReactNode }) {
  return <a className="doc-link" href={path ? repo + '/blob/main/' + path : repo} target="_blank" rel="noreferrer">{children}<ExternalLink size={14} aria-hidden /></a>;
}

export function SettingsWorkspace({ section, changeSection, projects, project, navigate, engines }: {
  section: SettingsSection; changeSection: (section: SettingsSection) => void; projects: Project[]; project?: Project;
  navigate: (page: Page) => void; engines: ReactNode;
}) {
  const [query, setQuery] = useState('');
  const prefs = useStudio(state => state.prefs);
  const tokens = query.toLowerCase().trim().split(/\s+/);
  const entries = settingSections.filter(([, title, , keys]) => tokens.every(token => (title.toLowerCase() + ' ' + keys).includes(token)));
  let content: ReactNode;
  switch (section) {
    case 'general': content = <SettingsPanel title="General">
      <Field label="Project to open at startup"><select value={project?.slug || ''} onChange={event => preferences({ project: event.target.value })}>
        <option value="">No project</option>{projects.filter(item => !item.archived).map(item => <option value={item.slug} key={item.slug}>{item.title}</option>)}
      </select></Field>
      <p className="muted">Studio restores the most recently selected project.</p>
    </SettingsPanel>; break;
    case 'appearance': content = <Appearance />; break;
    case 'workspace': content = <SettingsPanel title="Workspace and Projects">
      <Toggle label="Autosave new editor sessions" detail="Applies to layered graphics, storyboards, charts, sound cues, and workflows." value={prefs.editor_autosave}
        change={editor_autosave => preferences({ editor_autosave })} />
      <Field label="Inspector width"><input type="range" min={220} max={420} step={10} value={prefs.inspector_width}
        onChange={event => preferences({ inspector_width: Number(event.target.value) })} /></Field>
      <p className="muted">{prefs.inspector_width} px on wide displays</p>
      <Button onClick={() => navigate('Projects')}>Manage projects</Button>
    </SettingsPanel>; break;
    case 'providers': content = <div className="stack"><Suspense fallback={<p role="status">Loading providers…</p>}><AIProviders /></Suspense>
      <details className="panel"><summary>Ollama advanced configuration</summary><div className="stack production-details">
        <Suspense fallback={<p role="status">Loading Ollama configuration…</p>}><OllamaSettings /></Suspense></div></details></div>; break;
    case 'usage': content = <Suspense fallback={<p role="status">Loading usage…</p>}><UsageCosts /></Suspense>; break;
    case 'backup': content = <SettingsPanel title="Backup and Recovery" detail="Everything Studio keeps is a local file you can copy.">
      <p>Projects live in <code>projects/</code>. The job database, conversations and provider settings live in <code>.local-runtime/</code>
        (<code>studio-v8.sqlite3</code>, <code>conversations.sqlite3</code>, <code>providers.json</code>). Stop Studio, then copy these to back up; copy them back to restore.</p>
      <p>API keys are kept in Windows Credential Manager, not in these files, so a backup never contains them. Re-enter keys after restoring on another computer.</p>
      <DocLink path="docs/v11/workspace.md#ai-providers-and-credentials">Providers and credential storage</DocLink>
    </SettingsPanel>; break;
    case 'models': content = <LocalModels />; break;
    case 'engines': content = engines; break;
    case 'rendering': content = <SettingsPanel title="Rendering and Export">
      <div className="setting-row"><span><strong>Render worker</strong><small>One local job at a time</small></span><Button onClick={() => navigate('Render Queue')}>Open render queue</Button></div>
      <div className="setting-row"><span><strong>Composition settings</strong><small>Resolution, frame rate, and output filename belong to each project.</small></span><Button onClick={() => navigate('Video Editor')}>Open video editor</Button></div>
      <div className="setting-row"><span><strong>Delivery</strong><small>Preview, validate, and package finished output.</small></span><Button onClick={() => navigate('Exports')}>Open exports</Button></div>
    </SettingsPanel>; break;
    case 'storage': content = <Storage project={project} navigate={navigate} />; break;
    case 'privacy': content = <SettingsPanel title="Privacy and Security">
      <p>Studio serves your workspace on loopback. File access is scoped to project directories and editing-style imports are validated as data.</p>
      <p>Cloud AI providers are off until you add a key and allow cloud processing for that provider. Sending images or other media needs a separate permission. Keys stay in Windows Credential Manager and are never returned to the browser.</p>
      <p>AI requests run typed creative tools only; no provider can run shell commands.</p>
      <Button onClick={() => changeSection('providers')}>Review AI provider permissions</Button>
      <DocLink path="docs/v9/security.md">Security model and verification</DocLink>
    </SettingsPanel>; break;
    case 'notifications': content = <SettingsPanel title="Notifications">
      <Toggle label="Render completion and failure" detail="Show an in-app message when an active render finishes or fails." value={prefs.render_notifications}
        change={render_notifications => preferences({ render_notifications })} />
    </SettingsPanel>; break;
    case 'shortcuts': content = <SettingsPanel title="Keyboard Shortcuts"><dl className="shortcut-list">{shortcuts.map(([action, key]) =>
      <div className="setting-row" key={action}><dt>{action}</dt><dd><kbd>{key}</kbd></dd></div>)}</dl></SettingsPanel>; break;
    case 'diagnostics': content = <DoctorPanel />; break;
    case 'integrations': content = <OpenSourceIntegrations />; break;
    case 'about': content = <SettingsPanel title="About Creative Lab">
      <div className="about-lockup"><img src={logo} alt="" width={64} height={64} /><div><strong>Creative Lab</strong><p className="muted">Version {packageInfo.version}</p></div></div>
      <div><Button onClick={() => changeSection('integrations')}>Browse open-source integrations</Button></div>
      <DocLink path="">GitHub repository</DocLink><DocLink path="README.md">Documentation</DocLink>
      <DocLink path="docs/v10.1/status.md">V10.1 capability status</DocLink><DocLink path="docs/v9/licenses.md">Third-party licenses and acknowledgments</DocLink>
    </SettingsPanel>; break;
  }
  return <div className="settings-layout">
    <aside className="panel settings-index" aria-label="Settings navigation">
      <label className="search-box"><Search size={16} aria-hidden /><input type="search" aria-label="Search settings" placeholder="Search settings" value={query}
        onChange={event => setQuery(event.target.value)} onKeyDown={event => {
          if (event.key === 'Enter' && entries[0]) { changeSection(entries[0][0]); setQuery(''); }
        }} /></label>
      <nav aria-label="Settings categories">{entries.map(([id, title, Icon]) =>
        <button key={id} type="button" className="nav-item" aria-current={id === section ? 'page' : undefined}
          onClick={() => { changeSection(id); setQuery(''); }}><Icon size={16} aria-hidden /><span>{title}</span><ChevronRight size={13} aria-hidden /></button>)}</nav>
      {!entries.length && <p className="muted">No matching settings</p>}
    </aside>
    <div className="settings-content" key={section}>{content}</div>
  </div>;
}

export function HelpWorkspace({ configure }: { configure: (section: SettingsSection) => void }) {
  return <div className="stack">
    <SettingsPanel title="Work from a project"><p>Create a project, import media into its Asset Library, then choose a studio to edit and render. The Render Queue reports actual progress and Exports holds finished media.</p>
      <DocLink path="README.md">Setup and first project</DocLink><DocLink path="docs/v9/capabilities.md">Studio capabilities</DocLink>
    </SettingsPanel>
    <SettingsPanel title="Get help"><div className="actions"><Button onClick={() => configure('diagnostics')}>Open Creative Lab Doctor</Button>
      <Button onClick={() => configure('shortcuts')}>View keyboard shortcuts</Button></div><DocLink path="docs/DEVELOPMENT.md">Development and verification</DocLink></SettingsPanel>
  </div>;
}
