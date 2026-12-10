import React, { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { Activity, ArrowDownToLine, ArrowUpRight, AudioLines, BookOpen, ChevronRight, Clapperboard, Cpu, Film, Folder, GalleryHorizontal, Image, LayoutDashboard, Layers3, Menu, PanelLeftClose, PanelLeftOpen, Plus, ScanLine, Search, Settings, Sparkles, Type, X } from 'lucide-react';
import '@fontsource-variable/inter';
import './style.css';
import { api, entryName, fileUrl, notify, preferences, projectPath, titleCase, useQueue, useResource, useStudio, type Catalog, type Engines, type Entry, type Job, type Media, type Operations, type Preferences, type Project } from './data';
import { Button, Empty, ErrorState, Field, Loading, Modal, Skeleton } from './ui';

const MediaLibrary = lazy(() => import('./media').then(module => ({ default: module.MediaLibrary })));
const RenderForm = lazy(() => import('./editors').then(module => ({ default: module.RenderForm })));
const TimelineEditor = lazy(() => import('./editors').then(module => ({ default: module.TimelineEditor })));
const GraphicStudio = lazy(() => import('./v9').then(module => ({ default: module.GraphicStudio })));
const StoryboardStudio = lazy(() => import('./v9').then(module => ({ default: module.StoryboardStudio })));
const ChartStudio = lazy(() => import('./v9').then(module => ({ default: module.ChartStudio })));
const WorkflowStudio = lazy(() => import('./v9').then(module => ({ default: module.WorkflowStudio })));
const AudioWorkspace = lazy(() => import('./v9').then(module => ({ default: module.AudioWorkspace })));
const ObjectStudio = lazy(() => import('./v9').then(module => ({ default: module.ObjectStudio })));
const LocalImage = lazy(() => import('./v9').then(module => ({ default: module.LocalImage })));
const DoctorPanel = lazy(() => import('./v9').then(module => ({ default: module.DoctorPanel })));
const StyleManager = lazy(() => import('./v9').then(module => ({ default: module.StyleManager })));
const DeliveryPanel = lazy(() => import('./v9').then(module => ({ default: module.DeliveryPanel })));

const groups = [
  [['Overview', LayoutDashboard], ['Projects', Folder], ['Creative Workspace', Layers3], ['Asset Library', GalleryHorizontal]],
  [['Image Studio', Image], ['Logo Studio', ScanLine], ['Video Editor', Film], ['Motion Graphics', Sparkles], ['Audio Studio', AudioLines], ['Social Media Studio', Layers3]],
  [['Storyboards', BookOpen], ['3D Studio', Layers3], ['Data Visualization', Activity], ['AI Workflows', Sparkles]],
  [['Styles and Templates', GalleryHorizontal], ['Fonts and Icons', Type], ['Prompt Library', BookOpen]],
  [['Render Queue', Activity], ['Engine Manager', Cpu], ['Exports', ArrowDownToLine], ['Settings', Settings]],
] as const;
type Page = typeof groups[number][number][0];
const allPages = groups.flatMap(group => [...group]);
const pageId = (page: Page) => page.toLowerCase().replaceAll(' ', '-');
const fromHash = () => allPages.find(([page]) => '#' + pageId(page) === window.location.hash)?.[0] || 'Overview';
const descriptions: Record<Page, string> = {
  Overview: 'Create projects, organize media and move work through production.',
  Projects: 'Create, open and archive local projects.',
  'Creative Workspace': 'Write the brief and review the creative choices for this project.',
  'Asset Library': 'Import, review and manage project media.',
  'Image Studio': 'Compose layered graphics, resize existing images and export locally.',
  'Logo Studio': 'Design an editable logo or render a geometric SVG starter.',
  'Video Editor': 'Assemble a timeline with trimmed clips, separate audio tracks and timed captions.',
  'Motion Graphics': 'Render an original procedural motion style from the bundled collection.',
  'Audio Studio': 'Extract audio from footage or master an audio file.',
  'Social Media Studio': 'Create editable social cards and preview exported images as a feed.',
  Storyboards: 'Plan editable shots or start from measured cut candidates.',
  '3D Studio': 'Preview a local cube and adjust its camera, material and lighting.',
  'Data Visualization': 'Edit project data and export deterministic charts.',
  'AI Workflows': 'Check local providers and run validated project workflow steps.',
  'Styles and Templates': 'Browse creative references and save selections to a project.',
  'Fonts and Icons': 'Browse font families and icon sources for your project.',
  'Prompt Library': 'Reuse original briefs and review the reference catalog.',
  'Render Queue': 'Monitor local render jobs, inspect failures and retry when ready.',
  'Engine Manager': 'Check installed tools, model prerequisites and local approval records.',
  Exports: 'Review, validate and download rendered media.',
  Settings: 'Manage your local Studio preferences.',
};

function App() {
  const [page, setPage] = useState<Page>(fromHash);
  const [create, setCreate] = useState(false);
  const [palette, setPalette] = useState(false);
  const [query, setQuery] = useState('');
  const [mobile, setMobile] = useState(false);
  const mobileToggle = useRef<HTMLButtonElement | null>(null);
  const drawer = useRef<HTMLElement | null>(null);
  const prefs = useStudio(state => state.prefs);
  const activeCount = useQueue(state => state.jobs.filter(job => job.status === 'running' || job.status === 'queued').length);
  const projects = useResource<Project[]>('/projects');
  const useTools = ['Audio Studio', 'Image Studio', 'Logo Studio', 'Video Editor', 'Motion Graphics', 'Social Media Studio'].includes(page);
  const useCatalog = ['Motion Graphics', 'Social Media Studio', 'Styles and Templates', 'Fonts and Icons', 'Prompt Library', 'Engine Manager'].includes(page);
  const catalog = useResource<Catalog>('/catalog', useCatalog);
  const operations = useResource<Operations>('/operations', useTools);
  const engines = useResource<Engines>('/engines?refresh=true', page === 'Engine Manager');
  const settings = useResource<Preferences>('/preferences');
  const project = projects.data?.find(item => item.slug === prefs.project && !item.archived);
  const slug = project?.slug || '';
  const usesDocuments = ['Storyboards', 'Data Visualization', 'AI Workflows'].includes(page);
  const files = useResource<Media[]>(slug ? projectPath(slug) + '/assets' : null, useTools || usesDocuments);

  function navigate(next: Page) {
    window.location.hash = pageId(next);
    setPage(next);
    setPalette(false);
    setMobile(false);
    requestAnimationFrame(() => {
      window.scrollTo(0, 0);
      document.getElementById('workspace-content')?.focus({ preventScroll: true });
    });
  }

  function dismissDrawer() {
    setMobile(false);
    requestAnimationFrame(() => mobileToggle.current?.focus());
  }

  useEffect(() => {
    if (!mobile) return;
    drawer.current?.querySelector<HTMLButtonElement>('.brand')?.focus();
    const narrow = window.matchMedia('(max-width: 780px)');
    const resize = () => { if (!narrow.matches) setMobile(false); };
    const trap = (event: KeyboardEvent) => {
      if (event.key === 'Escape') dismissDrawer();
      if (event.key !== 'Tab') return;
      const buttons = drawer.current?.querySelectorAll('button:not(:disabled)');
      if (!buttons?.length) return;
      const first = buttons[0] as HTMLButtonElement;
      const last = buttons[buttons.length - 1] as HTMLButtonElement;
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    narrow.addEventListener('change', resize);
    document.addEventListener('keydown', trap);
    return () => { narrow.removeEventListener('change', resize); document.removeEventListener('keydown', trap); };
  }, [mobile]);

  useEffect(() => {
    const hash = () => setPage(fromHash());
    const keys = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault(); setPalette(open => !open); setQuery('');
      }
    };
    window.addEventListener('hashchange', hash); window.addEventListener('keydown', keys);
    return () => { window.removeEventListener('hashchange', hash); window.removeEventListener('keydown', keys); };
  }, []);
  useEffect(() => { if (settings.data) useStudio.getState().setPrefs(settings.data); }, [settings.data]);
  useEffect(() => {
    const scheme = window.matchMedia('(prefers-color-scheme: dark)');
    const update = () => {
      document.documentElement.dataset.theme = prefs.theme === 'system' ? (scheme.matches ? 'dark' : 'light') : prefs.theme;
    };
    update(); scheme.addEventListener('change', update);
    return () => scheme.removeEventListener('change', update);
  }, [prefs.theme]);
  useEffect(() => {
    const stream = new EventSource('/api/jobs/events');
    stream.onopen = () => useQueue.setState({ connection: 'Local' });
    stream.onmessage = event => useQueue.setState({ jobs: JSON.parse(event.data) as Job[] });
    stream.onerror = () => useQueue.setState({ connection: 'Reconnecting' });
    return () => stream.close();
  }, []);


   const openProject = (id: string) => { preferences({ project: id }); navigate('Creative Workspace'); };
  const onQueued = () => navigate('Render Queue');
  const requiresProject = (view: React.ReactNode) =>
    <Loading {...projects} retry={projects.refresh}>{project ? view : <Empty title="Open a project" detail="Choose a project to work with its assets and settings.">
      <Button variant="primary" onClick={() => navigate('Projects')}>Browse projects</Button></Empty>}</Loading>;
  const withAssets = (view: React.ReactNode) => <Loading {...files} retry={files.refresh}>{view}</Loading>;
  const renderForm = (options: string[]) => requiresProject(withAssets(<RenderForm key={slug + page} slug={slug} assets={files.data || []}
    operations={operations.data} catalog={catalog.data} options={options} onQueued={onQueued}
    initialStyle={catalog.data?.motion.find(item => entryName(item) === project?.selections.motion)?.id} />));
  const catalogView = (sections: { title: string; key: string; entries: Entry[] }[]) =>
    <Loading {...catalog} retry={catalog.refresh}><CatalogView sections={sections} project={project} refresh={projects.refresh} /></Loading>;
  const workspaceProps = { slug, assets: files.data || [], onQueued };
  let content: React.ReactNode;
  switch (page) {
    case 'Overview': content = <Loading {...projects} retry={projects.refresh}><Overview projects={projects.data || []} active={activeCount} create={() => setCreate(true)} open={openProject} navigate={navigate} /></Loading>; break;
    case 'Projects': content = <Loading {...projects} retry={projects.refresh}><Projects items={projects.data || []} open={openProject} refresh={projects.refresh} /></Loading>; break;
    case 'Creative Workspace': content = requiresProject(project && <div className="stack"><Workspace project={project} refresh={projects.refresh} /><StyleManager key={slug} slug={slug} /></div>); break;
    case 'Asset Library': content = requiresProject(<MediaLibrary key={slug} slug={slug} onAssetsChanged={files.refresh} />); break;
    case 'Image Studio': content = <div className="stack">{requiresProject(withAssets(<GraphicStudio key={slug} {...workspaceProps} />))}{renderForm(['image-resize'])}{requiresProject(<LocalImage key={slug + '-ai'} slug={slug} operations={operations.data} onQueued={onQueued} />)}</div>; break;
    case 'Logo Studio': content = <div className="stack">{requiresProject(withAssets(<GraphicStudio key={slug} {...workspaceProps} />))}{renderForm(['logo'])}</div>; break;
    case 'Storyboards': content = requiresProject(withAssets(<StoryboardStudio key={slug} {...workspaceProps} />)); break;
    case '3D Studio': content = <ObjectStudio />; break;
    case 'Data Visualization': content = requiresProject(withAssets(<ChartStudio key={slug} {...workspaceProps} />)); break;
    case 'AI Workflows': content = requiresProject(withAssets(<WorkflowStudio key={slug} {...workspaceProps} />)); break;
    case 'Motion Graphics': content = <div className="stack">{renderForm(['motion'])}{catalogView([{ title: 'Motion gallery', key: 'motion', entries: catalog.data?.motion || [] }])}</div>; break;
    case 'Audio Studio': content = <div className="stack">{renderForm(['master', 'audio-extract'])}{requiresProject(withAssets(<AudioWorkspace key={slug} {...workspaceProps} operations={operations.data} />))}</div>; break;
    case 'Social Media Studio': content = <div className="stack">{renderForm(['social'])}{project && <section className="stack"><h2>Feed preview</h2><MediaLibrary key={slug} slug={slug} feed /></section>}</div>; break;
    case 'Video Editor': content = <div className="stack">{requiresProject(withAssets(<TimelineEditor key={slug} slug={slug} assets={files.data || []} operations={operations.data} onQueued={onQueued} />))}
      {project && <details className="panel"><summary>Video processing tools</summary>{renderForm(['video-trim', 'video-convert', 'grade', 'contact', 'gif'])}</details>}</div>; break;
    case 'Styles and Templates': content = catalogView([
      { title: 'Visual styles', key: 'style', entries: catalog.data?.styles || [] },
      { title: 'Logo styles', key: 'logo-style', entries: catalog.data?.logos || [] },
      { title: 'Production templates', key: 'template', entries: catalog.data?.templates || [] },
    ]); break;
    case 'Fonts and Icons': content = catalogView([{ title: 'Font families', key: 'font', entries: catalog.data?.fonts.families || [] },
      { title: 'Icon sources', key: 'icons', entries: catalog.data?.icons || [] }]); break;
    case 'Prompt Library': content = <Loading {...catalog} retry={catalog.refresh}><div className="panel stack"><Button onClick={async () => {
      try { await navigator.clipboard.writeText(catalog.data?.prompts || ''); notify('Original briefs copied'); }
      catch { notify('Clipboard unavailable. Select and copy the text below.', true); }
    }}>Copy original briefs</Button><pre>{catalog.data?.prompts}</pre><details><summary>Prompt references</summary><pre>{JSON.stringify(catalog.data?.references, null, 2)}</pre></details></div></Loading>; break;
    case 'Render Queue': content = <JobQueue slug={slug} />; break;
    case 'Engine Manager': content = <div className="stack"><DoctorPanel /><Loading {...engines} retry={engines.refresh}><EnginePanel data={engines.data} refresh={engines.refresh} /></Loading>
      {catalogView([{ title: 'Engine catalog', key: 'engine', entries: catalog.data?.engines || [] }])}
      {project && <Records slug={slug} />}</div>; break;
    case 'Exports': content = requiresProject(<div className="stack"><DeliveryPanel key={slug} slug={slug} onQueued={onQueued} /><MediaLibrary key={slug + '-exports'} slug={slug} exports onAssetsChanged={files.refresh} /></div>); break;
    case 'Settings': content = <Loading {...settings} retry={settings.refresh}><div className="panel stack form-panel"><Field label="Appearance"><select value={prefs.theme}
      onChange={event => preferences({ theme: event.target.value as Preferences['theme'] })}><option value="system">Follow system</option><option value="dark">Dark</option><option value="light">Light</option></select></Field>
      <label className="check-label"><input type="checkbox" checked={prefs.collapsed} onChange={event => preferences({ collapsed: event.target.checked })} /> Collapse desktop sidebar</label></div></Loading>; break;
  }
  return <>
    <div className={'app ' + (prefs.collapsed ? 'collapsed ' : '') + (mobile ? 'mobile-open' : '')}>
      <a className="skip" href="#workspace-content" onClick={event => {
        event.preventDefault();
        document.getElementById('workspace-content')?.focus();
      }}>Skip to content</a>
      {mobile && <div className="mobile-overlay" aria-hidden="true" onClick={dismissDrawer} />}
      <aside className="sidebar" ref={drawer} id="studio-sidebar"
        role={mobile ? 'dialog' : undefined} aria-modal={mobile || undefined} aria-label="Studio menu">
        <button className="brand" onClick={() => navigate('Overview')} aria-label="Creative Lab Studio home"><span className="brand-mark"><Layers3 size={22} /></span>
          <span className="brand-text">Creative Lab{' '}<small>STUDIO</small></span></button>
        {mobile && <Button className="drawer-close" aria-label="Close navigation" onClick={dismissDrawer}><X size={18} /></Button>}
        <nav aria-label="Studio navigation">{groups.map((group, index) => <div className="nav-group" key={index}>
          <div className="nav-label">{['Workspace', 'Production', 'Planning and AI', 'Library', 'System'][index]}</div>
          {group.map(([item, Icon]) => <button key={item} className={'nav-item ' + (item === page ? 'active' : '')} onClick={() => navigate(item)}
            aria-label={item} title={item} aria-current={item === page ? 'page' : undefined}><Icon size={17} /><span>{item}</span>{item === 'Render Queue' && activeCount > 0 && <b aria-hidden="true">{activeCount}</b>}</button>)}</div>)}</nav>
        <div className="sidebar-footer"><span className="status-dot" /><span className="brand-text">Local workspace</span></div>
      </aside>
      <div className="shell" inert={mobile || undefined}>
        <header className="topbar">
          <Button variant="ghost" className="desktop-menu" aria-label={prefs.collapsed ? 'Expand navigation' : 'Collapse navigation'} onClick={() => preferences({ collapsed: !prefs.collapsed })}>
            {prefs.collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}</Button>
          <Button ref={mobileToggle} variant="ghost" className="mobile-menu" aria-label="Open navigation" aria-expanded={mobile} aria-controls="studio-sidebar" onClick={() => setMobile(true)}><Menu size={19} /></Button>
          <nav aria-label="Breadcrumb" className="breadcrumb"><button onClick={() => navigate('Overview')}>Studio</button><ChevronRight size={14} /><span>{page}</span></nav>
          <div className="top-actions">
            <select aria-label="Active project" value={slug} onChange={event => preferences({ project: event.target.value })}>
              <option value="">Select project</option>{projects.data?.filter(item => !item.archived).map(item => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select>
            <Button title="Open command palette (Ctrl K)" aria-keyshortcuts="Control+K Meta+K" onClick={() => { setQuery(''); setPalette(true); }}><Search size={16} aria-hidden />Commands</Button>
          </div>
        </header>
        <main id="workspace-content" tabIndex={-1}>
          <div className="page" key={page}>
            <div className="page-heading"><div><h1>{page}</h1><p>{descriptions[page]}</p></div>
              {(page === 'Overview' || page === 'Projects') && <Button variant="primary" onClick={() => setCreate(true)}><Plus size={17} /> New project</Button>}</div>
            {useTools && operations.error && <ErrorState message={operations.error} retry={operations.refresh} />}
            <ViewBoundary key={page}><Suspense fallback={<Skeleton />}>{content}</Suspense></ViewBoundary>
          </div>
        </main>
        <ConnectionStatus />
      </div>
    </div>
    <CreateProject open={create} close={() => setCreate(false)} created={id => { projects.refresh(); openProject(id); }} />
    <Modal open={palette} onOpenChange={setPalette} title="Command palette" description="Find a Studio view or create a project.">
      <input className="w-full" aria-label="Search commands" autoFocus value={query} onChange={event => setQuery(event.target.value)} onKeyDown={event => {
        if (event.key === 'Enter') { const match = allPages.find(([item]) => item.toLowerCase().includes(query.toLowerCase())); if (match) navigate(match[0]); }
      }} />
      <div className="command-list">
        {'new project'.includes(query.toLowerCase()) && <Button variant="ghost" onClick={() => { setPalette(false); setCreate(true); }}><Plus size={16} /> New project</Button>}
        {allPages.filter(([item]) => item.toLowerCase().includes(query.toLowerCase())).map(([item, Icon]) =>
          <Button variant="ghost" key={item} onClick={() => navigate(item)}><Icon size={16} />{item}</Button>)}
        {!allPages.some(([item]) => item.toLowerCase().includes(query.toLowerCase())) && !'new project'.includes(query.toLowerCase()) && <p className="muted">No matching commands</p>}
      </div>
    </Modal>
    <Notifications />
  </>;
}

class ViewBoundary extends React.Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (this.state.failed) return <ErrorState message="This Studio view could not load. Reload to recover the local session." retry={() => window.location.reload()} />;
    return this.props.children;
  }
}

