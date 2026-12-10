import { Activity, ArrowDownToLine, ArrowRight, AudioLines, CheckCircle2, Clapperboard, File, Film, Folder, Image, Layers3, TriangleAlert } from 'lucide-react';
import { fileUrl, projectPath, readableBytes, titleCase, useQueue, useResource, type Media, type Operations, type Project } from './data';
import type { Page } from './navigation';
import { Button, Loading } from './ui';

const quickTools = [
  ['Image Studio', 'Layered graphics', Image], ['Video Editor', 'Timeline and captions', Film],
  ['Motion Graphics', 'Animated scenes', Clapperboard], ['Audio Studio', 'Waveforms and cues', AudioLines],
] as const;

export function Overview({ projects, project, create, open, navigate, showEngines }: {
  projects: Project[]; project?: Project; create: () => void; open: (slug: string) => void;
  navigate: (page: Page) => void; showEngines: () => void;
}) {
  const jobs = useQueue(state => state.jobs);
  const connection = useQueue(state => state.connection);
  const recent = projects.filter(item => !item.archived).sort((a, b) => (b.modified || 0) - (a.modified || 0));
  const next = project || recent[0];
  const path = next ? projectPath(next.slug) : null;
  const assets = useResource<Media[]>(path && path + '/assets');
  const exports = useResource<Media[]>(path && path + '/exports');
  const engines = useResource<Operations>('/operations');
  const active = jobs.filter(job => job.status === 'running' || job.status === 'queued').slice(0, 4);
  const recentAssets = (assets.data || []).slice().sort((a, b) => (b.modified || 0) - (a.modified || 0)).slice(0, 4);
  const recentExports = (exports.data || []).slice().sort((a, b) => (b.modified || 0) - (a.modified || 0)).slice(0, 4);
  const engineStates = [
    ['Timeline rendering', engines.data?.timeline], ['Motion graphics', engines.data?.motion],
    ['Local speech', engines.data?.transcribe], ['Local image generation', engines.data?.['local-image']],
  ] as const;
  return <div className="overview-grid">
    <div className="overview-column">
      <section className="resume-panel">
        <div className="resume-icon"><Layers3 size={22} aria-hidden /></div>
        <div className="stack compact">
          <h2>{next ? 'Continue working' : 'Start a project'}</h2>
          <p>{next ? next.title : 'Create a workspace for your brief, media, and exports.'}</p>
        </div>
        <Button variant="primary" onClick={() => next ? open(next.slug) : create()}>
          {next ? 'Open workspace' : 'Create project'} <ArrowRight size={16} aria-hidden />
        </Button>
      </section>
      <section className="panel dashboard-section" aria-label="Quick studio access">
        <div className="section-heading"><h2>Quick access</h2></div>
        <div className="quick-grid">{quickTools.map(([tool, description, Icon]) => <button className="quick-tool" key={tool} onClick={() => navigate(tool)}>
          <Icon size={19} aria-hidden /><span><strong>{tool}</strong><small>{description}</small></span><ArrowRight size={15} aria-hidden />
        </button>)}</div>
      </section>
      <section className="panel dashboard-section">
        <div className="section-heading"><h2>Recent projects</h2><Button variant="ghost" onClick={() => navigate('Projects')}>All projects <ArrowRight size={15} aria-hidden /></Button></div>
        {recent.length ? <ul className="dashboard-list">{recent.slice(0, 4).map(item => <li key={item.slug}>
          <button className="dashboard-row row-button" type="button" onClick={() => open(item.slug)}>
            <Folder size={17} aria-hidden /><span><strong>{item.title}</strong><small>{item.slug}</small></span>
            {item.slug === project?.slug && <span className="pill current">Open</span>}
            <ArrowRight size={15} aria-hidden />
          </button>
        </li>)}</ul> : <p className="muted dashboard-message">Project activity appears here.</p>}
      </section>
      <section className="panel dashboard-section">
        <div className="section-heading"><h2>Recent assets</h2>{project && <Button variant="ghost" onClick={() => navigate('Asset Library')}>Asset Library <ArrowRight size={15} aria-hidden /></Button>}</div>
        <Loading {...assets} retry={assets.refresh}>{recentAssets.length && next ?
          <ul className="asset-strip">{recentAssets.map(item => <li key={item.name}>
            {/\.(png|jpg|jpeg|webp|gif)$/i.test(item.name) ? <img src={fileUrl(next.slug, 'source', item.name)} alt="" loading="lazy" /> : <File size={22} aria-hidden />}
            <span title={item.name}>{item.name}</span>
          </li>)}</ul> : <p className="muted dashboard-message">Imported media appears here.</p>}</Loading>
      </section>
    </div>
    <div className="overview-column">
      <section className="panel dashboard-section">
        <div className="section-heading"><h2>Render queue</h2><Button variant="ghost" onClick={() => navigate('Render Queue')}>View queue <ArrowRight size={15} aria-hidden /></Button></div>
        {!active.length && <p className="muted dashboard-message">{connection === 'Local' ? 'No active renders.' : 'Connecting to the render queue.'}</p>}
        <ul className="dashboard-list">{active.map(job => <li key={job.id} className="dashboard-row">
          <Activity size={17} aria-hidden /><span><strong>{job.output}</strong><small>{job.phase || titleCase(job.status)}</small></span>
          {job.status === 'running' && <progress aria-label={'Render progress for ' + job.output} max={1} value={job.progress ?? undefined} />}
        </li>)}</ul>
        {jobs[0]?.status === 'failed' && <div className="dashboard-warning"><TriangleAlert size={16} aria-hidden /><span>The latest render failed. Open the queue for details.</span></div>}
      </section>
      <section className="panel dashboard-section">
        <div className="section-heading"><h2>Local engines</h2><Button variant="ghost" onClick={showEngines}>Settings <ArrowRight size={15} aria-hidden /></Button></div>
        <Loading {...engines} retry={engines.refresh}>{engines.data && <ul className="dashboard-list">
          {engineStates.map(([name, engine]) => <li className="dashboard-row" key={name}>
            {engine?.available ? <CheckCircle2 size={16} className="status-ready" aria-hidden /> : <span className="status-dot waiting" aria-hidden />}
            <span><strong>{name}</strong>{!engine?.available && engine?.requires.length ? <small>{engine.requires.join(', ')}</small> : null}</span>
            <small>{engine?.available ? 'Ready' : 'Setup needed'}</small>
          </li>)}</ul>}</Loading>
      </section>
      <section className="panel dashboard-section">
        <div className="section-heading"><h2>Completed exports</h2>{project && <Button variant="ghost" onClick={() => navigate('Exports')}>All exports <ArrowRight size={15} aria-hidden /></Button>}</div>
        <Loading {...exports} retry={exports.refresh}>{recentExports.length && next ?
          <ul className="dashboard-list">{recentExports.map(item => <li key={item.name} className="dashboard-row">
            <File size={17} aria-hidden /><span><strong>{item.name}</strong><small>{readableBytes(item.bytes)}</small></span>
            <a className="button ghost" aria-label={'Download ' + item.name} href={fileUrl(next.slug, 'exports', item.name) + '?download=true'}>
              <ArrowDownToLine size={17} aria-hidden />
            </a>
          </li>)}</ul> : <p className="muted dashboard-message">Completed files appear here after rendering.</p>}</Loading>
      </section>
    </div>
  </div>;
}
