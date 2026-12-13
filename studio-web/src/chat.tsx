import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Archive, ArchiveRestore, AudioLines, Clapperboard, Download, Film, Image as ImageIcon, MoreHorizontal, Paperclip, PenLine,
  Pin, PinOff, RefreshCw, Shapes, ZoomIn, SquarePen, Scissors, Send, Sparkles, SquareDashedMousePointer, Trash2, Type, Wand2, X, Layers,
} from 'lucide-react';
import { KitPicker } from './brand-kits';
import { api, fileUrl, notify, preferences, projectPath, useQueue, useResource, type Job } from './data';
import type { ProviderOverview } from './ai-providers';
import { Button, Loading, Modal } from './ui';

export interface Conversation { id: string; title: string; project: string; provider: string; model: string; pinned: boolean; archived: boolean; updated: number; messages?: number }
interface JobRef { id: string; output: string; status: string; kind: 'image' | 'video' | 'audio' | 'analysis' | 'file'; engine?: string; seed?: number; prompt?: string; series?: string;
  logo?: string; kit?: string; qc?: { passed: boolean; failed: string[]; seconds: number; requested?: number; claims?: string[]; scenes?: number[] } }
interface ChatMessage { id: number; role: 'user' | 'assistant'; text: string; created: number;
  data: { jobs?: JobRef[]; attachments?: string[]; provider?: string; model?: string; kind?: string; error?: string; unsupported?: string[]; kit?: string;
    revision_of?: string; open?: string } }
type Mode = 'auto' | 'image' | 'video' | 'reel' | 'logo' | 'animation' | 'audio' | 'writing' | 'editing';
interface Target { message: number; output: string; action: 'revise' | 'variations' | 'regenerate' | 'region'; region?: number[] }

const modes: [Mode, string][] = [['auto', 'Auto'], ['image', 'Image'], ['video', 'Video'], ['reel', 'Reel'], ['logo', 'Logo'],
  ['animation', 'Animation'], ['audio', 'Audio'], ['writing', 'Writing'], ['editing', 'Editing']];
const quick: [string, Mode, string, typeof ImageIcon][] = [
  ['Create an image', 'image', 'Create an image of ', ImageIcon], ['Generate a video', 'video', 'Generate a short video of ', Film],
  ['Create a reel', 'reel', 'Create a 30-second Instagram reel about ', Clapperboard], ['Design a logo', 'logo', 'Design a logo for ', Sparkles],
  ['Animate a photo', 'animation', 'Animate this photo: ', Wand2], ['Edit a video', 'editing', 'Edit this footage into a tight cut with captions', Scissors],
  ['Generate narration', 'audio', 'Narrate: "', AudioLines], ['Write a script', 'writing', 'Write a script for ', Type],
  ['Create an animated short film', 'reel', 'Create a 60-second animated short story about ', Layers],
];

const editors: Partial<Record<JobRef['kind'], string>> = { image: 'image-studio', video: 'video-editor', audio: 'audio-studio', analysis: 'auto-video-editor' };

interface VectorReport { files: Record<string, string>; checks: Record<string, { paths: number; vector: boolean }>; fidelity_ssim: number | null; all_vector: boolean }
const vectorLabels: Record<string, string> = { svg_original: 'SVG', svg_dark: 'One-colour SVG (dark)', svg_light: 'One-colour SVG (light)',
  svg_brand: 'Brand-colour SVG', transparent_png: 'Transparent PNG', lockup_horizontal_svg: 'Lockup SVG (side by side)',
  lockup_stacked_svg: 'Lockup SVG (stacked)', lockup_horizontal_png: 'Lockup PNG (side by side)', lockup_stacked_png: 'Lockup PNG (stacked)' };

/** Trace a generated logo mark into real SVG paths, with variants and an editable lockup carrying the brand name as text. */
function VectorExport({ slug, job }: { slug: string; job: JobRef }) {
  const [name, setName] = useState(job.logo || '');
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState<VectorReport | null>(null);
  async function run() {
    setBusy(true);
    try { setReport(await api<VectorReport>('/tools/vectorize_logo', 'POST', { project: slug, source: job.output, name: name.trim(), kit: job.kit || '' })); }
    catch (error) { notify((error as Error).message, true); } finally { setBusy(false); }
  }
  if (report) {
    const paths = report.checks.original?.paths ?? 0;
    return <div className="vector-export"><p className="small muted" role="status">Vector export: {paths} paths, no embedded raster
      {report.fidelity_ssim !== null ? `, tracing similarity ${report.fidelity_ssim.toFixed(3)}` : ''}. The name is live text you can edit.</p>
      <ul>{Object.entries(report.files).map(([key, file]) => <li key={key}><a href={fileUrl(slug, 'exports', file)} download={file}>{vectorLabels[key] || file}</a></li>)}</ul></div>;
  }
  return <div className="vector-export row-actions">
    <label className="field inline"><span>Name in lockup</span><input value={name} maxLength={60} onChange={event => setName(event.target.value)} /></label>
    <Button variant="ghost" busy={busy} onClick={() => void run()}><Shapes size={15} aria-hidden /> Export SVG</Button></div>;
}