function Notifications() {
  const notices = useStudio(state => state.notices);
  const dismiss = useStudio(state => state.dismiss);
  return <div className="toasts" aria-live="polite">{notices.map(item => <div className={item.error ? 'toast failed' : 'toast'} key={item.id}>
    <span>{item.message}</span><Button variant="ghost" aria-label="Dismiss notification" onClick={() => dismiss(item.id)}><X size={16} /></Button></div>)}</div>;
}

function ConnectionStatus() {
  const connection = useQueue(state => state.connection);
  return <footer className="footer"><span>Creative Lab V9</span><span role="status"><span className={'status-dot ' + (connection === 'Local' ? '' : 'waiting')} />{connection}</span></footer>;
}

function Overview({ projects, active, create, open, navigate }: {
  projects: Project[]; active: number; create: () => void; open: (id: string) => void; navigate: (page: Page) => void;
}) {
  const completed = useQueue(state => state.jobs.filter(job => job.status === 'done').length);
  const openProjects = projects.filter(item => !item.archived);
  return <div className="stack">
    <section className="hero"><div><div className="hero-label"><span className="status-dot" /> Local production</div><h2>Your creative workspace.</h2>
      <p>Shape an idea into a brief, bring in your media, and render the finished work from one place.</p>
      <Button variant="primary" onClick={() => openProjects[0] ? open(openProjects[0].slug) : create()}>{openProjects.length ? 'Open workspace' : 'Create a project'} <ArrowUpRight size={16} /></Button></div>
      <div className="hero-art" aria-hidden="true"><i /><i /><i /><Layers3 size={110} strokeWidth={.7} /></div></section>
    <div className="stat-grid">{([['Active projects', openProjects.length, Folder, 'Projects'], ['Queued or running', active, Activity, 'Render Queue'],
      ['Completed renders', completed, Clapperboard, 'Render Queue']] as const).map(([name, count, Icon, target]) =>
      <button className="panel stat" key={name} onClick={() => navigate(target)}><span><Icon size={18} />{name}</span><strong>{count}</strong></button>)}</div>
    <div className="section-heading"><h2>Projects</h2><Button variant="ghost" onClick={() => navigate('Projects')}>View all <ChevronRight size={15} /></Button></div>
    {!openProjects.length ? <Empty title="No projects yet" detail="Create a project to start with a brief and a dedicated asset library." /> :
      <div className="card-grid">{openProjects.slice(0, 6).map(project => <button className="panel project-card" key={project.slug} onClick={() => open(project.slug)}>
        <Folder size={22} /><strong>{project.title}</strong><span className="muted">{project.slug}</span></button>)}</div>}
  </div>;
}

