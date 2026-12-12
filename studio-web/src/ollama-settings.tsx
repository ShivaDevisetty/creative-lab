import { useState } from 'react';
import { api, notify, projectPath, useResource } from './data';
import { InferenceMetrics, type Metrics } from './ollama-metrics';
import { useProductionAction } from './production-v10';
import { Button, ErrorState, Field, Loading } from './ui';

const endpoint = '/providers/ollama';
const tasks = {
  recommendations: 'Engine recommendations', planning: 'Structured production planning',
  scriptwriting: 'Scriptwriting', brainstorming: 'Creative brainstorming',
  reference: 'Reference analysis', refinement: 'Writing refinement', humanize: 'Remove AI writing patterns',
} as const;
type Task = keyof typeof tasks;
export type WritingTask = 'scriptwriting' | 'brainstorming' | 'refinement' | 'humanize';
type Finding = { pattern: string; name: string; excerpt: string; advice: string };
type Role = 'planning' | 'writing' | 'vision';
type Kind = 'connection' | 'text' | 'image';
interface Tuning { context: number; tokens: number; temperature: number; top_p: number; top_k: number }
interface Config {
  planning_model: string; writing_model: string; vision_model: string;
  mode: 'automatic' | 'recommended' | 'manual'; profiles: Partial<Record<Task, Tuning>>;
  thinking: boolean; timeout_seconds: number; keep_alive_seconds: number; auto_unload: boolean; cpu_fallback: boolean;
}
interface LocalModel { name: string; reviewed?: boolean; capabilities?: string[]; quantization?: string; license: string; bytes?: number }
interface Provider { models: LocalModel[]; online: boolean; cloud_disabled?: boolean; inference: boolean; detail: string }
interface GPU { free_mib: number; total_mib: number }
interface Status {
  settings: Config; defaults: Config; profiles: Record<Task, Tuning>; provider: Provider; gpu: GPU | null; opted_in: boolean;
  registry: { name: string; quantization: string; license: string; license_url: string; capabilities: string[]; digest: string }[];
}
type Reply = { model?: string; text?: string; metrics?: Metrics; connection?: Provider; gpu?: GPU | null };
type Change = { kind: string; severity: 'block' | 'review'; detail?: string; source?: string; revised?: string; fact?: string };
type Comparison = { safe: boolean; changes: Change[]; pairs: { source: string | null; revised: string | null; similarity: number | null }[];
  protected: number; kept: number; note: string };
export type WritingResult = { model: string | null; text: string; metrics: Metrics | null; before?: Finding[]; after?: Finding[]; added?: string[];
  dropped_numbers?: string[]; source?: string; comparison?: Comparison; unchanged?: boolean };

const changeLabel: Record<string, string> = { removed: 'Fact removed', added: 'Added', negation: 'Negation', certainty: 'Certainty',
  dropped: 'Sentence dropped', new: 'New sentence' };

function FactCheck({ value }: { value: Comparison }) {
  return <section className="stack compact" aria-label="Before and after check">
    {value.safe ? <p role="status">No blocking changes found: {value.kept} of {value.protected} protected facts kept. {value.note}</p>
      : <ErrorState message={`Not safe to use as is: ${value.changes.filter(c => c.severity === 'block').length} blocking change(s). ${value.note}`} />}
    {value.changes.length > 0 && <ul aria-label="Flagged changes">{value.changes.map((c, k) => <li key={k}>
      <strong>{c.severity === 'block' ? 'Blocks use' : 'Check'} · {changeLabel[c.kind] ?? c.kind}</strong>{c.fact ? ` (${c.fact})` : ''}: {c.detail}
      {c.source && <> Before: “{c.source}”</>}{c.revised && <> After: “{c.revised}”</>}</li>)}</ul>}
    <table><thead><tr><th>Your text</th><th>Draft</th></tr></thead>
      <tbody>{value.pairs.map((row, k) => <tr key={k}><td>{row.source ?? <em>(nothing)</em>}</td><td>{row.revised ?? <em>(no matching sentence)</em>}</td></tr>)}</tbody></table>
  </section>;
}

const settingLabels = [
  ['context', 'Context window', 2048, 16384, 512], ['tokens', 'Maximum generated tokens', 32, 8192, 1],
  ['temperature', 'Temperature', 0, 1.5, .01], ['top_p', 'Top-P', .01, 1, .01], ['top_k', 'Top-K', 1, 100, 1],
] as const;

