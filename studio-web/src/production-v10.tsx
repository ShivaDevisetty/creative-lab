import { useEffect, useState, type ReactNode } from 'react';
import { api, notify, projectPath, titleCase, useQueue, useResource, type Media } from './data';
import { Button, Empty, ErrorState, Field, Loading } from './ui';
import { InferenceMetrics, type Metrics } from './ollama-metrics';

export interface Request {
  text: string; mode: string; purpose: string | null; title: string; audience: string; style: string; negative: string;
  caption: string; reference_notes: string; final_notes: string; footage: string[]; references: string[];
  reference_urls: string[]; overlay: string; soundtrack: string; rights: boolean; duration: number | null;
  width: number | null; height: number | null; preview_count: number | null; preview_start: number;
  planning_model?: string;
  preview_length: number | null; language: string; format: string; quality: string; local_model: string;
}
interface Candidate { id: string; name: string; reason: string; ready: boolean; remediation: string; score: number | null }
interface Stage { id: string; purpose: string; selected: string | null; options: Candidate[]; depends_on: string[]; override_error: string }
interface Plan { revision: number; purpose: string; output: string; duration: number | null; width: number | null; height: number | null;
  planner: string; count: number; assistance?: { model?: string; profile: 'recommendations' | 'planning'; warning?: string;
    proposal?: { summary: string }; metrics?: Metrics }; stages: Stage[]; blockers: string[]; advisories: string[]; assumptions: { audience: string; keep_audio: boolean } }
export interface Result {
  id: string; output: string; operation: string; status: string; progress?: number; error?: string; phase?: string; started?: number; finished?: number;
  revision: number; stale: boolean; final: boolean; slot?: number; title?: string; style_name?: string; engines: Record<string, string>;
  range?: [number, number]; lineage?: unknown; editable?: boolean;
}
interface Annotation { id: string; variant: string; time: number; text: string }
export interface Production {
  revision: number; draft: Request; plan: Plan | null; results: Result[]; annotations: Annotation[];
  history: { revision: number; draft: Request }[];
}
interface Reference {
  method: string; palette: string[]; style_markdown: string;
  warnings?: string[]; vision?: { file: string; at: number; model: string; text: string; metrics: Metrics }[];
  profiles: Record<string, { kind: string; shots: { start: number; end: number }[]; width?: number; height?: number;
    audio?: { peak: number; onsets: number[] }; palette?: string[] }>;
}
export const productionUrl = (slug: string) => projectPath(slug) + '/production-v10';

export function useProduction(slug: string) {
  const resource = useResource<Production>(productionUrl(slug));
  const refresh = resource.refresh;
  const revision = useQueue(state => state.jobs.filter(job => job.project === slug && job.spec.operation.endsWith('-v10'))
    .map(job => job.id + ':' + job.status).join('|'));
  useEffect(() => { if (revision) refresh(); }, [revision, refresh]);
  return resource;
}

export function useProductionAction() {
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  async function run(label: string, fn: () => Promise<void>) {
    setError('');
    setBusy(label);
    try { await fn(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'The production action failed.'); }
    finally { setBusy(''); }
  }
  return { busy, error, run };
}

function FileChoices({ label, choices, chosen, select }: { label: string; choices: Media[]; chosen: string[]; select: (values: string[]) => void }) {
  return <fieldset className="production-files"><legend>{label}</legend>
    {!choices.length && !chosen.length && <p className="muted">Import files in Asset Library.</p>}
    {[...new Set([...choices.map(choice => choice.name), ...chosen])].map(name => <label key={name} className="check-label">
      <input type="checkbox" checked={chosen.includes(name)} onChange={event => select(event.target.checked ? [...chosen, name] : chosen.filter(file => file !== name))} />
      <span>{name}{choices.some(choice => choice.name === name) ? '' : ' (missing)'}</span>
    </label>)}
  </fieldset>;
}

export function ProductionPlanner({ slug, assets, viewPreviews }: { slug: string; assets: Media[]; viewPreviews: () => void }) {
  const resource = useProduction(slug);
  return <Loading {...resource} retry={resource.refresh}>{resource.data &&
    <Planner key={slug + ':' + resource.data.revision} slug={slug} assets={assets} data={resource.data} refresh={resource.refresh} viewPreviews={viewPreviews} />}
  </Loading>;
}

