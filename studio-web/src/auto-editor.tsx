import { useEffect, useMemo, useState } from 'react';
import { api, fileUrl, notify, projectPath, useQueue, useResource, type Media } from './data';
import { Button, Empty, ErrorState, Field, Loading } from './ui';
import { useProductionAction } from './production-v10';
import { AssetPicker, FinishingJobs } from './v101-shared';
import { StyleStudio, type StyleSummary } from './auto-styles';

type Range = { start: number; end: number; reason: string };
type Captions = { mode: 'word' | 'phrase' | 'off'; max_words: number; font: string; size: number; color: string; highlight: string; outline: string; position: 'upper' | 'middle' | 'lower'; margin: number; uppercase: boolean };
type Settings = {
  language: string; pause_threshold: number; keep_pause: number; lead: number; tail: number; silence_db: number; require_silence: boolean;
  remove_retakes: boolean; remove_stutters: boolean; remove_fillers: boolean; width: number; height: number; fps: number;
  framing: 'fill' | 'fit'; rotate: 0 | 90 | 180 | 270; captions: Captions;
};
type Edit = { version: 1; source: string; analysis: string; requirement: string; settings: Settings; decisions: Record<string, boolean>; protected: Range[]; manual_cuts: Range[]; approved_revision: number | null;
  style: { slug: string; revision: number } | null; grade: { brightness: number; contrast: number; saturation: number } | null };
type Stored = { revision: number; edit: Edit };
type Suggestion = { id: string; kind: string; action: string; start: number; end: number; words: number[]; evidence: Record<string, unknown> };
type Plan = {
  plan: { keeps: [number, number][]; removed_words: number[]; clipped_words: string[]; source_seconds: number; output_seconds: number };
  suggestions: Suggestion[]; orientation: { display: [number, number]; orientation: string; rotation_metadata: number; autorotated: boolean };
  engine: { device: string; language: string; language_probability: number; model: string; timing: { transcribe_seconds: number } };
};
type Report = { words: { i: number; word: string; start: number; end: number }[] };
type Engines = { transcription: { ready: boolean; remediation: string | null; model: string; license: string | null; cuda_libraries: boolean }; ffmpeg: boolean };

const video = /\.(mp4|mov|mkv|webm)$/i;
const pacing = {
  natural: { label: 'Natural: keep breathing room', pause_threshold: .8, keep_pause: .35 },
  balanced: { label: 'Balanced: default talking-head pace', pause_threshold: .6, keep_pause: .25 },
  tight: { label: 'Tight: remove most dead air', pause_threshold: .5, keep_pause: .2 },
  fast: { label: 'Fast: social-media pace', pause_threshold: .35, keep_pause: .12 },
} as const;
const outputs = { '1080x1920': 'Vertical 1080×1920', '1920x1080': 'Landscape 1920×1080', '1080x1080': 'Square 1080×1080' } as const;
const seconds = (value: number) => value.toFixed(2) + 's';
const kinds: Record<string, string> = { retake: 'Retake', stutter: 'Repeated words', filler: 'Filler', unheard: 'Unheard word', pause: 'Long pause' };

function describe(row: Suggestion) {
  const e = row.evidence as Record<string, string | number | number[]>;
  if (row.kind === 'retake') return `Removes “${e.removed}” and keeps the later take “${e.kept}” (${e.rule}, similarity ${e.similarity}).`;
  if (row.kind === 'pause') return `Pause of ${Number(e.seconds).toFixed(2)}s, shortened when measured silence confirms it.`;
  return `Removes “${e.removed}” (${e.rule}).`;
}