export function OllamaSettings() {
  const status = useResource<Status>(endpoint + '/configuration');
  return <Loading {...status} retry={status.refresh}>{status.data && <Advanced initial={status.data} />}</Loading>;
}

function Advanced({ initial }: { initial: Status }) {
  const [saved, setSaved] = useState(initial.settings);
  const [draft, setDraft] = useState(initial.settings);
  const [provider, setProvider] = useState(initial.provider);
  const [gpu, setGpu] = useState(initial.gpu);
  const [task, setTask] = useState<Task>('recommendations');
  const [role, setRole] = useState<Role>('planning');
  const [result, setResult] = useState<Reply>();
  const action = useProductionAction();
  const settingsChanged = JSON.stringify(saved) !== JSON.stringify(draft);
  const preset = initial.profiles[task];
  const values = draft.mode === 'manual' ? draft.profiles[task] || preset : preset;
  const textModel = task === 'reference' ? draft.vision_model
    : ['recommendations', 'planning'].includes(task) ? draft.planning_model : draft.writing_model;
  const thinkingSupported = initial.registry.find(model => model.name === textModel)?.capabilities.includes('thinking');
  const busy = !!action.busy;

  function update<Key extends keyof Config>(key: Key, value: Config[Key]) {
    setDraft(current => ({ ...current, [key]: value }));
  }

  function check(kind: Kind) {
    void action.run(kind, async () => {
      setResult(undefined);
      const reply = await api<Reply>(endpoint + '/test', 'POST', { kind, role });
      if (reply.connection) setProvider(reply.connection);
      if (reply.gpu !== undefined) setGpu(reply.gpu);
      setResult(reply);
    });
  }

  return <div className="stack">
    <section className="stack compact">
      <div className="section-heading"><h3>Runtime and model defaults</h3>
        <span className="muted" role="status">{provider.inference ? 'Local inference ready' : 'Discovery only'}</span></div>
      <p className="muted">{provider.online ? 'Ollama online' : 'Ollama unavailable'} · {provider.cloud_disabled ? 'Cloud disabled'
        : 'Cloud setting unverified'}{gpu && ' · ' + gpu.free_mib + ' of ' + gpu.total_mib + ' MiB VRAM free'}</p>
      {!initial.opted_in && <p className="muted">Start Studio with <code>STUDIO_LOCAL_INFERENCE=1</code> to enable model requests.</p>}
      <div className="field-pair">{(['planning', 'writing', 'vision'] as const).map(key => {
        const field = (key + '_model') as 'planning_model' | 'writing_model' | 'vision_model';
        const eligible = provider.models.filter(item => item.reviewed && item.capabilities?.includes(key === 'vision' ? 'vision' : 'completion'));
        return <Field label={'Default ' + key + ' model'} key={key}>
          <select value={draft[field]} onChange={event => update(field, event.target.value)}>
            {!eligible.some(item => item.name === draft[field]) && <option value={draft[field]}>{draft[field]} (unavailable)</option>}
            {eligible.map(item => <option value={item.name} key={item.name}>{item.name}{item.quantization ? ' · ' + item.quantization : ''}</option>)}
          </select>
        </Field>;
      })}</div>
    </section>

    <section className="production-stage stack compact">
      <h3>Inference profiles</h3>
      <div className="field-pair">
        <Field label="Configuration mode"><select value={draft.mode} onChange={event => update('mode', event.target.value as Config['mode'])}>
          <option value="automatic">Automatic · adapt to available VRAM</option><option value="recommended">Recommended profiles</option>
          <option value="manual">Manual per task</option>
        </select></Field>
        <Field label="Task profile"><select value={task} onChange={event => setTask(event.target.value as Task)}>
          {Object.entries(tasks).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select></Field>
        {settingLabels.map(([key, label, min, max, step]) => <Field label={label} key={key}>
          <input type="number" min={min} max={max} step={step} value={values[key]} disabled={draft.mode !== 'manual'} onChange={event => {
            if (Number.isFinite(event.currentTarget.valueAsNumber)) {
              update('profiles', { ...draft.profiles, [task]: { ...values, [key]: event.currentTarget.valueAsNumber } });
            }
          }} />
        </Field>)}
      </div>
      <label className="check-label"><input type="checkbox" checked={draft.thinking} disabled={!thinkingSupported}
        onChange={event => update('thinking', event.target.checked)} />Enable thinking on supported models</label>
      <p className="muted">Thinking uses part of the generation budget. Studio shows the final answer and measured usage.</p>
    </section>

    <section className="production-stage stack compact">
      <h3>Runtime limits</h3>
      <div className="field-pair">
        <Field label="Inference timeout (seconds)"><input type="number" min={5} max={180} value={draft.timeout_seconds} onChange={event => {
          if (Number.isFinite(event.currentTarget.valueAsNumber)) update('timeout_seconds', event.currentTarget.valueAsNumber);
        }} /></Field>
        <Field label="Model keep-alive (seconds)"><input type="number" min={0} max={300} value={draft.keep_alive_seconds}
          disabled={draft.auto_unload} onChange={event => {
            if (Number.isFinite(event.currentTarget.valueAsNumber)) update('keep_alive_seconds', event.currentTarget.valueAsNumber);
          }} /></Field>
      </div>
      <label className="check-label"><input type="checkbox" checked={draft.auto_unload}
        onChange={event => update('auto_unload', event.target.checked)} />Unload Studio models after inference</label>
      <label className="check-label"><input type="checkbox" checked={draft.cpu_fallback}
        onChange={event => update('cpu_fallback', event.target.checked)} />Allow CPU fallback when GPU memory is unavailable</label>
      <div className="actions">
        <Button variant="primary" disabled={!settingsChanged || busy} busy={action.busy === 'save'} onClick={() => void action.run('save', async () => {
          const next = await api<Config>(endpoint + '/configuration', 'PUT', draft);
          setSaved(next); setDraft(next); notify('Ollama preferences saved');
        })}>Save preferences</Button>
        <Button disabled={busy} onClick={() => setDraft(initial.defaults)}>Restore recommended defaults</Button>
      </div>
    </section>

    <section className="production-stage stack compact">
      <h3>Model tests</h3>
      <p className="muted">Tests use saved settings. The image test uses a synthetic blue image generated by Studio.</p>
      <Field label="Text test model role"><select value={role} onChange={event => setRole(event.target.value as Role)}>
        <option value="planning">Planning</option><option value="writing">Writing</option><option value="vision">Vision model text</option>
      </select></Field>
      <div className="actions">
        <Button disabled={busy} busy={action.busy === 'connection'} onClick={() => check('connection')}>Test model connection</Button>
        <Button disabled={busy || settingsChanged || !provider.inference} busy={action.busy === 'text'} onClick={() => check('text')}>Test text inference</Button>
        <Button disabled={busy || settingsChanged || !provider.inference} busy={action.busy === 'image'} onClick={() => check('image')}>Test image inference</Button>
      </div>
      {action.error && <ErrorState message={action.error} />}
      {result && <div className="stack compact" role="status">
        <strong>{result.connection?.detail || 'Completed with ' + result.model}</strong>
        {result.text && <p>{result.text}</p>}{result.metrics && <InferenceMetrics data={result.metrics} />}
      </div>}
    </section>
  </div>;
}

export function OllamaModelRegistry() {
  const config = useResource<Status>(endpoint + '/configuration');
  return <Loading {...config} retry={config.refresh}>{config.data && <section className="panel stack compact">
    <h2>Reviewed local model registry</h2>
    <ul className="production-evidence">{config.data.registry.map(model => {
      const installed = config.data?.provider.models.find(item => item.name === model.name && item.reviewed);
      return <li key={model.name}><strong>{model.name}</strong> · {model.quantization} · {installed ? 'Exact digest installed' : 'Reviewed build unavailable'}
        <p className="muted">{model.capabilities.join(', ')} · <a href={model.license_url} target="_blank" rel="noreferrer">{model.license}</a></p>
        <details><summary>Reviewed digest</summary><code className="break-all">{model.digest}</code></details>
      </li>;
    })}</ul>
  </section>}</Loading>;
}

export function WritingAssist({ slug, prompt = '', onUse }: { slug: string; prompt?: string; onUse?: (text: string) => void }) {
  const [task, setTask] = useState<WritingTask>('refinement');
  const [text, setText] = useState(prompt);
  const [reply, setReply] = useState<WritingResult>();
  const action = useProductionAction();
  return <section className="panel stack compact">
    <h2>Local writing</h2>
    <Field label="Writing task"><select value={task} onChange={event => setTask(event.target.value as WritingTask)}>
      {(['scriptwriting', 'brainstorming', 'refinement', 'humanize'] as const).map(id => <option value={id} key={id}>{tasks[id]}</option>)}
    </select></Field>
    <Field label="Writing input"><textarea rows={5} maxLength={12000} value={text} onChange={event => setText(event.target.value)} /></Field>
    <div><Button variant="primary" busy={!!action.busy} disabled={!text.trim() || !!action.busy} onClick={() => void action.run('writing', async () => {
      setReply(undefined);
      setReply(await api<WritingResult>(projectPath(slug) + '/creative-text', 'POST', { task, text }));
    })}>Generate local draft</Button></div>
    {action.error && <ErrorState message={action.error} />}
    {task === 'humanize' && <p className="muted">Finds patterns such as staged contrasts, inflated words, chatbot leftovers and dash overuse, then rewrites locally. The draft is checked against your text: removed or changed numbers, names, links, commands, citations and sources, added claims, and flipped negation or certainty block its use; reworded sentences are listed for you to check. This is for clearer writing, not for hiding authorship.</p>}
    {reply?.before && <details><summary>{reply.before.length} pattern{reply.before.length === 1 ? '' : 's'} found in your text, {reply.after?.length ?? 0} left in the draft</summary>
      <ul>{reply.before.map((row, k) => <li key={k}><strong>{row.name}</strong>: “{row.excerpt}”. {row.advice}</li>)}</ul>
      {reply.source && <p className="muted">{reply.source}</p>}</details>}
    {reply?.unchanged && <p role="status">No AI writing patterns found, so the text was not sent to the model.</p>}
    {reply && !reply.unchanged && reply.model && reply.text.trim() === text.trim() && <p role="status">The model returned your text unchanged. Try again or edit it yourself.</p>}
    {reply?.comparison && !reply.unchanged ? <FactCheck value={reply.comparison} /> : <>
      {!!reply?.added?.length && <ErrorState message={'Not safe to use: the draft adds ' + reply.added.join(', ') + ' that your text does not contain.'} />}
      {!!reply?.dropped_numbers?.length && <p className="muted">Numbers no longer in the draft: {reply.dropped_numbers.join(', ')}. Check that the facts still hold.</p>}</>}
    {reply && <><Field label={reply.model ? 'Draft from ' + reply.model : 'Text'}><textarea value={reply.text} readOnly rows={7} /></Field>
      {reply.metrics && <InferenceMetrics data={reply.metrics} />}
      <div className="actions"><Button onClick={() => void action.run('copy', async () => {
        await navigator.clipboard.writeText(reply.text); notify('Draft copied');
      })}>Copy draft</Button>{onUse && <Button disabled={reply.text.length > 16000 || !!reply.added?.length || reply.comparison?.safe === false} onClick={() => onUse(reply.text)}>Use draft in prompt</Button>}</div>
      {onUse && reply.text.length > 16000 && <p className="muted">This draft exceeds the 16,000-character prompt limit. Copy it to edit before reuse.</p>}
    </>}
  </section>;
}

export function InferenceHistory({ slug }: { slug?: string }) {
  const data = useResource<{ id: number; created: number; model: string; task: Task; project?: string; status: string; metrics: Metrics }[]>(endpoint + '/history');
  const rows = data.data?.filter(row => !slug || row.project === slug) ?? [];
  return <Loading {...data} retry={data.refresh}><section className="panel stack compact">
    <div className="section-heading"><h2>Local inference history</h2><Button onClick={data.refresh} busy={data.refreshing}>Refresh history</Button></div>
    {rows.length ? <ul className="production-evidence">{rows.map(row => <li key={row.id}>
      <strong>{tasks[row.task] || row.task}</strong> · {row.model} · {row.status} · {new Date(row.created * 1000).toLocaleString()}
      <InferenceMetrics data={row.metrics} />
    </li>)}</ul> : <p className="muted">Completed requests and inference errors appear here.</p>}
  </section></Loading>;
}
