import React, { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowDownToLine, ChevronRight, Folder, Maximize2, Menu, Minimize2, PanelLeftClose, PanelLeftOpen, Plus, Search, Settings, Star, X } from 'lucide-react';
import '@fontsource-variable/inter';
import './style.css';
import './workspace.css';
import './production.css';
import './v101.css';
import './v11.css';
import { version } from '../package.json';
import { Overview } from './dashboard';
import { creativePages, groups, hubs, pageId, primaryPage, settingsFromHash, toolNames, type Hub, type Page, type SettingsSection } from './navigation';
import { CommandPalette, StudioNavigation } from './studio-navigation';
import { applyTheme, compactLogo, useResolvedTheme } from './themes';
import { api, defaults, entryName, fileUrl, notify, preferences, projectPath, titleCase, useQueue, useResource, useStudio, type Catalog, type Engines, type Entry, type Job, type Media, type Operations, type Preferences, type Project } from './data';
import { Button, Empty, ErrorState, Field, Loading, Modal, Skeleton } from './ui';

const BrandKits = lazy(() => import('./brand-kits').then(module => ({ default: module.BrandKits })));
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
const SettingsWorkspace = lazy(() => import('./settings').then(module => ({ default: module.SettingsWorkspace })));
const HelpWorkspace = lazy(() => import('./settings').then(module => ({ default: module.HelpWorkspace })));
const StyleManager = lazy(() => import('./v9').then(module => ({ default: module.StyleManager })));
const DeliveryPanel = lazy(() => import('./v9').then(module => ({ default: module.DeliveryPanel })));
const ProductionPlanner = lazy(() => import('./production-v10').then(module => ({ default: module.ProductionPlanner })));
const PreviewGallery = lazy(() => import('./preview-v10').then(module => ({ default: module.PreviewGallery })));
const ProductionPrompts = lazy(() => import('./production-resources').then(module => ({ default: module.ProductionPrompts })));
const WritingAssist = lazy(() => import('./ollama-settings').then(module => ({ default: module.WritingAssist })));
const InferenceHistory = lazy(() => import('./ollama-settings').then(module => ({ default: module.InferenceHistory })));
const AnimatedFilm = lazy(() => import('./v101-film').then(module => ({ default: module.AnimatedFilm })));
const FinishingStudio = lazy(() => import('./v101-tools').then(module => ({ default: module.FinishingStudio })));
const AutoEditor = lazy(() => import('./auto-editor').then(module => ({ default: module.AutoEditor })));
const ChatWorkspace = lazy(() => import('./chat').then(module => ({ default: module.ChatWorkspace })));
const ConversationList = lazy(() => import('./chat').then(module => ({ default: module.ConversationList })));
const AIProviders = lazy(() => import('./ai-providers').then(module => ({ default: module.AIProviders })));
const GenerationEngines = lazy(() => import('./ai-providers').then(module => ({ default: module.GenerationEngines })));
const StoryAudit = lazy(() => import('./v101-tools').then(module => ({ default: module.StoryAudit })));