export function AutoEditor({ slug, assets }: { slug: string; assets: Media[] }) {
  const url = projectPath(slug) + '/auto-editor';
  const stored = useResource<Stored>(url);
  const engines = useResource<Engines>('/auto-editor/engines');
  const [edit, setEdit] = useState<Edit>();
  const [revision, setRevision] = useState(0);
  const [dirty, setDirty] = useState(false);
  const [plan, setPlan] = useState<Plan>();
  const [planError, setPlanError] = useState('');
  const [protect, setProtect] = useState({ start: 0, end: 1 });
  const [analysisJob, setAnalysisJob] = useState('');
  const [feedback, setFeedback] = useState({ style: '', note: '' });
  const styles = useResource<StyleSummary[]>('/auto-styles');
  const action = useProductionAction();
  const jobs = useQueue(store => store.jobs);
  const names = assets.map(asset => asset.name).filter(name => video.test(name));

  useEffect(() => {  // initialize once; later saves return the authoritative revision directly
    if (stored.data && !edit) { setEdit(stored.data.edit); setRevision(stored.data.revision); }
  }, [stored.data, edit]);

  const report = useResource<Report>(edit?.analysis ? projectPath(slug) + '/files/exports/' + encodeURIComponent(edit.analysis) : null);

  useEffect(() => {
    if (!edit?.analysis || !edit.source) { setPlan(undefined); return; }
    const timer = window.setTimeout(() => {
      api<Plan>(url + '/plan', 'POST', { revision, edit })
        .then(result => { setPlan(result); setPlanError(''); })
        .catch(error => setPlanError((error as Error).message));
    }, 300);
    return () => window.clearTimeout(timer);
  }, [edit, revision, url]);

  const analysis = jobs.find(job => job.id === analysisJob);
  useEffect(() => {
    if (analysis?.status === 'done' && edit && edit.analysis !== analysis.output) {
      change({ analysis: analysis.output });
      notify('Analysis finished. Review the suggested edit.');
    }
  }, [analysis?.status]);

  const removed = useMemo(() => new Set(plan?.plan.removed_words), [plan]);
  if (!edit) return <Loading {...stored} retry={stored.refresh}><span /></Loading>;
  const s = edit.settings;
  const approved = edit.approved_revision === revision && !dirty;
  const engine = engines.data?.transcription;

  function change(update: Partial<Edit>) { setEdit(current => current && ({ ...current, ...update })); setDirty(true); }
  function settings(update: Partial<Settings>) { change({ settings: { ...s, ...update } }); }
  function captions(update: Partial<Captions>) { settings({ captions: { ...s.captions, ...update } }); }
  async function save(extra: Partial<Edit> = {}) {
    if (!edit) return;
    const result = await api<Stored>(url, 'PUT', { revision, edit: { ...edit, ...extra } });
    setEdit(result.edit); setRevision(result.revision); setDirty(false);
    return result;
  }
  const preset = edit.style ? 'style:' + edit.style.slug
    : Object.entries(pacing).find(([, value]) => value.pause_threshold === s.pause_threshold && value.keep_pause === s.keep_pause)?.[0] ?? 'custom';
  const applyStyle = (style: string) => action.run('style', async () => {
    const base = dirty ? await save() : { revision };
    const result = await api<Stored>(url + '/style', 'POST', { revision: base?.revision ?? revision, style });
    setEdit(result.edit); setRevision(result.revision); setDirty(false);
    notify('Style applied. Review the plan and approve it again.');
  });
  const learnInto = feedback.style || edit.style?.slug || '';
  const g = edit.grade;

  return <div className="stack">
    <section className="panel stack compact">
      <p><strong>Import → style → requirement → analyze → review → preview → approve → export</strong></p>
      <p className="muted">Source footage is never changed. Every automatic cut is a suggestion with transcript and timing evidence that you can switch off.</p>
      {engines.data && !engine?.ready && <ErrorState message={'Local transcription is not ready. ' + (engine?.remediation ?? '')} />}
      {engine?.ready && <p className="muted">Transcription: Faster Whisper, model {engine.model.replace('faster-whisper-', '')} ({engine.license} license), local only{engine.cuda_libraries ? ', NVIDIA GPU when free' : ', CPU'}.</p>}
      {action.error && <ErrorState message={action.error} />}
    </section>
    <div className="production-layout">
      <section className="panel stack compact" aria-labelledby="auto-setup">
        <h2 id="auto-setup">1. Footage, style and requirement</h2>
        <AssetPicker label="Raw footage" names={names} value={edit.source}
          change={source => change({ source, analysis: source === edit.source ? edit.analysis : '', decisions: {}, approved_revision: null,
            grade: source === edit.source ? edit.grade : null })} />
        {!names.length && <Empty title="No footage yet" detail="Import a video in Asset Library first." />}
        <Field label="Editing style"><select value={preset} onChange={event => {
          if (event.target.value.startsWith('style:')) { void applyStyle(event.target.value.slice(6)); return; }
          const chosen = pacing[event.target.value as keyof typeof pacing];
          if (chosen) change({ style: null, grade: null, settings: { ...s, pause_threshold: chosen.pause_threshold, keep_pause: chosen.keep_pause } });
        }}>
          <optgroup label="Pacing presets">
            {Object.entries(pacing).map(([id, value]) => <option key={id} value={id}>{value.label}</option>)}
            {preset === 'custom' && <option value="custom">Custom pacing</option>}
          </optgroup>
          {!!styles.data?.length && <optgroup label="Personal styles">
            {styles.data.map(row => <option key={row.slug} value={'style:' + row.slug}>{row.name} (revision {row.revision})</option>)}
          </optgroup>}
        </select></Field>
        {edit.style && <p className="muted">Personal style {edit.style.slug}, revision {edit.style.revision}.
          {g ? ` Colour grade measured for this footage: brightness ${g.brightness >= 0 ? '+' : ''}${g.brightness}, contrast ×${g.contrast}, saturation ×${g.saturation}.` : ''}
          {g && <> <Button variant="ghost" onClick={() => change({ grade: null })}>Remove colour grade</Button></>}
          {!g && edit.source && <> <Button variant="ghost" disabled={!!action.busy} onClick={() => void applyStyle(edit.style!.slug)}>Apply style to this footage</Button></>}</p>}
        <Field label="Creative requirement"><textarea rows={3} maxLength={4000} value={edit.requirement}
          placeholder="For example: tight vertical cut for Reels, keep the dramatic pause after the hook"
          onChange={event => change({ requirement: event.target.value })} /></Field>
        <p className="muted">The requirement is saved with the plan. Cuts come from measured rules, not from a language model.</p>
        <div className="field-pair">
          <Field label="Language"><select value={s.language} onChange={event => settings({ language: event.target.value })}>
            <option value="auto">Detect automatically</option>
            {['en', 'hi', 'te', 'ta', 'es', 'fr', 'de', 'pt', 'ja'].map(code => <option key={code} value={code}>{code}</option>)}
          </select></Field>
          <Field label="Output"><select value={`${s.width}x${s.height}`} onChange={event => {
            const [width, height] = event.target.value.split('x').map(Number);
            settings({ width, height });
          }}>{Object.entries(outputs).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></Field>
          <Field label="Framing"><select value={s.framing} onChange={event => settings({ framing: event.target.value as Settings['framing'] })}>
            <option value="fill">Fill and crop</option><option value="fit">Fit with bars</option></select></Field>
          <Field label="Extra rotation"><select value={s.rotate} onChange={event => settings({ rotate: Number(event.target.value) as Settings['rotate'] })}>
            {[0, 90, 180, 270].map(value => <option key={value} value={value}>{value ? value + '° clockwise' : 'None (metadata applied)'}</option>)}
          </select></Field>
        </div>
        <fieldset className="production-files"><legend>Detect</legend>
          {([['remove_retakes', 'Restarted sentences and repeated takes'], ['remove_stutters', 'Immediately repeated words'],
            ['remove_fillers', 'Filler words (um, uh)']] as const).map(([key, label]) =>
            <label key={key} className="check-label"><input type="checkbox" checked={s[key]} onChange={event => settings({ [key]: event.target.checked } as Partial<Settings>)} />{label}</label>)}
          <label className="check-label"><input type="checkbox" checked={s.require_silence}
            onChange={event => settings({ require_silence: event.target.checked })} />Only cut pauses that measure as silent</label>
        </fieldset>
        <div className="actions">
          <Button variant="primary" busy={action.busy === 'analyze'} disabled={!!action.busy || !edit.source || !engine?.ready}
            onClick={() => void action.run('analyze', async () => {
              await save();
              const job = await api<{ id: string }>(url + '/analyze', 'POST', { source: edit.source, settings: s });
              setAnalysisJob(job.id);
              notify('Analysis queued');
            })}>Analyze footage</Button>
          <Button disabled={!dirty || !!action.busy} onClick={() => void action.run('save', async () => { await save(); notify('Edit saved'); })}>Save edit</Button>
        </div>
        {analysis && analysis.status !== 'done' && <div className="stack compact"><p className="muted">{analysis.phase ?? analysis.status}</p>
          {analysis.status === 'running' && <progress aria-label="Analysis progress" max={1} value={analysis.progress ?? undefined} />}
          {analysis.error && <ErrorState message={analysis.error} />}</div>}
      </section>

      <section className="panel stack compact" aria-labelledby="auto-plan">
        <h2 id="auto-plan">2. Review the editing plan</h2>
        {!edit.analysis && <Empty title="No analysis yet" detail="Analyze the footage to get a transcript, pauses and retakes." />}
        {planError && <ErrorState message={planError} />}
        {plan && <>
          <p><strong>{seconds(plan.plan.source_seconds)} → {seconds(plan.plan.output_seconds)}</strong> · {plan.plan.keeps.length} segments ·
            {' '}{plan.plan.removed_words.length} words removed · source {plan.orientation.display.join('×')} {plan.orientation.orientation}
            {plan.orientation.autorotated ? ' (rotation metadata applied)' : ''}</p>
          <p className="muted">Transcribed on {plan.engine.device} in {plan.engine.timing.transcribe_seconds.toFixed(1)}s · language {plan.engine.language}
            {' '}({Math.round(plan.engine.language_probability * 100)}% confidence).</p>
          {plan.plan.clipped_words.length > 0 && <ErrorState message={'These words would be clipped: ' + plan.plan.clipped_words.join(', ')} />}
          <div className="field-pair">
            <Field label="Shorten pauses longer than (s)"><input type="number" min=".2" max="5" step=".05" value={s.pause_threshold}
              onChange={event => settings({ pause_threshold: Number(event.target.value) })} /></Field>
            <Field label="Pause left after a cut (s)"><input type="number" min="0" max="2" step=".05" value={s.keep_pause}
              onChange={event => settings({ keep_pause: Number(event.target.value) })} /></Field>
          </div>
          <h3>Suggested cuts</h3>
          <ul className="auto-suggestions">{plan.suggestions.map(row => <li key={row.id}>
            <label className="check-label"><input type="checkbox" checked={edit.decisions[row.id] ?? true}
              onChange={event => change({ decisions: { ...edit.decisions, [row.id]: event.target.checked } })} />
              <span><strong>{kinds[row.kind] ?? row.kind}</strong> {seconds(row.start)}–{seconds(row.end)}<br />
                <span className="muted">{describe(row)}</span></span></label></li>)}</ul>
          <h3>Transcript</h3>
          {report.data && <p className="auto-transcript">{report.data.words.map(word =>
            removed.has(word.i) ? <s key={word.i} title={'Removed ' + seconds(word.start)}>{word.word} </s>
              : <span key={word.i} title={seconds(word.start)}>{word.word} </span>)}</p>}
          <h3>Protected ranges</h3>
          <p className="muted">Pauses and silent footage inside a protected range are never cut.</p>
          {edit.protected.map((range, index) => <div key={index} className="actions">
            <span>{seconds(range.start)}–{seconds(range.end)}</span>
            <Button variant="ghost" onClick={() => change({ protected: edit.protected.filter((_, k) => k !== index) })}>Remove</Button></div>)}
          <div className="field-pair">
            <Field label="Protect from (s)"><input type="number" min="0" step=".1" value={protect.start}
              onChange={event => setProtect({ ...protect, start: Number(event.target.value) })} /></Field>
            <Field label="To (s)"><input type="number" min="0" step=".1" value={protect.end}
              onChange={event => setProtect({ ...protect, end: Number(event.target.value) })} /></Field>
            <div><Button disabled={protect.end <= protect.start}
              onClick={() => change({ protected: [...edit.protected, { ...protect, reason: 'Kept by editor' }] })}>Protect range</Button></div>
          </div>
        </>}
      </section>

      <section className="panel stack compact" aria-labelledby="auto-captions">
        <h2 id="auto-captions">3. Captions</h2>
        <div className="field-pair">
          <Field label="Caption mode"><select value={s.captions.mode} onChange={event => captions({ mode: event.target.value as Captions['mode'] })}>
            <option value="word">Word by word</option><option value="phrase">Phrase</option><option value="off">Off</option></select></Field>
          <Field label="Words per caption"><input type="number" min="1" max="8" value={s.captions.max_words}
            onChange={event => captions({ max_words: Number(event.target.value) })} /></Field>
          <Field label="Size (px)"><input type="number" min="24" max="200" value={s.captions.size}
            onChange={event => captions({ size: Number(event.target.value) })} /></Field>
          <Field label="Position"><select value={s.captions.position} onChange={event => captions({ position: event.target.value as Captions['position'] })}>
            <option value="lower">Lower</option><option value="middle">Middle</option><option value="upper">Upper</option></select></Field>
          <Field label="Text colour"><input type="color" value={s.captions.color} onChange={event => captions({ color: event.target.value.toUpperCase() })} /></Field>
          <Field label="Spoken word colour"><input type="color" value={s.captions.highlight} onChange={event => captions({ highlight: event.target.value.toUpperCase() })} /></Field>
        </div>
        <label className="check-label"><input type="checkbox" checked={s.captions.uppercase}
          onChange={event => captions({ uppercase: event.target.checked })} />Uppercase captions</label>
      </section>

      <section className="panel stack compact" aria-labelledby="auto-render">
        <h2 id="auto-render">4. Preview, approve and export</h2>
        {dirty && <p className="muted">Save the edit before previewing or approving it.</p>}
        <div className="actions">
          <Button disabled={!plan || dirty || !!action.busy} busy={action.busy === 'preview'} onClick={() => void action.run('preview', async () => {
            await api(url + '/render', 'POST', { revision, output: `auto-preview-r${revision}-${Date.now() % 100000}.mp4`, preview_seconds: 8 });
            notify('Preview render queued');
          })}>Render 8-second preview</Button>
          <Button disabled={!plan || dirty || !!action.busy} onClick={() => void action.run('timeline', async () => {
            await api(url + '/timeline', 'POST', { revision, edit });
            notify('Timeline sent to Video Editor. The previous timeline was archived.');
          })}>Open in Video Editor</Button>
        </div>
        <label className="check-label"><input type="checkbox" checked={approved} disabled={!plan || !!action.busy || !!plan?.plan.clipped_words.length}
          onChange={event => void action.run('approve', async () => {
            await save({ approved_revision: event.target.checked ? revision + 1 : null });
            notify(event.target.checked ? 'Edit plan approved' : 'Approval withdrawn');
          })} />I reviewed this plan and approve the final export</label>
        <div><Button variant="primary" disabled={!approved || !!action.busy} busy={action.busy === 'final'}
          onClick={() => void action.run('final', async () => {
            await api(url + '/render', 'POST', { revision, output: `auto-final-r${revision}-${Date.now() % 100000}.mp4` });
            notify('Final export queued');
          })}>Export final MP4</Button></div>
        {approved && !!styles.data?.length && <div className="stack compact">
          <div className="field-pair">
            <Field label="Save these approved settings to style"><select value={learnInto} onChange={event => setFeedback({ ...feedback, style: event.target.value })}>
              <option value="">Choose a style</option>
              {styles.data.map(row => <option key={row.slug} value={row.slug}>{row.name}</option>)}</select></Field>
            <Field label="What changed and why"><input value={feedback.note} maxLength={500} onChange={event => setFeedback({ ...feedback, note: event.target.value })} /></Field>
          </div>
          <div><Button disabled={!learnInto || !!action.busy} onClick={() => void action.run('feedback', async () => {
            const target = styles.data!.find(row => row.slug === learnInto)!;
            const result = await api<StyleSummary>(url + '/feedback', 'POST', { revision, style: learnInto, style_revision: target.revision, note: feedback.note });
            styles.refresh(); setFeedback({ style: '', note: '' });
            notify(`Saved to ${result.name}, revision ${result.revision}`);
          })}>Save feedback to style</Button></div>
        </div>}
        {edit.source && <details><summary>Original footage</summary>
          <video className="v101-media" src={fileUrl(slug, 'source', edit.source)} controls playsInline preload="metadata" aria-label="Original footage" /></details>}
      </section>
    </div>
    <StyleStudio slug={slug} names={names} styles={styles} />
    <FinishingJobs slug={slug} operations={['range-preview', 'timeline']} title="Preview and export jobs" />
  </div>;
}