function CreateProject({ open, close, created }: { open: boolean; close: () => void; created: (slug: string) => void }) {
  const [title, setTitle] = useState('');
  const [slug, setSlug] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const suggested = title.toLowerCase().trim().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 64);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const id = slug || suggested;
      await api('/projects', 'POST', { title: title.trim(), slug: id });
      setTitle(''); setSlug(''); close(); created(id); notify('Project created');
    } catch (error) { setError((error as Error).message); }
    finally { setBusy(false); }
  }
  return <Modal open={open} onOpenChange={value => !value && close()} title="New project" description="Create a workspace for your brief, source media and exports.">
    <form className="stack compact" onSubmit={submit}>
      <Field label="Project name"><input autoFocus value={title} onChange={event => setTitle(event.target.value)} required maxLength={100} /></Field>
      <Field label="Project folder"><input value={slug || suggested} onChange={event => setSlug(event.target.value)} maxLength={64} pattern="[a-z0-9][a-z0-9\-]{0,63}" required /></Field>
      {error && <ErrorState message={error} />}<Button variant="primary" busy={busy}>Create project</Button>
    </form>
  </Modal>;
}

async function metadata(project: Project, changes: Partial<Pick<Project, 'title' | 'archived' | 'selections'>>) {
  const next = { ...project, ...changes };
  return api(projectPath(project.slug), 'PUT', { title: next.title, archived: !!next.archived, selections: next.selections });
}