/** Optional finishing: Real-ESRGAN upscaling and, for video, doubled frame rate; shows a before/after comparison. */
function Enhance({ slug, job }: { slug: string; job: JobRef }) {
  const [open, setOpen] = useState(false);
  const [upscale, setUpscale] = useState(2);
  const [interpolate, setInterpolate] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<JobRef | null>(null);
  const live = useQueue(state => state.jobs.find(item => item.id === result?.id));
  async function run() {
    setBusy(true);
    try { setResult((await api<{ jobs: JobRef[] }>('/tools/enhance_media', 'POST', { project: slug, source: job.output, upscale, interpolate })).jobs[0]); }
    catch (error) { notify((error as Error).message, true); } finally { setBusy(false); }
  }
  if (result) {
    const status = live?.status || result.status;
    if (status !== 'done') return <p className="small muted" role="status">{status === 'failed' ? `Enhancement failed: ${live?.error || 'see Render Queue'}` : live?.phase || 'Enhancing…'}</p>;
    const compare = result.output.replace(/\.(png|mp4)$/, '-compare.$1');
    return <div className="enhance-result"><p className="small muted">Before (left) and after (right):</p>
      {result.kind === 'image' ? <img src={fileUrl(slug, 'exports', compare)} alt="Before and after enhancement" />
        : <video src={fileUrl(slug, 'exports', compare)} controls preload="metadata" aria-label="Before and after enhancement" />}
      <a className="button ghost" href={fileUrl(slug, 'exports', result.output)} download={result.output}><Download size={15} aria-hidden /> Download enhanced</a></div>;
  }
  if (!open) return <Button variant="ghost" onClick={() => setOpen(true)}><ZoomIn size={15} aria-hidden /> Enhance</Button>;
  return <div className="vector-export row-actions">
    <label className="field inline"><span>Upscale</span><select value={upscale} onChange={event => setUpscale(Number(event.target.value))}>
      {job.kind === 'video' && <option value={1}>None</option>}<option value={2}>2×</option><option value={4}>4×</option></select></label>
    {job.kind === 'video' && <label className="check-label"><input type="checkbox" checked={interpolate} onChange={event => setInterpolate(event.target.checked)} /> Smoother motion (2× frame rate)</label>}
    <Button variant="primary" busy={busy} disabled={upscale === 1 && !interpolate} onClick={() => void run()}>Enhance</Button>
    <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button></div>;
}

function chatHash(id?: string) { return '#ai-creative-chat' + (id ? '/' + id : ''); }