const descriptions: Record<Page, string> = {
  'New Creation': 'Describe what you want to make and pick the AI that should handle it.',
  'AI Creative Chat': 'Describe, generate, review and revise images, video, reels, narration and writing in one conversation.',
  Templates: 'Reusable styles, briefs, fonts, icons and guides.',
  'Images & Branding': 'Generate and edit images, design logos and build graphics and charts.',
  'Video & Reels': 'Generate video and reels, edit footage and add motion graphics.',
  'Animation & Film': 'Animate photos, plan storyboards and assemble animated short films.',
  'Audio & Voice': 'Generate narration, extract and master audio.',
  'Writing & Intelligence': 'Write scripts and copy, audit stories against evidence and plan productions.',
  'Brand Kits & Styles': 'Keep brand colours, fonts and style choices that every creation can follow.',
  'AI Providers & Engines': 'Connect AI providers with your own keys and check the local generation engines.',
  'Advanced Tools': 'Specialised and expert tools: workflows, finishing, 3D, project briefs and history.',
  Overview: 'Create projects, organize media and move work through production.',
  Projects: 'Create, open and archive local projects.',
  'Creative Workspace': 'Write the brief and review the creative choices for this project.',
  'Asset Library': 'Import, review and manage project media.',
  'Image Studio': 'Compose layered graphics, resize existing images and export locally.',
  'Logo Studio': 'Design an editable logo or render a geometric SVG starter.',
  'Video Editor': 'Assemble a timeline with trimmed clips, separate audio tracks and timed captions.',
  'Auto Video Editor': 'Transcribe footage locally, review suggested cuts and retakes, add word captions and export.',
  'Motion Graphics': 'Render an original procedural motion style from the bundled collection.',
  'Audio Studio': 'Extract audio from footage or master an audio file.',
  'Social Media Studio': 'Create editable social cards and preview exported images as a feed.',
  Storyboards: 'Plan editable shots or start from measured cut candidates.',
  '3D Studio': 'Preview a local cube and adjust its camera, material and lighting.',
  'Data Visualization': 'Edit project data and export deterministic charts.',
  'AI Workflows': 'Check local providers and run validated project workflow steps.',
  'Production Planner': 'Turn an exact requirement into an editable local production plan.',
  'Animated Short Film': 'Plan shots, review references and assemble approved footage.',
  'Finishing Studio': 'Key a backdrop, measure audio levels and preview camera framing.',
  'Story Audit': 'Compare the performance of similar videos and revise a script against the evidence.',
  'Preview Gallery': 'Play, compare, annotate and approve rendered project variants.',
  'Instructions and Guides': 'Use visible workflow guides with the project or your assistant.',
  'Styles and Templates': 'Browse creative references and save selections to a project.',
  'Fonts and Icons': 'Browse font families and icon sources for your project.',
  'Prompt Library': 'Reuse original briefs and review the reference catalog.',
  'Render Queue': 'Monitor local render jobs, inspect failures and retry when ready.',
  'Production History': 'Browse finished and interrupted production jobs and local model requests.',
  'Writing Studio': 'Draft scripts, brainstorm ideas and refine copy with the configured local model.',
  'Help and Documentation': 'Find setup, editing, and troubleshooting guidance.',
  Exports: 'Review, validate and download rendered media.',
  Settings: 'Manage your local Studio preferences.',
};

function Hub({ hub, navigate }: { hub: Hub; navigate: (page: Page) => void }) {
  return <ul className="hub-grid">{hubs[hub].map(([tool, Icon]) => <li key={tool}>
    <button type="button" className="hub-card" onClick={() => navigate(tool)}><Icon size={22} aria-hidden />
      <strong>{toolNames[tool] || tool}</strong><span>{descriptions[tool]}</span></button></li>)}</ul>;
}

