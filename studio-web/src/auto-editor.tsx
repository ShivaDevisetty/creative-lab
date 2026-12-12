import { useEffect, useMemo, useState } from 'react';
import { api, fileUrl, notify, projectPath, useQueue, useResource, type Media } from './data';
import { Button, Empty, ErrorState, Field, Loading } from './ui';
import { useProductionAction } from './production-v10';
import { AssetPicker, FinishingJobs } from './v101-shared';
import { StyleStudio, type StyleSummary } from './auto-styles';
import { Broll, Graphics, ProposalCard, Snapshots, Tracking, type Proposal } from './auto-assist';

type Range = { start: number; end: number; reason: string };
type Captions = { mode: 'word' | 'phrase' | 'off'; max_words: number; font: string; size: number; color: string; highlight: string; outline: string; position: 'upper' | 'middle' | 'lower'; margin: number; uppercase: boolean };
type Settings = {
  language: string; pause_threshold: number; keep_pause: number; lead: number; tail: number; silence_db: number; require_silence: boolean;
  remove_retakes: boolean; remove_stutters: boolean; remove_fillers: boolean; width: number; height: number; fps: number;
  framing: 'fill' | 'fit'; rotate: 0 | 90 | 180 | 270; captions: Captions;
};
type Motion = { emphasis: number[]; zoom: boolean; zoom_scale: number; anchor_x: number; anchor_y: number; min_gap: number; cards: boolean; heading: string; heading_seconds: number; sfx: boolean; master: boolean; anchor: 'auto' | 'manual';
  reframe: 'follow' | 'centre' | 'manual'; frame_x: number; frame_y: number; subject_x: number | null; subject_y: number | null;
  graphics?: { component: Record<string, unknown> & { kind: string }; first: number; seconds: number; box?: number[] | null; behind?: boolean }[];
  music: string; music_db: number; duck: 'off' | 'light' | 'medium' | 'strong'; clean_voice: boolean; effects_db: number; lufs: number; true_peak: number; stems: boolean; beat_sync: boolean; beat_min: number };
type MotionEvent = { start?: number; at?: number; reason: string };
export type Camera = { mode: 'follow' | 'centre' | 'manual'; point?: [number, number]; presenter?: { sightings: number; samples: number; share: number; median: [number, number] | null } | null;
  tracks?: number; camera_cuts?: number; bridged?: number; multiple_faces?: number; keyframes?: number; detection_jitter?: number; camera_jitter?: number; chosen_by?: string };
type MotionPlan = { zooms: MotionEvent[]; cards: MotionEvent[]; sounds: (MotionEvent & { kind: string })[]; broll: MotionEvent[]; graphics?: MotionEvent[]; heading: (MotionEvent & { unsupported_words: string[] }) | null; files: { name: string }[]; missing: { name: string }[]; warnings: string[]; camera?: Camera };
export type Edit = { version: 1; source: string; analysis: string; requirement: string; settings: Settings; decisions: Record<string, boolean>; protected: Range[]; manual_cuts: Range[]; approved_revision: number | null;
  style: { slug: string; revision: number } | null; grade: { brightness: number; contrast: number; saturation: number } | null; motion: Motion;
  tracking: string; matte?: string; broll: { file: string; first: number; last: number; reason: string; fit: 'cover' | 'contain'; layout?: 'full' | 'split'; transition?: 'cut' | 'slide' }[]; requests: { at: number; instruction: string; applied: string[]; region?: number[] | null }[] };