function Projects({ items, open, refresh }: { items: Project[]; open: (id: string) => void; refresh: () => void }) {
  const [chosen, choose] = useState<Project>();
  const [busy, setBusy] = useState(false);
  async function toggle() {
    if (!chosen) return;
    setBusy(true);
    try {
      await metadata(chosen, { archived: !chosen.archived });
      if (!chosen.archived && useStudio.getState().prefs.project === chosen.slug) preferences({ project: '' });
      notify(chosen.archived ? 'Project restored' : 'Project archived'); choose(undefined); refresh();
    } catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  return !items.length ? <Empty title="No projects yet" detail="Use New project to create your first workspace." /> :
    <div className="stack compact">{[...items].sort((a, b) => Number(!!a.archived) - Number(!!b.archived) || a.title.localeCompare(b.title)).map(item => <div className="file-row" key={item.slug}><Folder size={20} />
      <div className="grow"><strong>{item.title}</strong><div className="muted">{item.slug}{item.archived ? ' · Archived' : ''}</div></div>
      {!item.archived && <Button onClick={() => open(item.slug)}>Open</Button>}
      <Button variant="ghost" onClick={() => choose(item)}>{item.archived ? 'Restore' : 'Archive'}</Button></div>)}
      <Modal open={!!chosen} onOpenChange={open => !open && choose(undefined)} title={chosen?.archived ? 'Restore project?' : 'Archive project?'}
        description={chosen?.archived ? 'Make this project available in the active project selector.' : 'Hide this project from the active selector and preserve its files.'}>
        <Button variant="primary" busy={busy} onClick={toggle}>{chosen?.archived ? 'Restore project' : 'Archive project'}</Button></Modal></div>;
}

function Workspace({ project, refresh }: { project: Project; refresh: () => void }) {
  const brief = useResource<{ text: string }>(projectPath(project.slug) + '/brief');
  return <Loading {...brief} retry={brief.refresh}>{brief.data && <BriefForm key={project.slug} initial={brief.data.text} project={project} refresh={refresh} />}</Loading>;
}

function BriefForm({ initial, project, refresh }: { initial: string; project: Project; refresh: () => void }) {
  const [text, setText] = useState(initial);
  const [title, setTitle] = useState(project.title);
  const [busy, setBusy] = useState(false);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true);
    try {
      await api(projectPath(project.slug) + '/brief', 'PUT', { text });
      if (title.trim() !== project.title) { await metadata(project, { title: title.trim() }); refresh(); }
      notify('Creative brief saved');
    } catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  return <div className="editor-grid"><form className="panel stack" onSubmit={save}>
    <Field label="Project name"><input required maxLength={100} value={title} onChange={event => setTitle(event.target.value)} /></Field>
    <Field label="Creative brief"><textarea rows={16} maxLength={50000} value={text} onChange={event => setText(event.target.value)} /></Field>
    <div><Button variant="primary" busy={busy}>Save brief</Button></div>
  </form><aside className="panel stack compact"><h2>Project selections</h2>{Object.keys(project.selections).length ?
    <dl>{Object.entries(project.selections).map(([key, value]) => <div className="selection" key={key}><dt>{titleCase(key)}</dt><dd>{value}</dd></div>)}</dl> :
    <p className="muted">Choose references in Styles and Templates, Fonts and Icons, or Engine Manager.</p>}</aside></div>;
}