function App() {
  const [hash, setHash] = useState(window.location.hash);
  const page = primaryPage(hash);
  const section = settingsFromHash(hash);
  const isEditor = creativePages.some(tool => tool === page);
  const [create, setCreate] = useState(false);
  const [palette, setPalette] = useState(false);
  const [paletteEpoch, renewPalette] = useState(0);
  const [mobile, setMobile] = useState(false);
  const [focused, setFocused] = useState(false);
  const mobileToggle = useRef<HTMLButtonElement | null>(null);
  const drawer = useRef<HTMLElement | null>(null);
  const searchRef = useRef<HTMLInputElement | null>(null);
  const prefs = useStudio(state => state.prefs);
  const theme = useResolvedTheme(prefs.theme);
  const activeCount = useQueue(state => state.jobs.filter(job => job.status === 'running' || job.status === 'queued').length);
  const projects = useResource<Project[]>('/projects');
  const useTools = ['Audio Studio', 'Image Studio', 'Logo Studio', 'Video Editor', 'Motion Graphics', 'Social Media Studio'].includes(page);
  const configuringEngines = page === 'Settings' && section === 'engines';
  const useCatalog = configuringEngines || ['Motion Graphics', 'Social Media Studio', 'Styles and Templates', 'Fonts and Icons', 'Prompt Library'].includes(page);
  const catalog = useResource<Catalog>('/catalog', useCatalog);
  const operations = useResource<Operations>('/operations', useTools);
  const engines = useResource<Engines>('/engines?refresh=true', configuringEngines);
  const settings = useResource<Preferences>('/preferences');
  const project = projects.data?.find(item => item.slug === prefs.project && !item.archived);
  const slug = project?.slug || '';
  const usesDocuments = ['Storyboards', 'Data Visualization', 'AI Workflows', 'Production Planner', 'Animated Short Film', 'Finishing Studio',
    'Auto Video Editor'].includes(page);
  const files = useResource<Media[]>(slug ? projectPath(slug) + '/assets' : null, useTools || usesDocuments);

  function navigate(next: Page, settings?: SettingsSection) {
    const to = '#' + pageId(next) + (settings ? '/' + settings : '');
    window.location.hash = to;
    setHash(to);
    setPalette(false);
    setMobile(false);
    if (next !== page) setFocused(false);
    const current = useStudio.getState().prefs;
    const group = groups.find(item => item.tools.some(([tool]) => tool === next));
    const recent = current.recent_tools;
    if (next !== 'Overview' && (recent[0] !== pageId(next) || (group && current.hidden_groups.includes(group.id)))) {
      preferences({ recent_tools: [pageId(next), ...recent.filter(id => id !== pageId(next))].slice(0, 5),
        hidden_groups: current.hidden_groups.filter(id => id !== group?.id) });
    }
    requestAnimationFrame(() => {
      window.scrollTo(0, 0);
      document.getElementById('workspace-content')?.focus({ preventScroll: true });
    });
  }

  function openPalette() {
    renewPalette(value => value + 1);
    setMobile(false);
    setPalette(true);
  }

  function toggleFavorite() {
    const id = pageId(page);
    const favorites = useStudio.getState().prefs.favorite_tools;
    preferences({ favorite_tools: favorites.includes(id) ? favorites.filter(tool => tool !== id) : [...favorites, id].slice(-20) });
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
      const targets = Array.from(drawer.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), summary, a[href]') || [])
        .filter(element => element.getClientRects().length > 0);
      const first = targets[0];
      const last = targets.at(-1);
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    narrow.addEventListener('change', resize);
    document.addEventListener('keydown', trap);
    return () => { narrow.removeEventListener('change', resize); document.removeEventListener('keydown', trap); };
  }, [mobile]);

  useEffect(() => {
    const changed = () => { setHash(window.location.hash); setFocused(false); };
    window.addEventListener('hashchange', changed);
    return () => window.removeEventListener('hashchange', changed);
  }, []);

  useEffect(() => {
    const keys = (event: KeyboardEvent) => {
      const dialog = document.querySelector('[aria-modal="true"]');
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        if (palette) setPalette(false);
        else openPalette();
      } else if (event.key === '/' && !event.ctrlKey && !event.metaKey && !event.altKey && !dialog &&
          !(event.target instanceof Element && event.target.closest('input, textarea, select, [contenteditable]'))) {
        event.preventDefault();
        if (prefs.collapsed || focused || !searchRef.current?.getClientRects().length) openPalette();
        else searchRef.current.focus();
      } else if (isEditor && event.altKey && event.shiftKey && event.code === 'KeyF' && !dialog) {
        event.preventDefault(); setFocused(value => !value);
      } else if (event.key === 'Escape' && focused && !dialog) {
        setFocused(false);
      }
    };
    window.addEventListener('keydown', keys);
    return () => window.removeEventListener('keydown', keys);
  }, [prefs.collapsed, focused, isEditor, palette]);

  useEffect(() => { if (settings.data) useStudio.getState().setPrefs({ ...defaults, ...settings.data }); }, [settings.data]);
  useEffect(() => { applyTheme(prefs.palette, theme, prefs.custom_accent); }, [theme, prefs.palette, prefs.custom_accent]);
  useEffect(() => {
    document.documentElement.dataset.density = prefs.density;
    document.documentElement.dataset.reducedMotion = String(prefs.reduce_motion);
  }, [prefs.density, prefs.reduce_motion]);
  useEffect(() => {
    const stream = new EventSource('/api/jobs/events');
    stream.onopen = () => useQueue.setState({ connection: 'Local' });
    stream.onmessage = event => {
      const jobs = JSON.parse(event.data) as Job[];
      const previous = new Map(useQueue.getState().jobs.map(job => [job.id, job.status]));
      if (useStudio.getState().prefs.render_notifications) for (const job of jobs) {
        const prior = previous.get(job.id);
        if (prior && ['running', 'queued'].includes(prior) && ['done', 'failed'].includes(job.status)) {
          notify(job.output + (job.status === 'done' ? ' is ready' : ' failed to render'), job.status === 'failed');
        }
      }
      useQueue.setState({ jobs });
    };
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
  const chatGo = (to: string) => { window.location.hash = to; setHash(to); };
  const conversation = page === 'AI Creative Chat' ? hash.split('/')[1] : undefined;
  switch (page) {
    case 'New Creation': content = <ChatWorkspace navigate={chatGo} />; break;
    case 'AI Creative Chat': content = <ChatWorkspace key={conversation || 'home'} conversationId={conversation} navigate={chatGo} />; break;
    case 'Templates': case 'Images & Branding': case 'Video & Reels': case 'Animation & Film': case 'Audio & Voice': case 'Writing & Intelligence':
    case 'Advanced Tools': content = <div className="stack">
      {page !== 'Templates' && page !== 'Advanced Tools' && <div className="hub-start"><p>Fastest route: describe it in AI Creative Chat and the right engine runs for you.</p>
        <Button variant="primary" onClick={() => navigate('New Creation')}>Start in chat</Button></div>}
      <Hub hub={page} navigate={navigate} /></div>; break;
    case 'Brand Kits & Styles': content = <div className="stack"><BrandKits />{requiresProject(<StyleManager key={slug} slug={slug} />)}
      <Hub hub="Templates" navigate={navigate} /></div>; break;
    case 'AI Providers & Engines': content = <div className="stack"><AIProviders />
      <GenerationEngines openManager={() => navigate('Settings', 'engines')} /></div>; break;
    case 'Overview': content = <Loading {...projects} retry={projects.refresh}><Overview projects={projects.data || []} project={project} create={() => setCreate(true)} open={openProject} navigate={navigate} showEngines={() => navigate('Settings', 'engines')} /></Loading>; break;
    case 'Projects': content = <Loading {...projects} retry={projects.refresh}><Projects items={projects.data || []} open={openProject} refresh={projects.refresh} /></Loading>; break;
    case 'Creative Workspace': content = requiresProject(project && <div className="stack"><Workspace project={project} refresh={projects.refresh} /><StyleManager key={slug} slug={slug} /></div>); break;
    case 'Asset Library': content = requiresProject(<MediaLibrary key={slug} slug={slug} onAssetsChanged={files.refresh} />); break;
    case 'Image Studio': content = <div className="stack">{requiresProject(withAssets(<GraphicStudio key={slug} {...workspaceProps} />))}{renderForm(['image-resize'])}{requiresProject(<LocalImage key={slug + '-ai'} slug={slug} operations={operations.data} onQueued={onQueued} />)}</div>; break;
    case 'Logo Studio': content = <div className="stack">{requiresProject(withAssets(<GraphicStudio key={slug} {...workspaceProps} />))}{renderForm(['logo'])}</div>; break;
    case 'Storyboards': content = requiresProject(withAssets(<StoryboardStudio key={slug} {...workspaceProps} />)); break;
    case '3D Studio': content = <ObjectStudio />; break;
    case 'Data Visualization': content = requiresProject(withAssets(<ChartStudio key={slug} {...workspaceProps} />)); break;
    case 'Production Planner': content = requiresProject(withAssets(<ProductionPlanner key={slug} slug={slug} assets={files.data || []}
      viewPreviews={() => navigate('Preview Gallery')} />)); break;
    case 'Preview Gallery': content = requiresProject(<PreviewGallery key={slug} slug={slug} openPlanner={() => navigate('Production Planner')} openEditor={() => navigate('Video Editor')} />); break;
    case 'Instructions and Guides': content = <ProductionPrompts slug={slug} compact openPlanner={() => navigate('Production Planner')} />; break;
    case 'AI Workflows': content = requiresProject(withAssets(<WorkflowStudio key={slug} {...workspaceProps} />)); break;
    case 'Writing Studio': content = requiresProject(<WritingAssist key={slug} slug={slug} />); break;
    case 'Animated Short Film': content = requiresProject(withAssets(<AnimatedFilm key={slug} slug={slug} assets={files.data || []} />)); break;
    case 'Finishing Studio': content = requiresProject(withAssets(<FinishingStudio key={slug} slug={slug} assets={files.data || []} />)); break;
    case 'Auto Video Editor': content = requiresProject(withAssets(<AutoEditor key={slug} slug={slug} assets={files.data || []} />)); break;
    case 'Story Audit': content = requiresProject(<StoryAudit key={slug} slug={slug} />); break;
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
    case 'Prompt Library': content = <div className="stack"><ProductionPrompts slug={slug} openPlanner={() => navigate('Production Planner')} /><Loading {...catalog} retry={catalog.refresh}><div className="panel stack"><Button onClick={async () => {
      try { await navigator.clipboard.writeText(catalog.data?.prompts || ''); notify('Original briefs copied'); }
      catch { notify('Clipboard unavailable. Select and copy the text below.', true); }
    }}>Copy original briefs</Button><pre>{catalog.data?.prompts}</pre><details><summary>Prompt references</summary><pre>{JSON.stringify(catalog.data?.references, null, 2)}</pre></details></div></Loading></div>; break;
    case 'Render Queue': content = <JobQueue slug={slug} />; break;
    case 'Production History': content = <div className="stack"><JobQueue key="history" slug={slug} history /><InferenceHistory slug={slug} /></div>; break;
    case 'Help and Documentation': content = <HelpWorkspace configure={id => navigate('Settings', id)} />; break;
    case 'Exports': content = requiresProject(<div className="stack"><DeliveryPanel key={slug} slug={slug} onQueued={onQueued} /><MediaLibrary key={slug + '-exports'} slug={slug} exports onAssetsChanged={files.refresh} /></div>); break;
    case 'Settings': content = <Loading {...settings} retry={settings.refresh}>
      <SettingsWorkspace section={section} changeSection={id => navigate('Settings', id)} projects={projects.data || []} project={project} navigate={navigate}
        engines={<div className="stack"><Loading {...engines} retry={engines.refresh}><EnginePanel data={engines.data} refresh={engines.refresh} /></Loading>
        {catalogView([{ title: 'Engine catalog', key: 'engine', entries: catalog.data?.engines || [] }])}{project && <Records slug={slug} />}</div>} />
    </Loading>; break;
  }
  const favorite = prefs.favorite_tools.includes(pageId(page));
  if (settings.loading) return <div className="startup" role="status"><img src={compactLogo} width={52} height={52} alt="" /><strong>Creative Lab</strong><span>Opening Studio</span></div>;
  return <>
    <div className={'app ' + (prefs.collapsed ? 'collapsed ' : '') + (mobile ? 'mobile-open ' : '') + (focused && isEditor ? 'editor-focus' : '')}>
      <a className="skip" href="#workspace-content" onClick={event => {
        event.preventDefault();
        document.getElementById('workspace-content')?.focus();
      }}>Skip to content</a>
      {mobile && <div className="mobile-overlay" aria-hidden="true" onClick={dismissDrawer} />}
      <aside className="sidebar" ref={drawer} id="studio-sidebar"
        role={mobile ? 'dialog' : undefined} aria-modal={mobile || undefined} aria-label="Studio menu">
        <button className="brand" onClick={() => navigate('New Creation')} aria-label="Creative Lab Studio home"><img className="brand-mark" src={compactLogo} alt="" width={36} height={36} />
          <span className="brand-text">Creative Lab</span></button>
        {mobile && <Button className="drawer-close" aria-label="Close navigation" onClick={dismissDrawer}><X size={18} /></Button>}
        <StudioNavigation page={page} navigate={navigate} collapsed={prefs.collapsed && !mobile} searchRef={searchRef} openPalette={openPalette} activeCount={activeCount} />
        {!(prefs.collapsed && !mobile) && <Suspense fallback={null}><ConversationList current={conversation}
          open={id => { chatGo('#ai-creative-chat' + (id ? '/' + id : '')); setMobile(false); }} /></Suspense>}
        <div className="sidebar-footer"><span className="status-dot" /><span className="brand-text">Local workspace</span>
          <Button variant="ghost" className="sidebar-settings" title="Settings" aria-label="Open Settings" onClick={() => navigate('Settings')}>
            <Settings size={17} aria-hidden />
          </Button>
        </div>
      </aside>
      <div className="shell" inert={mobile || undefined}>
        <header className="topbar">
          <Button variant="ghost" className="desktop-menu" aria-label={prefs.collapsed ? 'Expand navigation' : 'Collapse navigation'} onClick={() => preferences({ collapsed: !prefs.collapsed })}>
            {prefs.collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}</Button>
          <Button ref={mobileToggle} variant="ghost" className="mobile-menu" aria-label="Open navigation" aria-expanded={mobile} aria-controls="studio-sidebar" onClick={() => setMobile(true)}><Menu size={19} /></Button>
          <img className="header-mark" src={compactLogo} width={23} height={23} alt="" />
          <nav aria-label="Breadcrumb" className="breadcrumb"><button onClick={() => navigate('New Creation')}>Studio</button><ChevronRight size={14} /><span>{toolNames[page] || page}</span></nav>
          <div className="top-actions">
            <select aria-label="Active project" value={slug} onChange={event => preferences({ project: event.target.value })}>
              <option value="">Select project</option>{projects.data?.filter(item => !item.archived).map(item => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select>
            {isEditor && <Button variant="ghost" className="icon-action" aria-label={focused ? 'Exit editor focus' : 'Focus editor'} aria-pressed={focused}
              title={focused ? 'Exit editor focus' : 'Focus editor (Alt Shift F)'} onClick={() => setFocused(value => !value)}>
              {focused ? <Minimize2 size={17} aria-hidden /> : <Maximize2 size={17} aria-hidden />}</Button>}
            {page !== 'Overview' && <Button variant="ghost" className="icon-action favorite-action" aria-label="Favorite this tool" aria-pressed={favorite}
              title={favorite ? 'Remove favorite' : 'Add favorite'} onClick={toggleFavorite}><Star size={17} fill={favorite ? 'currentColor' : 'none'} aria-hidden /></Button>}
            <Button className="command-trigger" title="Open command palette (Ctrl K)" aria-label="Commands" aria-keyshortcuts="Control+K Meta+K" onClick={openPalette}>
              <Search size={16} aria-hidden /><span>Commands</span></Button>
          </div>
        </header>
        <main id="workspace-content" tabIndex={-1}>
          <div className="page" key={page}>
            <div className={'page-heading' + (page === 'New Creation' || page === 'AI Creative Chat' ? ' visually-hidden' : '')}><div><h1>{page}</h1><p>{descriptions[page]}</p></div>
              {(page === 'Overview' || page === 'Projects') && <Button variant="primary" onClick={() => setCreate(true)}><Plus size={17} /> New project</Button>}</div>
            {settings.error && page !== 'Settings' && <ErrorState message={settings.error} retry={settings.refresh} />}
            {useTools && operations.error && <ErrorState message={operations.error} retry={operations.refresh} />}
            <ViewBoundary key={page}><Suspense fallback={<Skeleton />}>{content}</Suspense></ViewBoundary>
          </div>
        </main>
        <ConnectionStatus />
      </div>
    </div>
    <CreateProject open={create} close={() => setCreate(false)} created={id => { projects.refresh(); openProject(id); }} />
    <CommandPalette key={paletteEpoch} open={palette} change={setPalette} navigate={navigate} create={() => { setPalette(false); setCreate(true); }} />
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
  return <footer className="footer"><span>Creative Lab {version}</span><span role="status"><span className={'status-dot ' + (connection === 'Local' ? '' : 'waiting')} />{connection}</span></footer>;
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

function JobQueue({ slug, history = false }: { slug: string; history?: boolean }) {
  const jobs = useQueue(state => state.jobs);
  const connection = useQueue(state => state.connection);
  const [status, setStatus] = useState('');
  const [onlyProject, setOnlyProject] = useState(false);
  const [limit, setLimit] = useState(25);
  const visible = jobs.filter(job => (!history || !['queued', 'running'].includes(job.status)) && (!status || job.status === status) && (!onlyProject || !slug || job.project === slug));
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
        <option value="">All statuses</option>{(history ? ['done', 'failed', 'cancelled'] : ['queued', 'running', 'done', 'failed', 'cancelled']).map(value => <option key={value} value={value}>{titleCase(value)}</option>)}
      </select></Field>
      {slug && <label className="check-label"><input type="checkbox" checked={onlyProject} onChange={event => { setOnlyProject(event.target.checked); setLimit(25); }} /> Active project only</label>}
      <span className="muted">{visible.length} jobs</span>
    </div>}
    {!visible.length && connection !== 'Connecting' && <Empty title={jobs.length ? 'No matching jobs' : (history ? 'No render history' : 'Queue is empty')} detail={jobs.length ? 'Change the filters to see more jobs.' : 'Start a render from a production workspace.'} />}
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
    <p className="muted">whisper.cpp needs a reviewed local model and matching hash approval records. Blender needs an installed executable. These optional workflows are available through the CLI when configured.</p>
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