function Artifact({ slug, job, live, onAction }: { slug: string; job: JobRef; live?: Job; onAction: (target: Omit<Target, 'message'>) => void }) {
  const [selecting, setSelecting] = useState(false);
  const [box, setBox] = useState<number[] | null>(null);
  const start = useRef<[number, number] | null>(null);
  const status = live?.status || job.status;
  const url = fileUrl(slug, 'exports', job.output);
  const [meta, setMeta] = useState('');
  if (status !== 'done') {
    return <div className="artifact pending" role="status" aria-label={`${job.kind} ${status}`}>
      <div className="artifact-progress"><span style={{ width: `${Math.round((live?.progress ?? 0) * 100)}%` }} /></div>
      <p>{status === 'failed' ? `Failed: ${live?.error || 'see Render Queue'}` : status === 'cancelled' ? 'Cancelled' : live?.phase || (status === 'queued' ? 'Queued' : 'Working')}</p>
      {(status === 'queued' || status === 'running') && <Button variant="ghost" onClick={() => api(`/jobs/${job.id}/cancel`, 'POST').catch(error => notify(error.message, true))}>Cancel</Button>}
      {job.engine && <p className="muted small">{job.engine}</p>}
    </div>;
  }
  const point = (event: React.PointerEvent<HTMLDivElement>): [number, number] => {
    const rect = event.currentTarget.getBoundingClientRect();
    return [Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width)), Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height))];
  };
  return <figure className={'artifact ' + job.kind}>
    {job.kind === 'image' && <div className="artifact-media">
      <img src={url} alt={job.prompt ? `Generated: ${job.prompt}` : 'Generated image'} />
      {selecting && <div className="region-layer" aria-label="Drag to select a region"
        onPointerDown={event => { start.current = point(event); setBox(null); event.currentTarget.setPointerCapture(event.pointerId); }}
        onPointerMove={event => { if (!start.current) return; const [x, y] = point(event); const [sx, sy] = start.current;
          setBox([Math.min(sx, x), Math.min(sy, y), Math.abs(x - sx), Math.abs(y - sy)]); }}
        onPointerUp={() => { start.current = null; }}>
        {box && <span className="region-box" style={{ left: `${box[0] * 100}%`, top: `${box[1] * 100}%`, width: `${box[2] * 100}%`, height: `${box[3] * 100}%` }} />}
      </div>}
    </div>}
    {job.kind === 'video' && <video src={url + '#t=1.8'} controls preload="metadata" aria-label="Generated video"
      onLoadedMetadata={event => setMeta(`${event.currentTarget.videoWidth}×${event.currentTarget.videoHeight} · ${event.currentTarget.duration.toFixed(1)} s`)} />}
    {job.kind === 'audio' && <audio src={url} controls preload="metadata" aria-label="Generated narration"
      onLoadedMetadata={event => setMeta(`${event.currentTarget.duration.toFixed(1)} s`)} />}
    {(job.kind === 'analysis' || job.kind === 'file') && <p>Ready: {job.output}</p>}
    <figcaption>
      <span className="muted small">{[job.engine, meta, job.seed !== undefined ? `seed ${job.seed}` : ''].filter(Boolean).join(' · ')}</span>
      {job.qc && <span className={'small ' + (job.qc.passed ? 'muted' : 'warn')} role="status">
        {job.qc.passed ? 'Automated checks passed' : 'Automated checks flagged: ' + job.qc.failed.join(', ').replaceAll('_', ' ')}
        {' · '}{job.qc.seconds.toFixed(1)} s{job.qc.requested ? ` of ${job.qc.requested} s requested` : ''} (automated only; please watch it)</span>}
      {job.qc?.scenes?.length ? <p className="small warn">Check the pictures in scene {job.qc.scenes.join(', ')}.</p> : null}
      {job.qc?.claims?.length ? <div className="small warn"><p>Check these claims before publishing:</p>
        <ul>{job.qc.claims.map(claim => <li key={claim}>{claim}</li>)}</ul></div> : null}
      <div className="artifact-actions">
        {job.kind === 'image' && !selecting && <>
          <Button variant="ghost" onClick={() => onAction({ output: job.output, action: 'variations' })}><Layers size={15} aria-hidden /> Variations</Button>
          <Button variant="ghost" onClick={() => onAction({ output: job.output, action: 'regenerate' })}><RefreshCw size={15} aria-hidden /> Regenerate</Button>
          <Button variant="ghost" onClick={() => { setSelecting(true); setBox(null); }}><SquareDashedMousePointer size={15} aria-hidden /> Edit a region</Button>
          <Button variant="ghost" onClick={() => onAction({ output: job.output, action: 'revise' })}><PenLine size={15} aria-hidden /> Revise</Button>
        </>}
        {selecting && <>
          <Button variant="primary" disabled={!box || box[2] < .02 || box[3] < .02} onClick={() => { if (box) onAction({ output: job.output, action: 'region', region: box }); setSelecting(false); }}>Use this region</Button>
          <Button variant="ghost" onClick={() => setSelecting(false)}>Cancel</Button></>}
        {job.kind === 'video' && job.series && <Button variant="ghost" onClick={() => onAction({ output: job.output, action: 'revise' })}><PenLine size={15} aria-hidden /> Revise scenes</Button>}
        {job.kind !== 'analysis' && <a className="button ghost" href={url} download={job.output}><Download size={15} aria-hidden /> Download</a>}
        {editors[job.kind] && <Button variant="ghost" onClick={() => { preferences({ project: slug }); window.location.hash = '#' + editors[job.kind]; }}>
          <SquarePen size={15} aria-hidden /> Open in editor</Button>}
      </div>
      {job.kind === 'image' && job.logo !== undefined && <VectorExport slug={slug} job={job} />}
      {(job.kind === 'image' || job.kind === 'video') && <Enhance slug={slug} job={job} />}
    </figcaption>
  </figure>;
}