function CatalogView({ sections, project, refresh }: { sections: { key: string; title: string; entries: Entry[] }[]; project?: Project; refresh: () => void }) {
  const [filter, setFilter] = useState('');
  const [detail, setDetail] = useState<Entry>();
  const [busy, setBusy] = useState('');
  async function choose(key: string, entry: Entry) {
    if (!project) return;
    setBusy(key + entryName(entry));
    try { await metadata(project, { selections: { ...project.selections, [key]: entryName(entry) } }); refresh(); notify('Project selection saved'); }
    catch (error) { notify((error as Error).message, true); }
    finally { setBusy(''); }
  }
  const found = (entries: Entry[]) => entries.filter(entry => (entryName(entry) + ' ' + (entry.category || '')).toLowerCase().includes(filter.toLowerCase()));
  return <div className="stack"><Field label="Filter catalog"><input type="search" value={filter} onChange={event => setFilter(event.target.value)} /></Field>
    {sections.map(section => <section key={section.key} className="stack compact"><h2>{section.title}</h2>
      {!found(section.entries).length && <p className="muted">No matching entries.</p>}
      <div className="card-grid">{found(section.entries).map(entry => <article className="panel catalog-card" key={entry.id || entry.name}>
        {entry.colors && <div className="swatches" aria-label="Palette">{Object.entries(entry.colors).map(([key, color]) => <span key={key} style={{ background: color }} title={key + ' ' + color} />)}</div>}
        {section.key === "motion" && <img className="motion-card-preview" loading="lazy" src={"/api/motion-previews/" + encodeURIComponent(entry.id || "")} alt={entryName(entry) + " example"} />}
        <h3>{entryName(entry)}</h3>{(entry.description || entry.category || entry.family) && <p className="muted">{entry.description || titleCase(entry.category || entry.family || '')}</p>}
        <div className="actions mt-auto"><Button variant="ghost" onClick={() => setDetail(entry)}>Details</Button>
          {project && <Button disabled={!!busy || project.selections[section.key] === entryName(entry)} busy={busy === section.key + entryName(entry)}
            onClick={() => choose(section.key, entry)}>{project.selections[section.key] === entryName(entry) ? 'Selected' : 'Select'}</Button>}</div>
      </article>)}</div></section>)}
    <Modal open={!!detail} onOpenChange={open => !open && setDetail(undefined)} title={detail ? entryName(detail) : 'Catalog entry'} description="Creative Lab catalog details">
      <pre>{JSON.stringify(detail?.recipe || detail, null, 2)}</pre></Modal></div>;
}