function Planner({ slug, assets, data, refresh, viewPreviews }: {
  slug: string; assets: Media[]; data: Production; refresh: () => void; viewPreviews: () => void;
}) {
  const url = productionUrl(slug);
  const [draft, set] = useState(data.draft);
  const [valid, setValid] = useState(false);
  const [task, setTask] = useState(data.plan?.assistance?.profile || 'recommendations');
  const provider = useResource<{ models: { name: string; reviewed?: boolean; capabilities?: string[] }[] }>('/providers/ollama');
  const models = provider.data?.models.filter(model => model.reviewed && model.capabilities?.includes('completion')) || [];
  const action = useProductionAction();
  const dirty = JSON.stringify(draft) !== JSON.stringify(data.draft);
  const plan = data.plan;
  const modify = <K extends keyof Request>(key: K, value: Request[K]) => { set(previous => ({ ...previous, [key]: value })); setValid(false); };
  const recentReference = data.results.find(item => item.operation === 'reference-v10' && !item.stale);
  const profile = useResource<Reference>(recentReference?.status === 'done' ? url + '/reference/' + recentReference.id : null);
  const visual = assets.filter(asset => /\.(mp4|mov|mkv|webm|png|jpe?g|webp)$/i.test(asset.name));
  const audio = assets.filter(asset => /\.(mp4|mov|mkv|webm|wav|mp3|m4a|flac)$/i.test(asset.name));
  const refs = [...new Map([...visual, ...audio].map(asset => [asset.name, asset])).values()];
  const busy = Boolean(action.busy);
  async function save() {
    return await api<Production>(url + '/requirement', 'PUT', draft);
  }
  function analyze() {
    void action.run('analyze', async () => {
      const saved = await save();
      try { await api(url + '/analyze', 'POST', { revision: saved.revision, profile: task }); }
      finally { refresh(); }
    });
  }
  function runReference() {
    void action.run('reference', async () => {
      const saved = await save();
      try { await api(url + '/reference', 'POST', { revision: saved.revision }); notify('Reference analysis queued'); }
      finally { refresh(); }
    });
  }
  const stringInputs = ([
    ['Title or product name', 'title', 90], ['Audience', 'audience', 180], ['Caption or on-screen message', 'caption', 200],
    ['Language code', 'language', 3],
  ] as const).map(([label, key, max]) => <Field label={label} key={key}>
    <input value={draft[key]} maxLength={max === 3 ? 4 : max} onChange={event => modify(key, event.target.value)} />
  </Field>);
  const sizes = ([['Width', 'width', 64, 3840, 2], ['Height', 'height', 64, 3840, 2], ['Duration (s)', 'duration', 1, 120, .1],
    ['Preview count', 'preview_count', 1, 6, 1], ['Preview start (s)', 'preview_start', 0, 120, .1], ['Preview length (s)', 'preview_length', .5, 30, .1]] as const)
    .map(([label, key, min, max, step]) => <Field label={label} key={key}>
      <input type="number" value={draft[key] ?? ''} min={min} max={max} step={step} onChange={event =>
        modify(key, event.target.value === '' ? (key === 'preview_start' ? 0 : null) : event.target.valueAsNumber)} />
    </Field>);
  function assetField(label: string, key: 'overlay' | 'soundtrack', options: Media[]) {
    return <Field label={label}><select value={draft[key]} onChange={event => modify(key, event.target.value)}>
      <option value="">None</option>{draft[key] && !options.some(asset => asset.name === draft[key]) && <option>{draft[key]}</option>}
      {options.map(asset => <option key={asset.name}>{asset.name}</option>)}</select></Field>;
  }
  return <div className="stack">
    {action.error && <ErrorState message={action.error} />}
    <div className="production-layout">
      <section className="panel stack">
        <div className="section-heading"><h2>Requirement</h2><span className="muted">{dirty ? 'Unsaved changes' : data.revision ? 'Revision ' + data.revision : 'New requirement'}</span></div>
        <Field label="Master creative requirement"><textarea className="production-prompt" rows={10} maxLength={16000} value={draft.text}
          placeholder="Create four vertical reel previews from my footage, with a warm look and readable captions." onChange={event => modify('text', event.target.value)} /></Field>
        <div className="actions">
          <Button onClick={() => void action.run('save', async () => { await save(); refresh(); notify('Requirement saved'); })} disabled={!dirty || busy}>Save requirement</Button>
          <Button variant="primary" busy={action.busy === 'analyze'} disabled={busy || !draft.text.trim()} onClick={analyze}>{plan && !dirty ? 'Regenerate recommendations' : 'Analyze requirement'}</Button>
        </div>
        <details className="production-details">
          <summary>Media and reference inputs</summary>
          <FileChoices label="Source footage and images" choices={visual} chosen={draft.footage} select={values => modify('footage', values)} />
          <FileChoices label="Reference media" choices={refs} chosen={draft.references} select={values => modify('references', values)} />
          <div className="field-pair">{assetField('Overlay media', 'overlay', visual)}{assetField('Soundtrack', 'soundtrack', audio)}</div>
          <Field label="Authorized reference links"><textarea rows={2} value={draft.reference_urls.join('\n')} onChange={event =>
            modify('reference_urls', event.target.value.split('\n'))} onBlur={event => modify('reference_urls', event.target.value.split('\n').map(value => value.trim()).filter(Boolean))} /></Field>
          <label className="check-label"><input type="checkbox" checked={draft.rights} onChange={event => modify('rights', event.target.checked)} />
            I have rights to use the selected media and configured model.</label>
          <Button disabled={busy || !draft.rights || !(draft.references.length || draft.footage.length || draft.soundtrack)}
            busy={action.busy === 'reference'} onClick={runReference}>Analyze reference media</Button>
        </details>
        <details className="production-details">
          <summary>Constraints and output</summary>
          <div className="field-pair">
            <Field label="Deliverable"><select value={draft.purpose || ''} onChange={event => modify('purpose', event.target.value || null)}>
              <option value="">Infer from the request</option>{['video', 'advertisement', 'cartoon', 'logo', 'graphic', 'writing'].map(value => <option value={value} key={value}>{titleCase(value)}</option>)}
            </select></Field>
            <Field label="Production mode"><select value={draft.mode} onChange={event => modify('mode', event.target.value)}>
              {['hybrid', 'auto', 'manual', 'multi-style', 'combination'].map(value => <option value={value} key={value}>{titleCase(value)}</option>)}
            </select></Field>
            <Field label="Output format"><select value={draft.format} onChange={event => modify('format', event.target.value)}>
              {['auto', 'mp4', 'svg', 'png', 'txt', 'md'].map(value => <option value={value} key={value}>{value.toUpperCase()}</option>)}
            </select></Field>
            <Field label="Final quality"><select value={draft.quality} onChange={event => modify('quality', event.target.value)}>
              <option value="standard">Standard</option><option value="high">High</option>
            </select></Field>
            {stringInputs}{sizes}
            {(['planning_model', 'local_model'] as const).map(field => <Field key={field}
              label={field === 'planning_model' ? 'Planning model' : 'Writing model'}>
              <select value={draft[field] || ''} onChange={event => modify(field, event.target.value)}>
                <option value="">Use provider default</option>
                {draft[field] && !models.some(model => model.name === draft[field]) && <option value={draft[field]}>{draft[field]} (unavailable)</option>}
                {models.map(model => <option key={model.name} value={model.name}>{model.name}</option>)}
              </select>
            </Field>)}
            <Field label="Planning profile"><select value={task} onChange={event => setTask(event.target.value as typeof task)}>
              <option value="recommendations">Engine recommendations</option><option value="planning">Structured production planning</option>
            </select></Field>
          </div>
          {([['Style instructions', 'style'], ['Negative instructions', 'negative'], ['Reference instructions', 'reference_notes'],
            ['Final render requirements', 'final_notes']] as const).map(([label, key]) => <Field label={label} key={key}>
            <textarea rows={2} maxLength={1500} value={draft[key]} onChange={event => modify(key, event.target.value)} />
          </Field>)}
        </details>
        {data.history.length > 0 && <details className="production-details"><summary>Requirement history</summary>
          {data.history.slice().reverse().map(old => <details key={old.revision}><summary>Revision {old.revision}</summary><pre>{old.draft.text}</pre></details>)}
        </details>}
      </section>
      <section className="panel stack">
        <div className="section-heading"><h2>Creative engine selector</h2>{plan && <span className="muted">{plan.planner}</span>}</div>
        {!plan && <Empty title="No recommendations yet" detail="Analyze your exact request to see the interpreted deliverable and compatible engines." />}
        {dirty && plan && <p className="muted" role="status">Requirement changed. Reanalyze before rendering.</p>}
        {plan && <>
          <dl className="production-facts">
            <div><dt>Deliverable</dt><dd>{titleCase(plan.purpose)} · {plan.output.toUpperCase()}</dd></div>
            <div><dt>Audience</dt><dd>{plan.assumptions.audience}</dd></div>
            {plan.duration && <div><dt>Target</dt><dd>{plan.width} × {plan.height} · {plan.duration}s · {plan.count} previews</dd></div>}
          </dl>
          {plan.assistance?.proposal && <div className="production-stage stack compact">
            <h3>Model suggestion</h3><p>{plan.assistance.proposal.summary}</p>
            {plan.assistance.metrics && <InferenceMetrics data={plan.assistance.metrics} />}
          </div>}
          {plan.blockers.map(message => <ErrorState key={message} message={message} />)}
          {plan.advisories.map(message => <p className="muted" key={message}>{message}</p>)}
          {plan.stages.map(stage => <section className="production-stage stack compact" key={stage.id}>
            <Field label={stage.purpose}><select value={stage.selected || ''} disabled={busy || dirty || stage.options.every(option => !option.ready)}
              onChange={event => void action.run('override', async () => {
                await api(url + '/analyze', 'POST', { revision: data.revision, engines: { [stage.id]: event.target.value } });
                setValid(false);
                refresh();
              })}>
              {!stage.selected && <option value="">No available engine</option>}
              {stage.options.map(option => <option key={option.id} value={option.id} disabled={!option.ready}>
                {option.name}{option.ready ? '' : ' (unavailable)'}
              </option>)}
            </select></Field>
            <p className="muted">{stage.options.find(option => option.id === stage.selected)?.reason}</p>
            <details><summary>Engine evidence and dependencies</summary><ul className="production-evidence">
              {stage.options.map(option => <li key={option.id}><strong>{option.name}</strong> · {option.reason} {option.remediation}
                {option.ready && option.score != null && <span className="muted"> Heuristic rank {option.score}/100.</span>}</li>)}
            </ul>{stage.depends_on.length > 0 && <p className="muted">After {stage.depends_on.join(', ')}</p>}</details>
          </section>)}
          <div className="actions">
            <Button busy={action.busy === 'validate'} disabled={busy || dirty} onClick={() => void action.run('validate', async () => {
              await api(url + '/validate', 'POST', { revision: data.revision }); setValid(true); notify('Production plan validated');
            })}>Validate plan</Button>
            <Button variant="primary" busy={action.busy === 'previews'} disabled={busy || dirty || !valid || !!plan.blockers.length}
              onClick={() => void action.run('previews', async () => {
                await api(url + '/previews', 'POST', { revision: data.revision }); notify('Previews queued'); viewPreviews();
              })}>Generate previews</Button>
          </div>
        </>}
      </section>
    </div>
    {recentReference && <section className="panel stack">
      <div className="section-heading"><h2>Reference analysis</h2><span role="status">{titleCase(recentReference.status)}</span></div>
      {recentReference.error && <ErrorState message={recentReference.error} />}
      <Loading {...profile} retry={profile.refresh}>{profile.data && <ReferenceProfile key={recentReference.id} profile={profile.data}
        useStyle={text => action.run('style', async () => { await api(projectPath(slug) + '/style', 'PUT', { text }); notify('Project style guide updated'); })} />}</Loading>
    </section>}
  </div>;
}