export function ChatWorkspace({ conversationId, navigate }: { conversationId?: string; navigate: (hash: string) => void }) {
  const providers = useResource<ProviderOverview>('/providers');
  const thread = useResource<{ conversation: Conversation; messages: ChatMessage[] }>(conversationId ? '/chat/conversations/' + conversationId : null);
  const jobs = useQueue(state => state.jobs);
  const [text, setText] = useState('');
  const [mode, setMode] = useState<Mode>('auto');
  const [kitChoice, setKit] = useState<string | null>(null);
  // the conversation keeps using the brand kit its last request used, until another is picked
  const kit = kitChoice ?? [...(thread.data?.messages || [])].reverse().find(item => item.data?.kit !== undefined)?.data?.kit ?? '';
  const [provider, setProvider] = useState('');
  const [model, setModel] = useState('');
  const [attachments, setAttachments] = useState<string[]>([]);
  const [target, setTarget] = useState<Target | null>(null);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLTextAreaElement | null>(null);
  const file = useRef<HTMLInputElement | null>(null);
  const end = useRef<HTMLDivElement | null>(null);
  const conversation = thread.data?.conversation;
  const chosen = provider || conversation?.provider || providers.data?.global.default_provider || 'ollama';
  const row = providers.data?.providers.find(item => item.id === chosen);
  const live = useMemo(() => new Map(jobs.map(job => [job.id, job])), [jobs]);
  const messages = thread.data?.messages || [];
  const pending = messages.some(m => m.data.jobs?.some(j => { const s = live.get(j.id)?.status || j.status; return s === 'queued' || s === 'running'; }));
  const refreshThread = thread.refresh;

  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }); }, [messages.length]);
  useEffect(() => { if (!pending) refreshThread(); }, [pending, refreshThread]);

  // Created here but opened only once the first message is saved: opening it earlier mounts a new view that loads the
  // thread before the message exists and is never told to reload it.
  const created = useRef<Conversation | null>(null);
  async function ensureConversation() {
    if (conversation) return conversation;
    created.current ??= await api<Conversation>('/chat/conversations', 'POST', { provider: chosen, model });
    return created.current;
  }

  async function attach(files: FileList | null) {
    if (!files?.length) return;
    try {
      let current = await ensureConversation();
      if (!current.project) {
        const made = await api<{ project: string }>('/tools/create_project', 'POST', { title: current.title === 'New creation' ? 'Creative chat' : current.title });
        current = created.current = await api<Conversation>('/chat/conversations/' + current.id, 'PUT', { project: made.project });
      }
      const names: string[] = [];
      for (const item of Array.from(files).slice(0, 10)) {
        const form = new FormData();
        form.append('file', item);
        const saved = await api<{ name: string }>(projectPath(current.project) + '/assets', 'POST', form);
        names.push(saved.name || item.name);
      }
      setAttachments(value => [...value, ...names].slice(0, 10));
      thread.refresh();
    } catch (error) { notify((error as Error).message, true); }
  }

  async function send(body?: Partial<{ text: string; target: Target }>) {
    const message = (body?.text ?? text).trim();
    if (!message || busy) return;
    setBusy(true);
    try {
      const current = await ensureConversation();
      const sendTarget = body?.target || target;
      await api('/chat/conversations/' + current.id + '/messages', 'POST', {
        text: message, mode, provider: chosen, model: model || (chosen === current.provider ? current.model : ''), attachments, kit,
        ...(sendTarget ? { target: sendTarget } : {}),
      });
      setText(''); setAttachments([]); setTarget(null);
      if (conversationId === current.id) thread.refresh(); else navigate(chatHash(current.id));
    } catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }

  function act(message: ChatMessage, action: Omit<Target, 'message'>) {
    const next = { ...action, message: message.id };
    if (action.action === 'variations') send({ text: 'Make variations of this image', target: next });
    else if (action.action === 'regenerate') send({ text: 'Regenerate this image', target: next });
    else { setTarget(next); input.current?.focus(); }
  }

  const header = <div className="chat-header">
    <label className="provider-picker"><span>AI</span>
      <select aria-label="AI provider" value={chosen} onChange={event => { setProvider(event.target.value); setModel(''); }}>
        {providers.data?.providers.filter(item => item.chat).map(item => <option key={item.id} value={item.id}
          disabled={item.kind === 'cloud' && !item.credential}>{item.name}{item.kind === 'local' ? ' (local)' : item.credential ? '' : ' (no key)'}</option>)}
      </select></label>
    <label className="provider-picker"><span>Model</span>
      <select aria-label="AI model" value={model || (chosen === conversation?.provider ? conversation?.model : '') || row?.settings.default_model || ''}
        onChange={event => setModel(event.target.value)}>
        <option value="">{row?.settings.default_model ? `Default (${row.settings.default_model})` : 'Automatic'}</option>
        {row?.models.map(item => <option key={item}>{item}</option>)}</select></label>
    <KitPicker value={kit} change={setKit} />
    {row?.kind === 'cloud' && !row.settings.cloud_allowed && <span className="warn small" role="status">Cloud processing is off for {row.name}. Allow it in AI Providers.</span>}
  </div>;

  const composer = <form className="composer" onSubmit={event => { event.preventDefault(); send(); }}>
    {target && <p className="composer-target" role="status">{target.action === 'region' ? 'Editing the selected region of ' : 'Revising '}{target.output}
      <Button variant="ghost" aria-label="Stop revising" onClick={() => setTarget(null)}><X size={14} /></Button></p>}
    {attachments.length > 0 && <ul className="attachments" aria-label="Attachments">{attachments.map(name => <li key={name}>{name}
      <button type="button" aria-label={'Remove ' + name} onClick={() => setAttachments(value => value.filter(item => item !== name))}><X size={12} /></button></li>)}</ul>}
    <textarea ref={input} aria-label="Describe what you want to create" rows={3} value={text} maxLength={8000}
      placeholder={target ? 'Describe the change, for example “make the background darker”' : 'Describe what you want to create…'}
      onChange={event => setText(event.target.value)}
      onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(); } }} />
    <div className="composer-bar">
      <input ref={file} type="file" multiple hidden accept="image/*,video/*,audio/*"
        onChange={event => { attach(event.target.files); event.target.value = ''; }} />
      <Button variant="ghost" aria-label="Attach files" title="Attach images, video or audio" onClick={() => file.current?.click()}><Paperclip size={17} /></Button>
      <select aria-label="Creation mode" value={mode} onChange={event => setMode(event.target.value as Mode)}>
        {modes.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>
      <span className="muted small composer-route">{chosen === 'ollama' ? 'Local AI' : row?.name}</span>
      <Button type="submit" variant="primary" busy={busy} disabled={!text.trim()}><Send size={16} aria-hidden /> Create</Button>
    </div>
  </form>;

  if (!conversationId) {
    return <div className="chat-home">
      {header}
      <h2 className="chat-greeting">What would you like to create?</h2>
      {composer}
      <div className="quick-actions" aria-label="Quick creation">{quick.map(([label, kind, prefix, Icon]) =>
        <button key={label} type="button" onClick={() => { setMode(kind); setText(prefix); input.current?.focus(); }}><Icon size={16} aria-hidden />{label}</button>)}</div>
      <p className="muted small chat-footnote">Local engines by default: SDXL and Wan 2.1 through ComfyUI, Kokoro narration, FFmpeg and HyperFrames.
        Cloud AI is used only for the providers you allow.</p>
    </div>;
  }
  return <Loading {...thread} retry={thread.refresh}>{conversation && <div className="chat-thread">
    {header}
    <ol className="messages" aria-label="Conversation">{messages.map(message => <li key={message.id} className={'message ' + message.role}>
      {message.data.attachments && message.data.attachments.length > 0 && <p className="muted small">Attached: {message.data.attachments.join(', ')}</p>}
      <div className="message-text">{message.text}</div>
      {message.role === 'assistant' && (message.data.provider || message.data.jobs?.length) && <p className="message-meta small">
        {message.data.provider && <>Reasoning: {message.data.provider}{message.data.model ? ` · ${message.data.model}` : ''}</>}
        {message.data.jobs?.[0]?.engine && <> · Rendering: {message.data.jobs[0].engine}</>}</p>}
      {message.data.error && <p className="error-text" role="alert">{message.data.error}</p>}
      {message.data.jobs && message.data.jobs.length > 0 && <div className={'artifacts count-' + message.data.jobs.length}>
        {message.data.jobs.map(job => <Artifact key={job.id} slug={conversation.project} job={job} live={live.get(job.id)} onAction={action => act(message, action)} />)}</div>}
    </li>)}</ol>
    <div ref={end} />
    {composer}
  </div>}</Loading>;
}