function JobQueue({ slug }: { slug: string }) {
  const jobs = useQueue(state => state.jobs);
  const connection = useQueue(state => state.connection);
  const [status, setStatus] = useState('');
  const [onlyProject, setOnlyProject] = useState(false);
  const [limit, setLimit] = useState(25);
  const visible = jobs.filter(job => (!status || job.status === status) && (!onlyProject || !slug || job.project === slug));
  const [cancel, setCancel] = useState<Job>();
  const [busy, setBusy] = useState('');
  const cli = useResource<unknown[]>(slug ? projectPath(slug) + '/cli-jobs' : null);
  async function action(job: Job, kind: 'cancel' | 'retry') {
    setBusy(job.id);
    try { await api('/jobs/' + job.id + '/' + kind, 'POST', {}); setCancel(undefined); notify(kind === 'cancel' ? 'Render cancelled' : 'Render queued again'); }
    catch (error) { notify((error as Error).message, true); }
    finally { setBusy(''); }
  }
  return <div className="stack">
    {connection === 'Connecting' && <Skeleton />}
    {connection === 'Reconnecting' && <p role="status" className="panel muted">Live updates disconnected. Reconnecting to the last known job list.</p>}
    {!!jobs.length && <div className="panel actions queue-filters">
      <Field label="Job status"><select value={status} onChange={event => { setStatus(event.target.value); setLimit(25); }}>
        <option value="">All statuses</option>{['queued', 'running', 'done', 'failed', 'cancelled'].map(value => <option key={value} value={value}>{titleCase(value)}</option>)}
      </select></Field>
      {slug && <label className="check-label"><input type="checkbox" checked={onlyProject} onChange={event => { setOnlyProject(event.target.checked); setLimit(25); }} /> Active project only</label>}
      <span className="muted">{visible.length} jobs</span>
    </div>}
    {!visible.length && connection !== 'Connecting' && <Empty title={jobs.length ? 'No matching jobs' : 'Queue is empty'} detail={jobs.length ? 'Change the filters to see more jobs.' : 'Start a render from a production workspace.'} />}
    {visible.slice(0, limit).map(job => <article className="panel stack compact job-card" key={job.id}>
      <div className="section-heading"><div><h2 className="break-all">{job.output}</h2><p className="muted">{job.project} · {titleCase(job.spec.operation)}</p></div>
        <span className={'pill ' + job.status}>{titleCase(job.status)}</span></div>
      {job.status === 'running' && <div><p className="muted">{job.phase || 'Rendering'}</p>
        <progress aria-label={'Render progress for ' + job.output} max={1} value={job.progress ?? undefined} /></div>}
      {job.started != null && <p className="muted job-timing">Wait {(job.started - job.created).toFixed(1)} s{job.finished != null && ' · Run ' + (job.finished - job.started).toFixed(1) + ' s'}</p>}
      {job.error && <ErrorState message={job.error} />}
      <div className="actions">{['running', 'queued'].includes(job.status) && <Button onClick={() => setCancel(job)}>Cancel render</Button>}
        {['failed', 'cancelled'].includes(job.status) && <Button busy={busy === job.id} onClick={() => action(job, 'retry')}>Retry render</Button>}
        {job.status === 'done' && <Button asChild><a href={fileUrl(job.project, 'exports', job.output) + '?download=true'}><ArrowDownToLine size={15} /> Download</a></Button>}</div>
    </article>)}
    {visible.length > limit && <div><Button onClick={() => setLimit(count => count + 25)}>Show more jobs</Button></div>}
    {!!cli.data?.length && <details className="panel"><summary>CLI render records for {slug}</summary><pre>{JSON.stringify(cli.data, null, 2)}</pre></details>}
    {cli.error && <ErrorState message={cli.error} retry={cli.refresh} />}
    <Modal open={!!cancel} onOpenChange={open => !open && setCancel(undefined)} title="Cancel render?" description="The job can be retried from the queue.">
      <Button variant="danger" busy={!!busy} onClick={() => cancel && action(cancel, 'cancel')}>Cancel render</Button></Modal>
  </div>;
}