type Stored = { revision: number; edit: Edit };
type Suggestion = { id: string; kind: string; action: string; start: number; end: number; words: number[]; evidence: Record<string, unknown> };
type Plan = {
  plan: { keeps: [number, number][]; removed_words: number[]; clipped_words: string[]; source_seconds: number; output_seconds: number; motion: MotionPlan;
    beat?: { bpm: number; confidence: number; minimum: number; cuts: number; aligned: number; effects?: number; note: string } };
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
const count = (value: number, noun: string) => `${value} ${noun}${value === 1 ? '' : 's'}`;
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
  const [motionJob, setMotionJob] = useState('');
  const [hookNote, setHookNote] = useState('');
  const [proposal, setProposal] = useState<{ title: string; proposal: Proposal }>();
  const [emphasisNote, setEmphasisNote] = useState('');
  const styles = useResource<StyleSummary[]>('/auto-styles');
  const action = useProductionAction();
  const jobs = useQueue(store => store.jobs);
  const names = assets.map(asset => asset.name).filter(name => video.test(name));
  const sounds = assets.map(asset => asset.name).filter(name => /\.(wav|mp3|m4a|aac|flac|ogg)$/i.test(name) && !name.startsWith('sfx-'));

  useEffect(() => {  // initialize once; later saves return the authoritative revision directly
    if (stored.data && !edit) { setEdit(stored.data.edit); setRevision(stored.data.revision); }
  }, [stored.data, edit]);

  const motionStatus = jobs.find(job => job.id === motionJob)?.status;  // re-plan when rendered graphics appear
  const report = useResource<Report>(edit?.analysis ? projectPath(slug) + '/files/exports/' + encodeURIComponent(edit.analysis) : null);

  useEffect(() => {
    if (!edit?.analysis || !edit.source) { setPlan(undefined); return; }
    const timer = window.setTimeout(() => {
      api<Plan>(url + '/plan', 'POST', { revision, edit })
        .then(result => { setPlan(result); setPlanError(''); })
        .catch(error => setPlanError((error as Error).message));
    }, 300);
    return () => window.clearTimeout(timer);
  }, [edit, revision, url, motionStatus]);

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
  function motion(update: Partial<Motion>) { change({ motion: { ...edit!.motion, ...update } }); }
  async function hook(model: boolean) {
    const base = dirty ? await save() : { revision };
    const result = await api<{ hook: string; source: string; unsupported_words: string[] }>(url + '/hook', 'POST', { revision: base?.revision ?? revision, model });
    if (result.unsupported_words.length) { setHookNote(`Rejected “${result.hook}”: it adds words the speaker did not say (${result.unsupported_words.join(', ')}).`); return; }
    motion({ heading: result.hook.slice(0, 80) });
    setHookNote(`Suggested from the ${result.source}; every word is in the transcript.`);
  }
  async function saved() { return dirty ? (await save())?.revision ?? revision : revision; }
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
    {proposal && <ProposalCard title={proposal.title} proposal={proposal.proposal} dismiss={() => setProposal(undefined)}
      update={next => setProposal({ ...proposal, proposal: next })}
      apply={() => { setEdit(proposal.proposal.edit); setDirty(true); setProposal(undefined); notify('Proposal applied. Review it, then save and approve the edit.'); }} />}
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
        <div><Button disabled={!plan || !edit.requirement.trim() || !!action.busy} busy={action.busy === 'direct'} onClick={() => void action.run('direct', async () => {
          const result = await api<Proposal>(url + '/direct', 'POST', { revision: await saved() });
          setProposal({ title: 'Editing decisions from the requirement', proposal: result });
        })}>Interpret requirement with local model</Button></div>
        <p className="muted">Clear wording (pace, caption style and colour, times such as “remove 0:05 to 0:08”) is read by rules; the local writing model finds the sentences, subjects and effects you describe. Every step is resolved against the transcript, timestamps and your B-roll before you review it, and each part of the requirement is shown as applied, rejected or not interpreted. Times refer to the original footage unless you say “in the edit”.</p>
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
              : <button type="button" key={word.i} className="auto-word" aria-pressed={edit.motion.emphasis.includes(word.i)} title={seconds(word.start) + ' · emphasize for motion'}
                onClick={() => motion({ emphasis: edit.motion.emphasis.includes(word.i) ? edit.motion.emphasis.filter(i => i !== word.i) : [...edit.motion.emphasis, word.i].slice(-40) })}>{word.word}</button>)}</p>}
          <p className="muted">Select words to emphasize them with zooms, keyword cards and sound cues.</p>
          <div><Button variant="ghost" disabled={!!action.busy} onClick={() => void action.run('emphasis', async () => {
            const result = await api<{ words: { i: number; word: string; evidence: string }[]; loudness: boolean }>(url + '/emphasis', 'POST', { revision: await saved() });
            motion({ emphasis: result.words.map(row => row.i) });
            setEmphasisNote(result.words.map(row => `${row.word} (${row.evidence})`).join(' · ') + (result.loudness ? '' : ' · Analyze again to add per-word loudness.'));
          })}>Choose emphasis automatically</Button></div>
          {emphasisNote && <p className="muted">{emphasisNote}</p>}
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

      <section className="panel stack compact" aria-labelledby="auto-motion">
        <h2 id="auto-motion">4. Motion and sound</h2>
        <Field label="Opening heading"><input value={edit.motion.heading} maxLength={80} onChange={event => motion({ heading: event.target.value })} /></Field>
        <div className="actions">
          <Button disabled={!plan || !!action.busy} onClick={() => void action.run('hook', () => hook(false))}>Use opening sentence</Button>
          <Button disabled={!plan || !!action.busy} busy={action.busy === 'hook-model'} onClick={() => void action.run('hook-model', () => hook(true))}>Suggest with local model</Button>
        </div>
        {hookNote && <p className="muted">{hookNote}</p>}
        {plan?.plan.motion.heading?.unsupported_words.length ? <p className="muted">Heading words not in the transcript: {plan.plan.motion.heading.unsupported_words.join(', ')}. Check that you can support them.</p> : null}
        <fieldset className="production-files"><legend>Effects on emphasized words</legend>
          {([['zoom', 'Keyword zooms'], ['cards', 'Animated keyword cards'], ['sfx', 'Sound cues on zooms, cards and heading'], ['master', 'Master loudness to the target below']] as const).map(([key, label]) =>
            <label key={key} className="check-label"><input type="checkbox" checked={edit.motion[key]} onChange={event => motion({ [key]: event.target.checked } as Partial<Motion>)} />{label}</label>)}
        </fieldset>
        <div className="field-pair">
          <Field label="Zoom amount (×)"><input type="number" min="1.02" max="1.3" step=".02" value={edit.motion.zoom_scale} onChange={event => motion({ zoom_scale: Number(event.target.value) })} /></Field>
          <Field label="Seconds between zooms"><input type="number" min="1" max="30" step=".5" value={edit.motion.min_gap} onChange={event => motion({ min_gap: Number(event.target.value) })} /></Field>
          <Field label="Subject across (%)"><input type="number" min="0" max="100" value={Math.round(edit.motion.anchor_x * 100)} onChange={event => motion({ anchor_x: Number(event.target.value) / 100 })} /></Field>
          <Field label="Subject down (%)"><input type="number" min="0" max="100" value={Math.round(edit.motion.anchor_y * 100)} onChange={event => motion({ anchor_y: Number(event.target.value) / 100 })} /></Field>
        </div>
        <fieldset className="production-files"><legend>Sound mix</legend>
          <div className="field-pair">
            <AssetPicker label="Music bed (project audio)" names={sounds} value={edit.motion.music} change={music => motion({ music })} />
            <Field label="Music level (dB)"><input type="number" min="-30" max="6" step="1" value={edit.motion.music_db} onChange={event => motion({ music_db: Number(event.target.value) })} /></Field>
            <Field label="Lower music under speech"><select value={edit.motion.duck} onChange={event => motion({ duck: event.target.value as Motion['duck'] })}>
              <option value="off">Off</option><option value="light">Light</option><option value="medium">Medium</option><option value="strong">Strong</option></select></Field>
            <Field label="Sound cue level (dB)"><input type="number" min="-24" max="12" step="1" value={edit.motion.effects_db} onChange={event => motion({ effects_db: Number(event.target.value) })} /></Field>
            <Field label="Loudness target (LUFS)"><select value={edit.motion.lufs} onChange={event => motion({ lufs: Number(event.target.value) })}>
              {[[-14, '−14 (social video)'], [-16, '−16 (podcast, Apple)'], [-23, '−23 (broadcast EBU R128)']].map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
            <Field label="Peak ceiling (dBTP)"><input type="number" min="-6" max="-0.5" step=".5" value={edit.motion.true_peak} onChange={event => motion({ true_peak: Number(event.target.value) })} /></Field>
          </div>
          <label className="check-label"><input type="checkbox" checked={edit.motion.clean_voice} onChange={event => motion({ clean_voice: event.target.checked })} />Clean up the voice (rumble filter, noise reduction, gentle compression)</label>
          <label className="check-label"><input type="checkbox" checked={edit.motion.stems} onChange={event => motion({ stems: event.target.checked })} />Export voice, music and sound-cue stems as WAV beside the video</label>
          <label className="check-label"><input type="checkbox" checked={edit.motion.beat_sync} disabled={!edit.motion.music} onChange={event => motion({ beat_sync: event.target.checked })} />Put cuts and effects on the music beat</label>
          {edit.motion.beat_sync && <Field label="Minimum beat confidence (0.35 measured safe)"><input type="number" min="0.1" max="1" step="0.05" value={edit.motion.beat_min} onChange={event => motion({ beat_min: Number(event.target.value) })} /></Field>}
          {plan?.plan.beat && <p className="muted">{plan.plan.beat.note}{plan.plan.beat.effects !== undefined ? `; ${plan.plan.beat.effects} effects moved onto the beat` : ''}.</p>}
          <p className="muted">The music fades in over 1 s and out over 2 s. Loudness and the peak ceiling apply when “Master loudness” is on.</p>
        </fieldset>
        <p className="muted">The subject point is the manual framing. Keyword cards appear opposite the captions and skip moments covered by B-roll.</p>
        <Tracking slug={slug} edit={edit} revision={revision} dirty={dirty} action={action} change={change} camera={plan?.plan.motion.camera} />
        {plan && <>
          <p>{count(plan.plan.motion.zooms.length, 'zoom')} · {count(plan.plan.motion.cards.length, 'card')} · {count(plan.plan.motion.sounds.length, 'sound cue')}{plan.plan.motion.graphics?.length ? ' · ' + count(plan.plan.motion.graphics.length, 'graphic') : ''}
            {plan.plan.motion.heading ? ' · opening heading' : ''}{plan.plan.motion.missing.length ? ` · ${plan.plan.motion.missing.length} to render` : ''}</p>
          {(plan.plan.motion.files.length > 0 || plan.plan.motion.broll.length > 0) && <details><summary>Why each effect is placed</summary><ul>
            {[...plan.plan.motion.zooms, ...plan.plan.motion.cards, ...plan.plan.motion.broll, ...plan.plan.motion.sounds].map((row, index) => <li key={index}>{row.reason}</li>)}</ul></details>}
          {plan.plan.motion.warnings.map(row => <p key={row} className="muted">{row}</p>)}
          {plan.plan.motion.missing.length > 0 && <div><Button disabled={dirty || !!action.busy} busy={action.busy === 'motion'} onClick={() => void action.run('motion', async () => {
            const job = await api<{ id: string }>(url + '/motion', 'POST', { revision, output: `auto-motion-r${revision}-${Date.now() % 100000}.json` });
            setMotionJob(job.id);
            notify('Motion graphics queued');
          })}>Render motion graphics</Button></div>}
        </>}
        <Graphics edit={edit} change={change} words={report.data?.words} reasons={(plan?.plan.motion.graphics ?? []).map(row => row.reason)} />
        <Broll slug={slug} edit={edit} revision={revision} dirty={dirty} action={action} change={change}
          propose={(result, title) => setProposal({ title, proposal: result })} />
      </section>

      <section className="panel stack compact" aria-labelledby="auto-render">
        <h2 id="auto-render">5. Preview, approve and export</h2>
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
        {!!plan?.plan.motion.missing.length && <p className="muted">Render the motion graphics before the final export.</p>}
        <div><Button variant="primary" disabled={!approved || !!action.busy || !!plan?.plan.motion.missing.length} busy={action.busy === 'final'}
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
        <Snapshots slug={slug} edit={edit} revision={revision} dirty={dirty} action={action} missing={!plan || !!plan.plan.motion.missing.length}
          restored={saved => { setEdit(saved.edit); setRevision(saved.revision); setDirty(false); }}
          propose={(result, title) => setProposal({ title, proposal: result })} />
        {edit.source && <details><summary>Original footage</summary>
          <video className="v101-media" src={fileUrl(slug, 'source', edit.source)} controls playsInline preload="metadata" aria-label="Original footage" /></details>}
      </section>
    </div>
    <StyleStudio slug={slug} names={names} styles={styles} />
    <FinishingJobs slug={slug} operations={['range-preview', 'timeline', 'auto-motion', 'auto-snapshots', 'auto-track', 'capture-screenshot']} title="Preview and export jobs" />
  </div>;
}