function ReferenceProfile({ profile, useStyle }: { profile: Reference; useStyle: (text: string) => Promise<void> }) {
  const [guide, setGuide] = useState(profile.style_markdown);
  return <>
    <p className="muted">{profile.method}</p>
    <ul className="production-evidence">{Object.entries(profile.profiles).map(([name, report]) => <li key={name}>
      <strong>{name}</strong> · {report.shots.length} cut candidates{report.width ? ' · ' + report.width + ' × ' + report.height : ''}
      {report.audio ? ' · ' + report.audio.onsets.length + ' audio onsets' : ''}
      <details><summary>Measured timestamps</summary>{report.shots.map(shot => <p key={shot.start}>{shot.start.toFixed(2)}s to {shot.end.toFixed(2)}s</p>)}
        {report.audio && <p>Heuristic onsets: {report.audio.onsets.map(at => at.toFixed(2) + 's').join(', ') || 'none detected'}</p>}</details>
    </li>)}</ul>
    {!!profile.palette.length && <div className="actions">{profile.palette.map(color => <span key={color} className="production-color"><i style={{ background: color }} />{color}</span>)}</div>}
    {profile.warnings?.map(warning => <p className="muted" key={warning} role="status">{warning}</p>)}
    {!!profile.vision?.length && <section className="production-stage stack compact">
      <h3>Model observations</h3>
      <ul className="production-evidence">{profile.vision.map(row => <li key={row.file}>
        <strong>{row.file} · {row.at.toFixed(2)}s · {row.model}</strong>
        <p>{row.text}</p><InferenceMetrics data={row.metrics} />
      </li>)}</ul>
    </section>}
    <Field label="Editable reference style guide"><textarea value={guide} rows={7} onChange={event => setGuide(event.target.value)} /></Field>
    <div><Button onClick={() => void useStyle(guide)}>Use as project style guide</Button></div>
  </>;
}

export function ProductionEmpty({ children }: { children?: ReactNode }) {
  return <Empty title="No production previews" detail="Analyze and validate a request in the Production Planner, then generate previews.">{children}</Empty>;
}