function EnginePanel({ data, refresh }: { data?: Engines; refresh: () => void }) {
  if (!data) return null;
  return <section className="panel stack"><div className="section-heading"><div><h2>Installed dependencies</h2><p className="muted">{data.platform}</p></div>
    <Button onClick={refresh}>Check again</Button></div>
    <div className="stack compact">{Object.entries(data.executables).map(([name, path]) => <div className="selection" key={name}><strong>{name}</strong>
      <span className="muted break-all">{path || 'Not found on PATH'}</span></div>)}</div>
    <h2>Optional tools and models</h2>
    <p className="muted">Piper and whisper.cpp need reviewed local models and matching hash approval records. Blender needs an installed executable. These optional workflows are available through the CLI when configured.</p>
    {Object.entries(data.optional).map(([name, available]) => <div className="selection" key={name}><strong>{name}</strong><span>{available ? 'Found on PATH' : 'Not found on PATH'}</span></div>)}
    <p className="muted">Generative image and video engines require a reviewed local setup. Catalog selection records a preference.</p>
  </section>;
}

function Records({ slug }: { slug: string }) {
  const records = useResource<{ name: string; record: unknown }[]>(projectPath(slug) + '/records');
  return <Loading {...records} retry={records.refresh}><section className="panel stack compact"><h2>Model and approval records</h2>
    {!records.data?.length && <p className="muted">No model or approval records in this project.</p>}
    {records.data?.map(item => <details key={item.name}><summary>{item.name}</summary><pre>{JSON.stringify(item.record, null, 2)}</pre></details>)}
  </section></Loading>;
}

createRoot(document.getElementById('root')!).render(<App />);
