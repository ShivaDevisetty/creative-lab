import { lazy, Suspense, useRef, useState } from 'react';
import { api, fileUrl, notify, projectPath, useResource, type Operations } from './data';
import { EditorPanels } from './editor-panels';
import { Button, Empty, ErrorState, Field, Loading, Modal } from './ui';
import { NarrationStudio } from './narration';
import { Asset, DocumentActions, DocumentView, Numeric, replace, useDraft, type EditorProps } from './v9-design';

export { GraphicStudio, StoryboardStudio, ChartStudio } from './v9-design';

type Provider = { id: string; online: boolean; inference: boolean; host?: string; port?: number; detail: string;
  models: { name: string; bytes: number | null; quantization?: string; license: string; ready?: boolean }[] };
type Doctor = { ready: boolean; python: string; platform: string; cpu_threads: number; acceleration: string | null; h264_encoder: boolean; required: Record<string, boolean>; tool_versions: Record<string, string | null>;
  disk_free_bytes: number; memory_bytes: number | null; gpu: string | null; browser?: string; optional: Record<string, boolean>; remediation: Record<string, string> };

export function DoctorPanel() {
  const resource = useResource<Doctor>('/doctor');
  const data = resource.data;
  function download() {
    if (!data) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url; link.download = 'creative-lab-doctor.json'; link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <Loading {...resource} retry={resource.refresh}>{data && <section className="panel stack compact">
    <div className="section-heading"><h2>Creative Lab Doctor</h2><div className="actions"><Button busy={resource.refreshing} onClick={resource.refresh}>Check readiness</Button><Button onClick={download}>Download report</Button></div></div>
    <p role="status">{data.ready ? 'Core tools and build are available' : 'Some required tools are missing'}</p>
    <dl className="v9-facts">
      <div><dt>System</dt><dd>{data.platform} · Python {data.python}</dd></div>
      <div><dt>CPU threads</dt><dd>{data.cpu_threads || 'Unavailable'}</dd></div>
      <div><dt>H.264 encoder</dt><dd>{data.h264_encoder ? 'Available' : 'Unavailable'}</dd></div>
      <div><dt>GPU</dt><dd>{data.gpu || 'NVIDIA runtime did not report a GPU'}</dd></div>
      <div><dt>RAM and free disk</dt><dd>{data.memory_bytes ? (data.memory_bytes / 2 ** 30).toFixed(1) + ' GiB RAM' : 'RAM unavailable'} · {(data.disk_free_bytes / 2 ** 30).toFixed(1)} GiB free disk</dd></div>
      <div><dt>Browser</dt><dd>{data.browser || 'No browser executable found'}</dd></div>
      {Object.entries(data.tool_versions).map(([tool, version]) => <div key={tool}><dt>{tool}</dt><dd>{version || 'Unavailable'}</dd></div>)}
      {Object.entries(data.optional).map(([tool, ready]) => <div key={tool}><dt>{tool.replaceAll('_', ' ')}</dt><dd>{ready ? 'Available' : 'Unavailable'}</dd></div>)}
    </dl>
    {data.acceleration && <details><summary>Reported FFmpeg acceleration</summary><pre>{data.acceleration}</pre></details>}
    {Object.entries(data.required).filter(([, ready]) => !ready).map(([tool]) => <p className="muted" key={tool}>{data.remediation[tool] || tool + ' is required'}</p>)}
  </section>}</Loading>;
}

import { canLink, type WorkflowGraphNode } from './workflow-model';

const WorkflowGraph = lazy(() => import('./workflow-graph').then(module => ({ default: module.WorkflowGraph })));
const MeasuredWaveform = lazy(() => import('./measured-waveform').then(module => ({ default: module.MeasuredWaveform })));
type Node = WorkflowGraphNode;
type Workflow = { version: 1; nodes: Node[] };

export function WorkflowStudio(props: EditorProps) {
  return <DocumentView<Workflow> slug={props.slug} kind="workflow">{initial => <WorkflowEditor {...props} initial={initial} />}</DocumentView>;
}

export function useProvider() {
  const [provider, select] = useState('ollama');
  const [checked, setChecked] = useState(false);
  const status = useResource<Provider>('/providers/' + provider, checked);
  return { provider, select, checked, setChecked, status };
}

export function ProviderPanel({ connection, title = 'Local providers' }: { connection: ReturnType<typeof useProvider>; title?: string }) {
  const { provider, select, checked, setChecked, status } = connection;
  const models = status.data?.models || [];
  return <section className="panel stack compact" aria-label="Local providers"><h2>{title}</h2>
      <Field label="Provider"><select value={provider} onChange={event => { select(event.target.value); setChecked(false); }}>
        <option value="ollama">Ollama</option><option value="llama">llama.cpp</option><option value="comfyui">ComfyUI</option><option value="open-higgsfield">Open-Higgsfield</option>
      </select></Field>
      <div><Button busy={status.refreshing} onClick={() => { setChecked(true); status.refresh(); }}>Check connection</Button></div>
      {checked && status.error && <ErrorState message={status.error} retry={status.refresh} />}
      {checked && status.data && <p role="status">{status.data.detail}{status.data.online && ' · ' + status.data.host + ':' + status.data.port}</p>}
      {checked && !!models.length && <ul className="v9-models">{models.map(model => <li key={model.name}><strong>{model.name}</strong> {model.bytes ? '· ' + (model.bytes / 2 ** 30).toFixed(2) + ' GiB' : ''} {model.quantization || ''} {model.ready === undefined ? '' : model.ready ? 'Installed and ready' : 'Unavailable'} <span className="muted">{model.license}</span></li>)}</ul>}
    </section>;
}

function WorkflowEditor({ initial, slug, assets, onQueued }: EditorProps & { initial: Workflow }) {
  const draft = useDraft(initial, slug, 'workflow', onQueued);
  const connection = useProvider();
  const { provider, status } = connection;
  const [result, setResult] = useState('');
  const models = status.data?.models || [];
  const writing = useResource<{ settings: { writing_model: string } }>(
    draft.value.nodes.some(node => node.operation === 'text') ? '/providers/ollama/configuration' : null);
  const setNodes = (nodes: Node[]) => draft.change({ ...draft.value, nodes });
  function add(operation: Node['operation']) {
    const nodes = draft.value.nodes;
    let serial = 1;
    while (nodes.some(node => node.id === 'step-' + serial)) serial++;
    const config: Record<string, string> = operation === 'text'
      ? { provider: provider === 'llama' ? 'llama' : 'ollama',
          model: provider === 'llama' ? models[0]?.name || '' : writing.data?.settings.writing_model || '', prompt: '' } : { file: '' };
    setNodes([...nodes, { id: 'step-' + serial, operation, depends_on: nodes.length ? [nodes[nodes.length - 1].id] : [], config }]);
  }
  async function showResult() {
    try { setResult(JSON.stringify(await api(projectPath(slug) + '/files/exports/' + encodeURIComponent(draft.output)), null, 2)); }
    catch (error) { notify((error as Error).message, true); }
  }
  return <div className="stack">
    <ProviderPanel connection={connection} />
    <div className="actions">
      <Button disabled={draft.value.nodes.length >= 8} onClick={() => add('analyze')}>Add reference analysis</Button>
      <Button disabled={draft.value.nodes.length >= 8} onClick={() => add('waveform')}>Add waveform</Button>
      <Button disabled={draft.value.nodes.length >= 8} onClick={() => add('text')}>Add local text</Button>
    </div>
    {!!draft.value.nodes.length && <Suspense fallback={<p role="status">Loading workflow graph…</p>}><WorkflowGraph nodes={draft.value.nodes} change={setNodes} /></Suspense>}
    {draft.value.nodes.map((node, index) => {
      const update = (value: Node) => setNodes(replace(draft.value.nodes, index, value));
      const config = (key: string, value: string) => update({ ...node, config: { ...node.config, [key]: value } });
      return <section className="panel stack compact" key={node.id}><h2>{node.id} · {node.operation}</h2>
        {draft.value.nodes.length > 1 && <fieldset className="stack compact"><legend>Run {node.id} after</legend>
          {draft.value.nodes.filter(item => item.id !== node.id).map(item => <label className="check-label" key={item.id}>
            <input type="checkbox" checked={node.depends_on.includes(item.id)}
              disabled={!canLink(draft.value.nodes, item.id, node.id)}
              onChange={event => update({ ...node, depends_on: event.target.checked
                ? [...node.depends_on, item.id] : node.depends_on.filter(id => id !== item.id) })} /> {item.id}
          </label>)}
        </fieldset>}
        {node.operation === 'text' ? <>
          <Field label="Text provider"><select value={node.config.provider} onChange={event => config('provider', event.target.value)}><option value="ollama">Ollama</option><option value="llama">llama.cpp</option></select></Field>
          <Field label="Installed model name"><input list="known-local-models" value={node.config.model} onChange={event => config('model', event.target.value)} /></Field>
          {node.config.provider === 'ollama' && writing.data && <div><Button onClick={() => {
            if (writing.data) config('model', writing.data.settings.writing_model);
          }}>Use default writing model</Button></div>}
          <Field label="Text prompt"><textarea rows={4} maxLength={12000} value={node.config.prompt} onChange={event => config('prompt', event.target.value)} /></Field>
        </> : <Asset label="Source media" assets={assets} value={node.config.file} change={file => config('file', file)} />}
        <div><Button onClick={() => setNodes(draft.value.nodes.filter(item => item.id !== node.id).map(item => ({ ...item, depends_on: item.depends_on.filter(id => id !== node.id) })))}>Remove node</Button></div>
      </section>;
    })}
    <datalist id="known-local-models">{models.map(model => <option key={model.name} value={model.name} />)}</datalist>
    <DocumentActions draft={draft} label="Run workflow" />
    <div><Button onClick={showResult}>Read workflow result</Button></div>
    {result && <section className="panel stack compact"><h2>Workflow output</h2><pre>{result}</pre></section>}
  </div>;
}

type Cues = { version: 1; duration: number; seed: number; cues: { kind: string; at: number; duration: number; gain: number; pan: number }[] };

export function AudioWorkspace(props: EditorProps & { operations?: Operations }) {
  return <div className="stack"><WaveformStudio {...props} /><NarrationStudio slug={props.slug} /><SpeechStudio {...props} />
    <DocumentView<Cues> slug={props.slug} kind="cues">{initial => <CueEditor {...props} initial={initial} />}</DocumentView></div>;
}

function WaveformStudio({ slug, assets, onQueued }: EditorProps) {
  const [source, choose] = useState('');
  const [start, setStart] = useState(0);
  const [seconds, setSeconds] = useState(3);
  const [gain, setGain] = useState(1);
  const [name, setName] = useState('audio-trim.wav');
  const [busy, setBusy] = useState('');
  const [measure, setMeasure] = useState<{ start: number; duration: number; peaks: number[]; peak: number }>();
  const player = useRef<HTMLAudioElement>(null);
  async function run(trim: boolean) {
    setBusy(trim ? 'trim' : 'measure');
    try {
      if (trim) {
        await api(projectPath(slug) + '/jobs', 'POST', { operation: 'audio-trim', source, output: name, start, audio_length: seconds, gain });
        notify('Audio trim queued'); onQueued();
      } else setMeasure(await api(projectPath(slug) + '/waveform/' + encodeURIComponent(source) + '?start=' + start + '&duration=' + seconds));
    } catch (error) { notify((error as Error).message, true); }
    finally { setBusy(''); }
  }
  return <section className="panel stack compact"><h2>Waveform and trim</h2>
    <Asset label="Waveform source" assets={assets.filter(asset => /\.(wav|mp3|flac|m4a|mp4|mov|webm|mkv)$/i.test(asset.name))} value={source}
      change={name => { choose(name); setMeasure(undefined); }} />
    {source && <audio ref={player} src={fileUrl(slug, 'source', source)} controls preload="metadata" aria-label="Source audio playback" />}
    <div className="field-pair">
      <Numeric label="Audio start" value={start} min={0} max={86400} step={.1} change={value => { setStart(value); setMeasure(undefined); }} />
      <Numeric label="Audio length (seconds)" value={seconds} min={.1} max={120} step={.1} change={value => { setSeconds(value); setMeasure(undefined); }} />
      <Numeric label="Audio gain" value={gain} min={0} max={2} step={.05} change={setGain} />
    </div>
    <div className="actions"><Button busy={busy === 'measure'} disabled={!source || !!busy} onClick={() => run(false)}>Measure waveform</Button>
      <Button disabled={!source} onClick={() => { if (player.current?.readyState) player.current.currentTime = start; }}>Seek to start</Button></div>
    {measure && <><Suspense fallback={<p role="status">Loading measured waveform…</p>}>
      <MeasuredWaveform start={measure.start} duration={measure.duration} peaks={measure.peaks}
        onTrim={(at, length) => { setStart(Number(at.toFixed(2))); setSeconds(Number(length.toFixed(2))); }}
        onSeek={at => { if (player.current?.readyState) player.current.currentTime = at; }} />
    </Suspense><p role="status" className="muted">{measure.duration.toFixed(2)} s decoded · peak {(measure.peak*100).toFixed(1)}%</p></>}
    <Field label="Trim output filename"><input value={name} onChange={event => setName(event.target.value)} /></Field>
    <div><Button variant="primary" busy={busy === 'trim'} disabled={!source || !!busy || !name} onClick={() => run(true)}>Render audio trim</Button></div>
  </section>;
}

function SpeechStudio({ slug, assets, operations, onQueued }: EditorProps & { operations?: Operations }) {
  const [operation, setOperation] = useState<'speech' | 'transcribe'>('transcribe');
  const [name, setName] = useState('captions.vtt');
  const [source, choose] = useState('');
  const [text, setText] = useState('');
  const [language, setLanguage] = useState('auto');
  const [busy, setBusy] = useState(false);
  const capability = operations?.[operation];
  async function submit() {
    setBusy(true);
    try { await api(projectPath(slug) + '/jobs', 'POST', { operation, output: name, source, text, language }); notify('Speech job queued'); onQueued(); }
    catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  return <section className="panel stack compact"><h2>Local speech and subtitles</h2>
    <Field label="Speech operation"><select value={operation} onChange={event => { const value = event.target.value as typeof operation; setOperation(value); setName(value === 'speech' ? 'narration.wav' : 'captions.vtt'); }}>
      <option value="transcribe">Transcribe with whisper.cpp</option><option value="speech">Narrate with Piper (if configured)</option></select></Field>
    {operation === 'speech' ? <Field label="Narration script"><textarea rows={5} maxLength={20000} value={text} onChange={event => setText(event.target.value)} /></Field>
      : <><Asset label="Transcription source" assets={assets} value={source} change={choose} /><Field label="Transcription language code"><input value={language} maxLength={4} onChange={event => setLanguage(event.target.value)} /></Field></>}
    <Field label="Speech output filename"><input value={name} onChange={event => setName(event.target.value)} /></Field>
    {capability && !capability.available && <p className="muted">Configure {capability.requires.join(', ')} to enable this operation.</p>}
    <div><Button busy={busy} disabled={!capability?.available || !name || (operation === 'speech' ? !text.trim() : !source)} onClick={submit}>Queue speech job</Button></div>
  </section>;
}

function CueEditor({ initial, slug, onQueued }: EditorProps & { initial: Cues }) {
  const draft = useDraft(initial, slug, 'cues', onQueued);
  const setCues = (cues: Cues['cues']) => draft.change({ ...draft.value, cues });
  return <div className="stack compact"><section className="panel stack compact"><h2>Procedural sound cues</h2>
    <div className="field-pair"><Numeric label="Cue sheet duration" min={.2} max={30} step={.1} value={draft.value.duration} change={duration => draft.change({ ...draft.value, duration })} />
      <Numeric label="Sound seed" min={0} max={2**31-1} value={draft.value.seed} change={seed => draft.change({ ...draft.value, seed })} /></div>
    {draft.value.cues.map((cue, index) => <section className="stack compact" key={index}>
      <Field label={'Sound cue ' + (index+1)}><select value={cue.kind} onChange={event => setCues(replace(draft.value.cues, index, { ...cue, kind: event.target.value }))}>
        {['click', 'pop', 'whoosh', 'impact', 'riser', 'ambience'].map(kind => <option key={kind}>{kind}</option>)}</select></Field>
      <div className="field-pair">{(['at', 'duration', 'gain', 'pan'] as const).map(key => <Numeric key={key}
        label={{ at: 'Cue offset', duration: 'Cue length', gain: 'Cue gain', pan: 'Stereo pan' }[key]}
        min={key === 'pan' ? -1 : key === 'duration' ? .01 : 0} max={{ at: 30, duration: 10, gain: 1, pan: 1 }[key]} step={.01}
        value={cue[key]} change={value => setCues(replace(draft.value.cues, index, { ...cue, [key]: value }))} />)}</div>
      <div><Button onClick={() => setCues(draft.value.cues.filter((_, i) => i !== index))}>Remove cue</Button></div>
    </section>)}
    <div><Button disabled={draft.value.cues.length >= 48} onClick={() => setCues([...draft.value.cues, { kind: 'pop', at: 0, duration: .2, gain: .65, pan: 0 }])}>Add cue</Button></div>
  </section><DocumentActions draft={draft} label="Render cue sheet" /></div>;
}

export function ObjectStudio() {
  const defaults = { pitch: 26, yaw: -34, zoom: 1, shade: .82, color: '#A991FA' };
  const [view, setView] = useState(defaults);
  return <EditorPanels>
    <div className="v9-object-stage" role="img" aria-label="3D cube preview"><div className="v9-cube" style={{
      color: view.color, transform: 'rotateX(' + view.pitch + 'deg) rotateY(' + view.yaw + 'deg) scale(' + view.zoom + ')',
    }}>{[0, 1, 2, 3, 4, 5].map(face => <div className={'v9-face face-' + face} key={face} style={{ filter: 'brightness(' + (view.shade + face * .055) + ')' }} />)}</div></div>
    <section className="panel stack compact"><h2>Cube and camera</h2>
      {(['pitch', 'yaw', 'zoom', 'shade'] as const).map(key => <Field key={key} label={{ pitch: 'Camera pitch', yaw: 'Camera rotation', zoom: 'Camera zoom', shade: 'Lighting' }[key]}>
        <input type="range" min={{ pitch: -85, yaw: -180, zoom: .4, shade: .4 }[key]} max={{ pitch: 85, yaw: 180, zoom: 1.65, shade: 1.1 }[key]}
          step={key === 'zoom' || key === 'shade' ? .01 : 1} value={view[key]} onChange={event => setView({ ...view, [key]: Number(event.target.value) })} /></Field>)}
      <Field label="Material color"><input type="color" value={view.color} onChange={event => setView({ ...view, color: event.target.value })} /></Field>
      <div><Button onClick={() => setView(defaults)}>Reset view</Button></div></section>
  </EditorPanels>;
}

type EditingStyle = { name: string; title: string; version: string; license: string; provenance: string; description: string; notes: string; enabled: boolean };

export function StyleManager({ slug }: { slug: string }) {
  const path = projectPath(slug);
  const guide = useResource<{ text: string }>(path + '/style');
  const history = useResource<{ at: number; text: string }[]>(path + '/style-revisions');
  const styles = useResource<EditingStyle[]>(path + '/editing-styles');
  const [draft, setDraft] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [remove, setRemove] = useState<EditingStyle>();
  async function write(work: () => Promise<unknown>, message: string) {
    setBusy(true);
    try { await work(); notify(message); }
    catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  return <section className="stack">
    <div className="panel stack compact"><h2>Project style guide</h2><Loading {...guide} retry={guide.refresh}>
      <Field label="STYLE.md"><textarea rows={7} maxLength={50000} value={draft ?? guide.data?.text ?? ''} onChange={event => setDraft(event.target.value)} /></Field>
      <div><Button busy={busy} disabled={draft === null} onClick={() => write(async () => {
        await api(path + '/style', 'PUT', { text: draft }); setDraft(null); guide.refresh(); history.refresh();
      }, 'Saved style guide')}>Save style guide</Button></div></Loading>
      {!!history.data?.length && <details><summary>Saved revisions</summary>{[...history.data].reverse().map((revision, index) => <div className="file-row" key={index}>
        <span className="grow">{new Date(revision.at * 1000).toLocaleString()}</span><Button onClick={() => setDraft(revision.text)}>Open as draft</Button></div>)}</details>}
    </div>
    <div className="panel stack compact"><h2>Editing style bundles</h2>
      <Field label="Import editing style ZIP"><input type="file" accept=".zip,application/zip" disabled={busy} onChange={event => {
        const file = event.target.files?.[0]; event.target.value = '';
        if (!file) return;
        const form = new FormData(); form.set('file', file);
        void write(async () => { await api(path + '/editing-styles', 'POST', form); styles.refresh(); }, 'Style imported for review');
      }} /></Field>
      <Loading {...styles} retry={styles.refresh}>
        {!styles.data?.length && <Empty title="No imported styles" detail="Add a reviewed style ZIP with metadata and plain-text guidance." />}
        {styles.data?.map(item => <article key={item.name} className="file-row"><div className="grow min-w-0"><h3>{item.title} · {item.version}</h3><p className="muted">{item.license} · {item.provenance}</p>
          <details><summary>Read style notes</summary><pre>{item.description + '\n' + item.notes}</pre></details></div>
          <Button disabled={busy} onClick={() => write(async () => { await api(path + '/editing-styles/' + item.name, 'PUT', { enabled: !item.enabled }); styles.refresh(); }, item.enabled ? 'Style disabled' : 'Style enabled')}>{item.enabled ? 'Disable' : 'Enable'}</Button>
          <Button disabled={busy} onClick={() => setRemove(item)}>Remove</Button></article>)}
      </Loading>
    </div>
    <Modal open={!!remove} onOpenChange={open => !open && setRemove(undefined)} title="Remove editing style?" description={remove?.title || ''}>
      <Button variant="danger" busy={busy} onClick={() => remove && write(async () => { await api(path + '/editing-styles/' + remove.name, 'DELETE'); styles.refresh(); setRemove(undefined); }, 'Style removed')}>Remove style</Button>
    </Modal>
  </section>;
}

export function LocalImage({ slug, operations, onQueued }: { slug: string; operations?: Operations; onQueued: () => void }) {
  const [text, setText] = useState('');
  const [aspect, setAspect] = useState('1:1');
  const [output, setOutput] = useState('local-image.png');
  const [busy, setBusy] = useState(false);
  const capability = operations?.['local-image'];
  async function generate() {
    setBusy(true);
    try { await api(projectPath(slug) + '/jobs', 'POST', { operation: 'local-image', text, aspect, output }); notify('Local image job queued'); onQueued(); }
    catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  return <section className="panel stack compact"><h2>Open-Higgsfield local image</h2>
    {capability && !capability.available && <p className="muted">Configure a reviewed local model and enable local inference to generate images.</p>}
    {capability?.available && <p className="muted">An active provider generation can continue on its own process after Studio cancels retrieval.</p>}
    <Field label="Image prompt"><textarea rows={4} maxLength={4000} value={text} onChange={event => setText(event.target.value)} /></Field>
    <Field label="Image aspect"><select value={aspect} onChange={event => setAspect(event.target.value)}><option>1:1</option><option>9:16</option><option>16:9</option></select></Field>
    <Field label="Image output filename"><input value={output} onChange={event => setOutput(event.target.value)} /></Field>
    <div><Button busy={busy} disabled={!capability?.available || !text.trim() || !output} onClick={generate}>Generate local image</Button></div>
  </section>;
}

export function DeliveryPanel({ slug, onQueued }: { slug: string; onQueued: () => void }) {
  const [name, setName] = useState('delivery.zip');
  const [busy, setBusy] = useState(false);
  async function bundle() {
    setBusy(true);
    try { await api(projectPath(slug) + '/jobs', 'POST', { operation: 'project-bundle', output: name }); notify('Delivery ZIP queued'); onQueued(); }
    catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  return <section className="panel stack compact"><h2>Editable delivery</h2>
    <Field label="Bundle filename"><input value={name} onChange={event => setName(event.target.value)} /></Field>
    <div><Button busy={busy} disabled={!name} onClick={bundle}>Package project</Button></div>
  </section>;
}