export function ConversationList({ current, open }: { current?: string; open: (id?: string) => void }) {
  const [query, setQuery] = useState('');
  const [archived, setArchived] = useState(false);
  const [renaming, setRenaming] = useState<Conversation | null>(null);
  const [deleting, setDeleting] = useState<Conversation | null>(null);
  const [menu, setMenu] = useState('');
  const list = useResource<Conversation[]>(`/chat/conversations?archived=${archived}&q=${encodeURIComponent(query)}`);
  const refresh = list.refresh;
  useEffect(() => { refresh(); }, [current, refresh]);
  async function update(id: string, change: Partial<Conversation>) {
    try { await api('/chat/conversations/' + id, 'PUT', change); list.refresh(); } catch (error) { notify((error as Error).message, true); }
  }
  const groupsByProject = (list.data || []).reduce<Record<string, Conversation[]>>((all, row) => {
    const key = row.pinned ? 'Pinned' : 'Recent';
    (all[key] ||= []).push(row); return all;
  }, {});
  return <section className="conversation-list" aria-label="Recent conversations">
    <div className="conversation-tools">
      <input type="search" aria-label="Search conversations" placeholder="Search conversations" value={query} onChange={event => setQuery(event.target.value)} />
      <Button variant="ghost" aria-pressed={archived} title={archived ? 'Show active conversations' : 'Show archived conversations'}
        aria-label={archived ? 'Show active conversations' : 'Show archived conversations'} onClick={() => setArchived(value => !value)}>
        {archived ? <ArchiveRestore size={15} /> : <Archive size={15} />}</Button>
    </div>
    {Object.entries(groupsByProject).map(([label, rows]) => <div key={label}><p className="nav-sublabel">{archived ? 'Archived' : label}</p>
      <ul>{rows.slice(0, 30).map(row => <li key={row.id} className={row.id === current ? 'active' : ''}>
        <button type="button" className="conversation-link" aria-current={row.id === current ? 'page' : undefined} onClick={() => open(row.id)} title={row.title}>
          {row.pinned && <Pin size={12} aria-hidden />}<span>{row.title}</span></button>
        <Button variant="ghost" className="conversation-menu" aria-label={'Actions for ' + row.title} aria-expanded={menu === row.id}
          onClick={() => setMenu(value => value === row.id ? '' : row.id)}><MoreHorizontal size={15} /></Button>
        {menu === row.id && <div className="conversation-actions" role="group" aria-label={'Actions for ' + row.title}>
          <Button variant="ghost" onClick={() => { setRenaming(row); setMenu(''); }}><PenLine size={14} /> Rename</Button>
          <Button variant="ghost" onClick={() => { update(row.id, { pinned: !row.pinned }); setMenu(''); }}>{row.pinned ? <PinOff size={14} /> : <Pin size={14} />} {row.pinned ? 'Unpin' : 'Pin'}</Button>
          <Button variant="ghost" onClick={() => { update(row.id, { archived: !row.archived }); setMenu(''); }}><Archive size={14} /> {row.archived ? 'Restore' : 'Archive'}</Button>
          <Button variant="ghost" onClick={() => { setDeleting(row); setMenu(''); }}><Trash2 size={14} /> Delete</Button>
        </div>}
      </li>)}</ul></div>)}
    {list.data && !list.data.length && <p className="muted small">{archived ? 'No archived conversations' : 'No conversations yet'}</p>}
    <Modal open={Boolean(renaming)} onOpenChange={value => !value && setRenaming(null)} title="Rename conversation" description="Give this conversation a clear name.">
      {renaming && <form className="stack" onSubmit={event => { event.preventDefault(); const value = new FormData(event.currentTarget).get('title') as string;
        if (value.trim()) update(renaming.id, { title: value.trim() }); setRenaming(null); }}>
        <input name="title" aria-label="Conversation name" defaultValue={renaming.title} maxLength={120} autoFocus />
        <Button type="submit" variant="primary">Rename</Button></form>}
    </Modal>
    <Modal open={Boolean(deleting)} onOpenChange={value => !value && setDeleting(null)} title="Delete conversation?"
      description="The conversation and its messages are deleted. Generated files stay in the project.">
      {deleting && <div className="row-actions"><Button variant="primary" onClick={async () => {
        try { await api('/chat/conversations/' + deleting.id, 'DELETE'); if (deleting.id === current) open(undefined); list.refresh(); }
        catch (error) { notify((error as Error).message, true); }
        setDeleting(null);
      }}>Delete</Button><Button onClick={() => setDeleting(null)}>Keep it</Button></div>}
    </Modal>
  </section>;
}
