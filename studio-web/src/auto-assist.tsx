import { useEffect, useState } from 'react';
import { api, fileUrl, notify, projectPath, useQueue, useResource } from './data';
import { Button, ErrorState, Field } from './ui';
import type { Camera, Edit } from './auto-editor';

type Action = { busy: string; run: (label: string, fn: () => Promise<void>) => Promise<void> };
type Placement = { file: string; phrase: string; start: number; end?: number; first?: number; last?: number; reason: string;
  alternatives?: { file: string; confidence: number }[] };
export type Proposal = { edit: Edit; changes?: string[]; rejected?: string[]; clarify?: string; summary?: string; model?: string; output_seconds?: [number, number];
  placements?: Placement[]; review?: Placement[]; source?: string; operations?: string[];
  embedding?: { model: string; embedded: number; cached: number; seconds: number } | null;
  coverage?: { clause: string; status: 'applied' | 'partly applied' | 'rejected' | 'not interpreted'; steps: { status: string; text: string; by: string }[] }[];
  target?: { sentence: string; start: number; end: number } };
type History = { revision: number; restored_from: number | null; changes: string[]; request: string | null; approved: boolean }[];
type Common = { slug: string; edit: Edit; revision: number; dirty: boolean; action: Action; propose: (proposal: Proposal, title: string) => void };
type LibraryItem = { file: string; kind: string; description: string; label: string; tags?: string[]; provenance: { final_url: string; rights_label: string; captured_at: string } | null };
type Snapshots = { revision: number; frames: { t: number; reason: string; file: string }[] };
type Comparison = { a: number; b: number; changes: string[]; unchanged_sentences: number | null;
  sentences: { n: number; start: number; text: string; cut_words: number; restored_words: number; marks_changed: number }[] };
const clamp = (value: number) => Math.min(1, Math.max(0, value));
type Track = { summary: { samples: number; with_face: number; face_ratio: number; median: [number, number] | null }; engine: { model: string } };
const rights = { own: 'My own site or product', permission: 'Written permission from the owner', licensed: 'Licensed to me for this use',
  'creative-commons': 'Creative Commons licence that permits this use', 'public-domain': 'Public domain' } as const;

function useJobDone(id: string, done: (output: string) => void) {
  const job = useQueue(store => store.jobs.find(row => row.id === id));
  useEffect(() => { if (job?.status === 'done') done(job.output); }, [job?.status]);
  return job;
}

const statusLabel = { applied: 'Applied', 'partly applied': 'Partly applied', rejected: 'Rejected', 'not interpreted': 'Not interpreted' } as const;

export function ProposalCard({ title, proposal, apply, dismiss, update }: { title: string; proposal: Proposal; apply: () => void; dismiss: () => void; update?: (next: Proposal) => void }) {
  const add = (row: Placement) => update?.({ ...proposal, review: proposal.review?.filter(item => item !== row),
    placements: [...(proposal.placements ?? []), row],
    edit: { ...proposal.edit, broll: [...proposal.edit.broll, { file: row.file, first: row.first ?? 0, last: row.last ?? 0, reason: 'Accepted after review. ' + row.reason, fit: 'cover' }] } });
  const swap = (row: Placement, file: string) => update?.({ ...proposal,
    placements: proposal.placements?.map(item => item === row ? { ...row, file, reason: `Chosen by you instead of ${row.file}. ` + row.reason, alternatives: [] } : item),
    edit: { ...proposal.edit, broll: proposal.edit.broll.map(item => item.first === row.first && item.file === row.file
      ? { ...item, file, reason: `Chosen by you instead of ${row.file}. ` + item.reason } : item) } });
  return <div className="panel stack compact auto-proposal" role="region" aria-label={title}>
    <h3>{title}</h3>
    {proposal.summary && <p className="muted">{proposal.model && proposal.model !== 'rules' ? proposal.model + ' read this as: ' : ''}{proposal.summary}</p>}
    {proposal.model && <p className="muted">Proposed by {proposal.model}; checked against the transcript and the edit rules. Only the steps listed as applied below take effect, and nothing is saved until you apply it.</p>}
    {proposal.target && <p className="muted">Target sentence {proposal.target.start.toFixed(2)}–{proposal.target.end.toFixed(2)}s: “{proposal.target.sentence}”</p>}
    {proposal.coverage && <ol className="auto-coverage">{proposal.coverage.map((row, index) => <li key={index}>
      <span className={'auto-status auto-status-' + row.status.replace(' ', '-')}>{statusLabel[row.status]}</span> “{row.clause}”
      {row.steps.length > 0 && <ul>{row.steps.map((step, k) => <li key={k}>{step.status === 'applied' ? '' : 'Rejected: '}{step.text}{step.by === 'rule' ? ' (read from the wording)' : ''}</li>)}</ul>}</li>)}</ol>}
    {proposal.source && proposal.placements && <p className="muted">Matched by {proposal.source}{proposal.embedding ? ` (${proposal.embedding.embedded} new embeddings, ${proposal.embedding.cached} from the project cache)` : ''}.</p>}
    {proposal.placements && <ul>{proposal.placements.map(row => <li key={row.file}><strong>{row.file}</strong> at {row.start.toFixed(2)}s over “{row.phrase}” — {row.reason}
      {update && !!row.alternatives?.length && <span className="actions">{' '}Alternatives:{row.alternatives.map(alt => <Button key={alt.file} variant="ghost"
        aria-label={`Use ${alt.file} instead of ${row.file} at ${row.start.toFixed(2)} seconds`} onClick={() => swap(row, alt.file)}>{alt.file} ({alt.confidence.toFixed(2)})</Button>)}</span>}</li>)}</ul>}
    {!!proposal.review?.length && <div className="stack compact"><h4>Uncertain matches, not inserted</h4><ul>{proposal.review.map(row => <li key={row.file + row.start}>
      <strong>{row.file}</strong> at {row.start.toFixed(2)}s over “{row.phrase}” — {row.reason}{' '}
      {update && <Button variant="ghost" aria-label={`Add ${row.file} at ${row.start.toFixed(2)} seconds`} onClick={() => add(row)}>Add</Button>}</li>)}</ul></div>}
    {proposal.clarify && <p className="auto-question" role="status">{proposal.clarify}</p>}
    {proposal.rejected?.filter(row => row.startsWith('Not supported yet')).map(row => <p key={row} className="auto-question">{row}.</p>)}
    {!!proposal.changes?.length && <ul>{proposal.changes.map(row => <li key={row}>{row}</li>)}</ul>}
    {proposal.changes && !proposal.changes.length && !proposal.placements?.length && !proposal.operations?.length && <p className="muted">No changes proposed.</p>}
    {proposal.output_seconds && <p className="muted">Length {proposal.output_seconds[0].toFixed(2)}s → {proposal.output_seconds[1].toFixed(2)}s.</p>}
    {!!proposal.rejected?.length && <details><summary>{proposal.rejected.length} rejected by validation</summary>
      <ul>{proposal.rejected.map(row => <li key={row}>{row}</li>)}</ul></details>}
    <div className="actions"><Button variant="primary" onClick={apply}>Apply proposal</Button><Button variant="ghost" onClick={dismiss}>Dismiss</Button></div>
  </div>;
}

export function Tracking({ slug, edit, revision, dirty, action, change, camera }: Omit<Common, 'propose'> & { change: (update: Partial<Edit>) => void; camera?: Camera }) {
  const url = projectPath(slug) + '/auto-editor';
  const [job, setJob] = useState('');
  const engines = useResource<{ face_tracking: { ready: boolean; remediation: string | null; version: string | null } }>('/auto-editor/engines');
  const report = useResource<Track>(edit.tracking ? projectPath(slug) + '/files/exports/' + encodeURIComponent(edit.tracking) : null);
  const running = useJobDone(job, output => { change({ tracking: output }); notify('Face tracking finished. Save the edit to keep it.'); });
  const [matteJob, setMatteJob] = useState('');
  const segmentation = useResource<{ ready: boolean; remediation: string | null }>('/presenter/status');
  const matting = useJobDone(matteJob, output => { change({ matte: output }); notify('Presenter matte finished. Save the edit to keep it.'); });
  const face = engines.data?.face_tracking;
  const summary = report.data?.summary;
  const m = edit.motion;
  const motion = (update: Partial<Edit['motion']>) => change({ motion: { ...m, ...update } });
  const percent = (value: number) => Math.round(value * 100);
  return <div className="stack compact">
    <div className="grid two">
      <Field label="Vertical framing"><select value={m.reframe} onChange={event => motion({ reframe: event.target.value as Edit['motion']['reframe'] })}>
        <option value="follow">Follow the presenter</option><option value="centre">Keep the centre</option><option value="manual">Hold a manual point</option></select></Field>
      <Field label="Zoom framing"><select value={m.anchor} onChange={event => motion({ anchor: event.target.value as 'auto' | 'manual' })}>
        <option value="auto">Follow the tracked face</option><option value="manual">Manual subject point</option></select></Field>
    </div>
    {m.reframe === 'manual' && <div className="grid two">
      <Field label="Frame centre across (%)"><input type="number" min="0" max="100" value={percent(m.frame_x)} onChange={event => motion({ frame_x: Number(event.target.value) / 100 })} /></Field>
      <Field label="Frame centre down (%)"><input type="number" min="0" max="100" value={percent(m.frame_y)} onChange={event => motion({ frame_y: Number(event.target.value) / 100 })} /></Field>
    </div>}
    <Field label="Presenter"><select value={m.subject_x === null ? 'auto' : 'point'}
      onChange={event => motion(event.target.value === 'auto' ? { subject_x: null, subject_y: null } : { subject_x: summary?.median?.[0] ?? .5, subject_y: summary?.median?.[1] ?? .4 })}>
      <option value="auto">Largest face seen longest</option><option value="point">Face nearest a point I choose</option></select></Field>
    {m.subject_x !== null && <div className="grid two">
      <Field label="Presenter across (%)"><input type="number" min="0" max="100" value={percent(m.subject_x)} onChange={event => motion({ subject_x: Number(event.target.value) / 100 })} /></Field>
      <Field label="Presenter down (%)"><input type="number" min="0" max="100" value={percent(m.subject_y ?? .4)} onChange={event => motion({ subject_y: Number(event.target.value) / 100 })} /></Field>
    </div>}
    {summary && <p className="muted">Face found in {summary.with_face} of {summary.samples} sampled frames ({percent(summary.face_ratio)}%); {report.data?.engine.model}.</p>}
    {camera?.mode === 'follow' && camera.presenter && <p className="muted">
      Following the presenter ({camera.chosen_by}), seen in {camera.presenter.sightings} of {camera.presenter.samples} samples; {camera.bridged} short gaps bridged;
      {' '}{camera.tracks} {camera.tracks === 1 ? 'person or shot' : 'people or shots'} tracked, {camera.multiple_faces} samples with several faces; {camera.camera_cuts} camera cuts at shot changes.
      {' '}Camera moves {((camera.camera_jitter ?? 0) * 100).toFixed(2)}% of the frame per sample, against {((camera.detection_jitter ?? 0) * 100).toFixed(2)}% in the raw detections.</p>}
    {camera?.mode === 'centre' && m.reframe === 'follow' && <p className="muted">No tracking report for this footage yet, so the frame stays centred.</p>}
    {m.anchor === 'manual' && <p className="muted">Zooms use the manual subject point below.</p>}
    {face && !face.ready && <p className="muted">Face tracking is not ready. {face.remediation}</p>}
    <div><Button disabled={!face?.ready || dirty || !edit.analysis || !!action.busy} busy={action.busy === 'track'}
      onClick={() => void action.run('track', async () => {
        const queued = await api<{ id: string }>(url + '/track', 'POST', { revision });
        setJob(queued.id); notify('Face tracking queued');
      })}>{edit.tracking ? 'Track the face again' : 'Track the face'}</Button></div>
    {running && running.status !== 'done' && <p className="muted">{running.phase ?? running.status}{running.error ? ': ' + running.error : ''}</p>}
    <p className="muted">{edit.matte ? 'Presenter matte: ' + edit.matte + '. Graphics keep clear of the presenter\'s body and hands, and can sit behind the presenter.'
      : 'Find the presenter to keep graphics clear of their body and hands and to put text behind them (segmentation runs on this computer).'}</p>
    {segmentation.data && !segmentation.data.ready && <p className="muted">Presenter segmentation is not ready. {segmentation.data.remediation}</p>}
    <div><Button disabled={!segmentation.data?.ready || dirty || !edit.analysis || !!action.busy} busy={action.busy === 'matte'}
      onClick={() => void action.run('matte', async () => {
        const queued = await api<{ id: string }>(url + '/matte', 'POST', { revision });
        setMatteJob(queued.id); notify('Presenter segmentation queued');
      })}>{edit.matte ? 'Find the presenter again' : 'Find the presenter'}</Button></div>
    {matting && matting.status !== 'done' && <p className="muted">{matting.phase ?? matting.status}{matting.error ? ': ' + matting.error : ''}</p>}
  </div>;
}

export function Broll({ slug, edit, revision, dirty, action, propose, change }: Common & { change: (update: Partial<Edit>) => void }) {
  const url = projectPath(slug) + '/auto-editor';
  const library = useResource<LibraryItem[]>(url + '/broll');
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [tags, setTags] = useState<Record<string, string>>({});
  const [shot, setShot] = useState({ url: '', kind: 'website', device: 'desktop', rights: '', platform_terms: false, note: '' });
  const [job, setJob] = useState('');
  const capture = useJobDone(job, () => { library.refresh(); notify('Screenshot saved with its source record'); });
  const items = (library.data ?? []).filter(item => item.file !== edit.source);  // the list may predate the footage choice
  const match = (method: 'hybrid' | 'keyword') => action.run('broll-' + method, async () => {
    const result = await api<Proposal>(url + '/broll/match', 'POST', { revision, model: method !== 'keyword', method });
    propose({ ...result, changes: undefined }, method === 'hybrid' ? 'B-roll matched by meaning' : 'B-roll matched by shared words');
  });
  return <div className="stack compact">
    <h3>B-roll</h3>
    <p className="muted">Project images, videos and screenshots can cover the speaker while they talk about them. Describe each one; placements follow the spoken words through every cut.</p>
    {library.error && <ErrorState message={library.error} />}
    {!items.length && <p className="muted">No B-roll yet. Import images or videos, or capture a screenshot below.</p>}
    <ul className="auto-broll">{items.map(item => <li key={item.file} className="stack compact">
      <span><strong>{item.file}</strong> · {item.kind}{item.provenance ? ` · from ${item.provenance.final_url} (${item.provenance.rights_label}, ${item.provenance.captured_at})` : ''}</span>
      <Field label={'Description of ' + item.file}><input value={notes[item.file] ?? item.description} maxLength={300}
        onChange={event => setNotes({ ...notes, [item.file]: event.target.value })} /></Field>
      <Field label={'Tags for ' + item.file}><input value={tags[item.file] ?? (item.tags ?? []).join(', ')} maxLength={300} placeholder="ship, navy, harbour"
        onChange={event => setTags({ ...tags, [item.file]: event.target.value })} /></Field>
      <span className="muted">{item.description ? `Description: ${item.label}` : 'Not described yet'}</span>
      <div className="actions">
        <Button aria-label={'Save description of ' + item.file} disabled={!(notes[item.file] ?? item.description).trim() || (notes[item.file] === undefined && tags[item.file] === undefined) || !!action.busy}
          onClick={() => void action.run('describe', async () => {
          await api(url + '/broll/describe', 'POST', { file: item.file, description: notes[item.file] ?? item.description,
            tags: (tags[item.file] ?? (item.tags ?? []).join(',')).split(',').map(tag => tag.trim()).filter(Boolean).slice(0, 12) });
          library.refresh(); notify('Description saved');
        })}>Save description</Button>
        <Button variant="ghost" aria-label={'Describe with local vision model: ' + item.file} disabled={!!action.busy} busy={action.busy === 'describe-' + item.file} onClick={() => void action.run('describe-' + item.file, async () => {
          await api(url + '/broll/describe', 'POST', { file: item.file });
          setNotes({ ...notes, [item.file]: '' }); library.refresh();
        })}>Describe with local vision model</Button>
      </div></li>)}</ul>
    <div className="actions">
      <Button disabled={dirty || !edit.analysis || !items.length || !!action.busy} busy={action.busy === 'broll-hybrid'} onClick={() => void match('hybrid')}>Match B-roll by meaning</Button>
      <Button variant="ghost" disabled={dirty || !edit.analysis || !items.length || !!action.busy} onClick={() => void match('keyword')}>Match by shared words</Button>
    </div>
    {edit.broll.length > 0 && <ul>{edit.broll.map((row, index) => <li key={row.file + index}>
      <strong>{row.file}</strong> over words {row.first}–{row.last}: {row.reason}{' '}
      <select aria-label={'Layout of ' + row.file} value={row.layout ?? 'full'} onChange={event => change({ broll: edit.broll.map((item, k) =>
        k === index ? { ...item, layout: event.target.value as 'full' | 'split' } : item) })}>
        <option value="full">Full frame</option><option value="split">Split screen with the presenter</option></select>{' '}
      <select aria-label={'Transition of ' + row.file} value={row.transition ?? 'cut'} onChange={event => change({ broll: edit.broll.map((item, k) =>
        k === index ? { ...item, transition: event.target.value as 'cut' | 'slide' } : item) })}>
        <option value="cut">Cut in and out</option><option value="slide">Slide in and out</option></select>{' '}
      <Button variant="ghost" onClick={() => change({ broll: edit.broll.filter((_, k) => k !== index) })}>Remove</Button></li>)}</ul>}
    <details><summary>Capture a website, product or GitHub screenshot</summary>
      <div className="stack compact">
        <Field label="Page address (https)"><input value={shot.url} maxLength={2000} placeholder="https://github.com/owner/repository"
          onChange={event => setShot({ ...shot, url: event.target.value })} /></Field>
        <div className="field-pair">
          <Field label="Screenshot type"><select value={shot.kind} onChange={event => setShot({ ...shot, kind: event.target.value })}>
            <option value="website">Website</option><option value="product">Product page</option><option value="github">GitHub</option></select></Field>
          <Field label="Viewport"><select value={shot.device} onChange={event => setShot({ ...shot, device: event.target.value })}>
            <option value="desktop">Desktop 1280×800</option><option value="mobile">Mobile 390×844</option></select></Field>
          <Field label="Basis for using this page"><select value={shot.rights} onChange={event => setShot({ ...shot, rights: event.target.value })}>
            <option value="">Choose</option>{Object.entries(rights).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></Field>
        </div>
        <Field label="Note for the source record"><input value={shot.note} maxLength={500} onChange={event => setShot({ ...shot, note: event.target.value })} /></Field>
        <label className="check-label"><input type="checkbox" checked={shot.platform_terms} onChange={event => setShot({ ...shot, platform_terms: event.target.checked })} />
          I confirmed that the site's terms allow this screenshot</label>
        <p className="muted">A fresh browser with no cookies or logins captures one page. Only public https addresses load; the address, time, rights and file hash are saved with the image.</p>
        <div><Button disabled={!shot.url || !shot.rights || !shot.platform_terms || !!action.busy} busy={action.busy === 'shot'}
          onClick={() => void action.run('shot', async () => {
            const queued = await api<{ id: string }>(projectPath(slug) + '/screenshots', 'POST', shot);
            setJob(queued.id); notify('Screenshot queued');
          })}>Capture screenshot</Button></div>
        {capture && capture.status !== 'done' && <p className="muted">{capture.phase ?? capture.status}{capture.error ? ': ' + capture.error : ''}</p>}
      </div>
    </details>
  </div>;
}

export function Snapshots({ slug, edit, revision, dirty, action, propose, missing, restored }: Common & { missing: boolean; restored: (saved: { revision: number; edit: Edit }) => void }) {
  const url = projectPath(slug) + '/auto-editor';
  const [job, setJob] = useState('');
  const [report, setReport] = useState('');
  const [at, setAt] = useState(0);
  const [instruction, setInstruction] = useState('');
  const [targeting, setTargeting] = useState<'edit' | 'source' | 'quote'>('edit');
  const [quote, setQuote] = useState('');
  const [region, setRegion] = useState<[number, number, number, number] | null>(null);
  const [drag, setDrag] = useState<[number, number] | null>(null);
  const [pair, setPair] = useState<[number, number]>([0, 0]);
  const [diff, setDiff] = useState<Comparison | null>(null);
  const history = useResource<History>(url + '/history');
  useEffect(() => { history.refresh(); }, [revision]);
  const snap = (around?: number) => action.run('snapshots', async () => {
    const queued = await api<{ id: string }>(url + '/snapshots', 'POST', { revision, output: `auto-snapshots-r${revision}-${Date.now() % 100000}.json`, ...(around === undefined ? {} : { around }) });
    setJob(queued.id); notify(around === undefined ? 'Snapshots queued' : 'Snapshots around the revised moment queued');
  });
  const done = useJobDone(job, output => setReport(output));
  const latest = useQueue(store => store.jobs.find(row => row.project === slug && row.spec.operation === 'auto-snapshots' && row.status === 'done'))?.output;
  const shown = report || latest || '';
  const snaps = useResource<Snapshots>(shown ? projectPath(slug) + '/files/exports/' + encodeURIComponent(shown) : null);
  return <div className="stack compact">
    <h3>Keyframe snapshots</h3>
    <p className="muted">Renders this saved revision once and keeps a still after every cut and at each heading, card, zoom and B-roll, so you can check framing before the final export.</p>
    <div className="actions"><Button disabled={dirty || missing || !!action.busy} busy={action.busy === 'snapshots'} onClick={() => void snap()}>Make keyframe snapshots</Button>
      <Button variant="ghost" disabled={dirty || missing || !!action.busy} onClick={() => void snap(at)}>Snapshots around {at.toFixed(2)}s only</Button></div>
    {done && done.status !== 'done' && <p className="muted">{done.phase ?? done.status}{done.error ? ': ' + done.error : ''}</p>}
    {snaps.data && <>
      {snaps.data.revision !== revision && <p className="muted">These snapshots show revision {snaps.data.revision}.</p>}
      <ul className="auto-snapshots">{snaps.data.frames.map(frame => <li key={frame.file}>
        <button type="button" className="auto-snapshot" aria-pressed={Math.abs(at - frame.t) < .01} onClick={() => setAt(frame.t)}
          title={frame.reason}><img src={fileUrl(slug, 'exports', frame.file)} alt={`Frame at ${frame.t.toFixed(2)} seconds: ${frame.reason}`} loading="lazy" />
          <span>{frame.t.toFixed(2)}s · {frame.reason}</span></button></li>)}</ul>
      {(() => {
        const frame = snaps.data.frames.find(row => Math.abs(at - row.t) < .01);
        if (!frame) return null;
        const point = (event: React.PointerEvent<HTMLDivElement>): [number, number] => {
          const box = event.currentTarget.getBoundingClientRect();
          return [clamp((event.clientX - box.left) / box.width), clamp((event.clientY - box.top) / box.height)];
        };
        return <div className="stack compact">
          <p className="muted">Drag on the frame to mark the part you mean, such as a graphic, the captions or a B-roll image, then ask to remove, move or resize it.</p>
          <div className="auto-mark" onPointerDown={event => { event.currentTarget.setPointerCapture(event.pointerId); const [x, y] = point(event); setDrag([x, y]); setRegion([x, y, 0, 0]); }}
            onPointerMove={event => { if (!drag) return; const [x, y] = point(event); setRegion([Math.min(x, drag[0]), Math.min(y, drag[1]), Math.abs(x - drag[0]), Math.abs(y - drag[1])]); }}
            onPointerUp={() => { setDrag(null); setRegion(current => current && current[2] > .01 && current[3] > .01 ? current : null); }}>
            <img src={fileUrl(slug, 'exports', frame.file)} alt={`Selected frame at ${frame.t.toFixed(2)} seconds`} draggable={false} />
            {region && <span className="auto-mark-box" style={{ left: `${region[0] * 100}%`, top: `${region[1] * 100}%`, width: `${region[2] * 100}%`, height: `${region[3] * 100}%` }} />}
          </div>
          <details><summary>Marked region {region ? `(${region.map(v => Math.round(v * 100)).join(', ')} %)` : '(none)'}</summary>
            <div className="field-pair">{(['Left', 'Top', 'Width', 'Height'] as const).map((label, k) => <Field key={label} label={`${label} (%)`}>
              <input type="number" min="0" max="100" value={region ? Math.round(region[k] * 100) : ''} onChange={event => {
                const next = [...(region ?? [0, 0, .2, .2])] as [number, number, number, number];
                next[k] = clamp(Number(event.target.value) / 100); setRegion(next);
              }} /></Field>)}</div>
            <Button variant="ghost" disabled={!region} onClick={() => setRegion(null)}>Clear the region</Button></details>
        </div>;
      })()}</>}
    <h3>Revise at a moment</h3>
    <div className="field-pair">
      <Field label="Find the sentence by"><select value={targeting} onChange={event => setTargeting(event.target.value as typeof targeting)}>
        <option value="edit">Time in the edit</option><option value="source">Time in the original footage</option><option value="quote">Words from the sentence</option></select></Field>
      {targeting === 'quote'
        ? <Field label="Words from the sentence"><input value={quote} maxLength={200} onChange={event => setQuote(event.target.value)} /></Field>
        : <Field label={targeting === 'edit' ? 'Output time (s)' : 'Original footage time (s)'}><input type="number" min="0" step=".05" value={at} onChange={event => setAt(Number(event.target.value))} /></Field>}
      <Field label="Change at this moment"><input value={instruction} maxLength={300} placeholder="For example: cut this sentence, or emphasize the price"
        onChange={event => setInstruction(event.target.value)} /></Field>
    </div>
    <p className="muted">A revision only changes the target sentence and the sentences beside it; a cut is limited to the target sentence. Apply it, check it with snapshots around that moment, and undo it below if it is wrong.</p>
    <div><Button disabled={dirty || !edit.analysis || instruction.trim().length < 3 || (targeting === 'quote' && !quote.trim()) || !!action.busy} busy={action.busy === 'revise'}
      onClick={() => void action.run('revise', async () => {
        const marked = region && targeting === 'edit' ? { region: [region[0], region[1], Math.min(region[2], 1 - region[0]), Math.min(region[3], 1 - region[1])] } : {};
        const body = targeting === 'quote' ? { revision, quote, instruction } : { revision, at, timeline: targeting, instruction, ...marked };
        const result = await api<Proposal>(url + '/revise', 'POST', body);
        propose(result, targeting === 'quote' ? 'Revision of a quoted sentence' : `Revision at ${at.toFixed(2)}s`);
      })}>Propose revision</Button></div>
    {!!history.data?.length && history.data[0].restored_from !== null && history.data.length > 1 && <div className="actions">
      <Button variant="ghost" disabled={dirty || !!action.busy} onClick={() => void action.run('rollback', async () => {
        restored(await api<{ revision: number; edit: Edit }>(url + '/rollback', 'POST', { revision, to: history.data![1].revision }));
        notify(`Redone: revision ${history.data![1].revision} restored as a new revision`);
      })}>Redo revision {history.data[1].revision}</Button></div>}
    {(history.data?.length ?? 0) > 1 && <details><summary>Compare two revisions</summary><div className="stack compact"><div className="field-pair">
      {(['Earlier revision', 'Later revision'] as const).map((label, k) => <Field key={label} label={label}><select value={pair[k] || ''}
        onChange={event => { const next = [...pair] as [number, number]; next[k] = Number(event.target.value); setPair(next); }}>
        <option value="">Choose</option>{history.data!.map(row => <option key={row.revision} value={row.revision}>Revision {row.revision}</option>)}</select></Field>)}</div>
      <div><Button variant="ghost" disabled={!pair[0] || !pair[1] || pair[0] === pair[1] || !!action.busy} onClick={() => void action.run('compare', async () => {
        setDiff(await api<Comparison>(`${url}/history/compare?a=${pair[0]}&b=${pair[1]}`));
      })}>Compare</Button></div>
      {diff && <div className="stack compact"><p className="muted">Revision {diff.a} → {diff.b}: {diff.changes.length ? diff.changes.join('; ') : 'no setting changes'}.
        {diff.unchanged_sentences !== null && ` ${diff.sentences.length} sentence${diff.sentences.length === 1 ? '' : 's'} changed, ${diff.unchanged_sentences} unchanged.`}</p>
        {!!diff.sentences.length && <ul>{diff.sentences.map(row => <li key={row.n}>{row.start.toFixed(2)}s “{row.text}”: {[
          row.cut_words && `${row.cut_words} words cut`, row.restored_words && `${row.restored_words} restored`, row.marks_changed && `${row.marks_changed} emphasis or B-roll marks changed`].filter(Boolean).join(', ')}</li>)}</ul>}</div>}
    </div></details>}
    {!!history.data?.length && <details><summary>Revision history ({history.data.length})</summary><ol className="auto-history">
      {history.data.map(row => <li key={row.revision}>Revision {row.revision}{row.restored_from ? ` (restored from ${row.restored_from})` : ''}{row.approved ? ' · approved' : ''}
        {row.changes.length ? ': ' + row.changes.join('; ') : ''}{row.request ? ` · last request “${row.request}”` : ''}
        {row.revision < revision && <> <Button variant="ghost" aria-label={`${row.revision === revision - 1 ? 'Undo: restore' : 'Restore'} revision ${row.revision}`} disabled={dirty || !!action.busy}
          onClick={() => void action.run('rollback', async () => { restored(await api<{ revision: number; edit: Edit }>(url + '/rollback', 'POST', { revision, to: row.revision })); notify(`Revision ${row.revision} restored as a new revision`); })}>
          {row.revision === revision - 1 ? 'Undo' : 'Restore'}</Button></>}</li>)}</ol></details>}
    {edit.requests.length > 0 && <details><summary>{edit.requests.length} revision request{edit.requests.length === 1 ? '' : 's'}</summary><ul>
      {edit.requests.map((row, index) => <li key={index}>{row.at.toFixed(2)}s{row.region ? ` · region ${row.region.map(v => Math.round(v * 100)).join(', ')} %` : ''} · “{row.instruction}” → {row.applied.join('; ') || 'no change'}</li>)}</ul></details>}
  </div>;
}

type Schema = { type?: string; enum?: string[]; const?: string; default?: unknown; pattern?: string; minimum?: number; maximum?: number;
  maxLength?: number; title?: string; items?: { type?: string } };
type Components = Record<string, { schema: { properties: Record<string, Schema>; required?: string[] }; box: number[] }>;
type Draft = { index: number | null; component: Record<string, unknown>; first: number; seconds: number; box: number[] | null; behind: boolean };
// Scene presets: a component with properties and timing filled in for a common talking-head moment; everything stays editable.
const PRESETS: Record<string, { kind: string; seconds: number; props: Record<string, unknown> }> = {
  'Stat callout': { kind: 'counter', seconds: 2.5, props: { end: 100, suffix: '%', label: 'What the number means', ease: 'snappy' } },
  'Date callout': { kind: 'calendar', seconds: 3, props: { year: new Date().getFullYear(), month: new Date().getMonth() + 1, day: 1, label: 'Event' } },
  'Viewer question': { kind: 'comment', seconds: 4, props: { author: 'viewer', text: 'The question you are answering', reply_author: 'you', reply: 'Your short answer' } },
  'Headline hit': { kind: 'glitch', seconds: 1.6, props: { text: 'KEY POINT', intensity: 2 } },
  'Key phrase build': { kind: 'kinetic', seconds: 2.5, props: { text: 'Your key phrase', split: 'word', blur: true, stagger: .08, ease: 'smooth' } },
  'Feature switch': { kind: 'toggle', seconds: 2.5, props: { label: 'Feature name', on: true } },
  'Progress meter': { kind: 'battery', seconds: 2.5, props: { start: 10, end: 90, label: 'Progress' } },
  'Quick comparison': { kind: 'bar_chart', seconds: 3.5, props: { title: 'Before and after', labels: ['Before', 'After'], values: [1, 3] } },
  'Topic orbit': { kind: 'orbit', seconds: 3, props: { center: 'Topic', items: ['Idea', 'Step', 'Result'] } },
  'Background waves': { kind: 'waves', seconds: 4, props: { opacity: .35 } },
  'Approval stamp': { kind: 'stamp', seconds: 2, props: { text: 'Approved', note: '', shape: 'rect', angle: -8 } },
  'Click to subscribe': { kind: 'click', seconds: 2.5, props: { label: 'Subscribe', done: 'Subscribed', from_x: .92, from_y: .95 } },
  'Route map': { kind: 'map', seconds: 3.5, props: { title: 'Route', places: ['Start', 'Stop', 'Finish'], xs: [.15, .5, .85], ys: [.7, .35, .6], route: true } },
};
const label = (key: string, schema: Schema) => (schema.title ?? key).replace(/_/g, ' ');
const freshDraft = (kind: string, components: Components): Draft => ({ index: null, first: 0, seconds: 2.5, box: null, behind: false,
  component: Object.fromEntries(Object.entries(components[kind].schema.properties).filter(([, s]) => s.default !== undefined).map(([k, s]) => [k, s.default])) });

/** Talking-head graphics: each is tied to a transcript word, with properties from the component's own schema. */
export function Graphics({ edit, change, words, reasons }: { edit: Edit; change: (update: Partial<Edit>) => void;
  words?: { i: number; word: string }[]; reasons: string[] }) {
  const components = useResource<Components>('/auto-editor/components');
  const [draft, setDraft] = useState<Draft | null>(null);
  const graphics = edit.motion.graphics ?? [];
  if (components.error) return <ErrorState message={components.error} />;
  if (!components.data) return null;
  const kinds = Object.keys(components.data);
  const props = draft ? components.data[draft.component.kind as string].schema : null;
  const set = (key: string, value: unknown) => draft && setDraft({ ...draft, component: { ...draft.component, [key]: value } });
  const input = (key: string, schema: Schema) => {
    const value = draft!.component[key];
    const name = label(key, schema);
    if (schema.enum) return <Field key={key} label={name}><select value={String(value ?? '')} onChange={event => set(key, event.target.value)}>
      {schema.enum.map(option => <option key={option}>{option}</option>)}</select></Field>;
    if (schema.type === 'boolean') return <label key={key} className="check-label"><input type="checkbox" checked={!!value} onChange={event => set(key, event.target.checked)} />{name}</label>;
    if (schema.type === 'number' || schema.type === 'integer') return <Field key={key} label={name}><input type="number" value={value === undefined ? '' : Number(value)}
      min={schema.minimum} max={schema.maximum} step={schema.type === 'integer' ? 1 : 'any'} onChange={event => set(key, event.target.value === '' ? undefined : Number(event.target.value))} /></Field>;
    if (schema.type === 'array') return <Field key={key} label={name + ' (comma separated)'}><input value={((value as unknown[]) ?? []).join(', ')}
      onChange={event => set(key, event.target.value.split(',').map(part => part.trim()).filter(Boolean).map(part => schema.items?.type === 'number' ? Number(part) : part))} /></Field>;
    if (schema.pattern?.startsWith('^#')) return <Field key={key} label={name}><input type="color" value={String(value)} onChange={event => set(key, event.target.value.toUpperCase())} /></Field>;
    return <Field key={key} label={name}><input value={String(value ?? '')} maxLength={schema.maxLength}
      placeholder={schema.pattern ? 'image file name in this project' : undefined} onChange={event => set(key, event.target.value)} /></Field>;
  };
  const save = () => {
    if (!draft) return;
    const row = { component: draft.component as Record<string, unknown> & { kind: string }, first: draft.first, seconds: draft.seconds, box: draft.box, behind: draft.behind };
    change({ motion: { ...edit.motion, graphics: draft.index === null ? [...graphics, row] : graphics.map((g, k) => k === draft.index ? row : g) } });
    setDraft(null);
  };
  const said = (i: number) => words?.find(w => w.i === i)?.word.trim();
  return <div className="stack compact">
    <h3>Graphics</h3>
    <p className="muted">Kinetic text, counters, comment cards, charts and more, rendered locally with HyperFrames. Each starts on a spoken word and follows it through cuts; without a box it is placed clear of the face and the captions, and of the presenter's body and hands once the presenter is found.</p>
    {graphics.length > 0 && <ul>{graphics.map((g, index) => <li key={index}>
      <strong>{g.component.kind}</strong> on word {g.first}{said(g.first) ? ` (“${said(g.first)}”)` : ''} for {g.seconds}s{' '}
      <Button variant="ghost" onClick={() => setDraft({ index, component: g.component, first: g.first, seconds: g.seconds, box: g.box ?? null, behind: !!g.behind })}>Edit</Button>
      <Button variant="ghost" onClick={() => change({ motion: { ...edit.motion, graphics: graphics.filter((_, k) => k !== index) } })}>Remove</Button></li>)}</ul>}
    {reasons.length > 0 && <details><summary>Where each graphic goes</summary><ul>{reasons.map((row, k) => <li key={k}>{row}</li>)}</ul></details>}
    {!draft && <div className="actions">
      <Field label="New graphic"><select defaultValue="" onChange={event => {
        const value = event.target.value, preset = PRESETS[value.slice(7)];
        if (preset) { const base = freshDraft(preset.kind, components.data!); setDraft({ ...base, seconds: preset.seconds, component: { ...base.component, ...preset.props } }); }
        else if (value) setDraft(freshDraft(value, components.data!));
        event.target.value = '';
      }}>
        <option value="">Choose a type or preset</option>
        <optgroup label="Start from a preset">{Object.keys(PRESETS).map(name => <option key={name} value={'preset:' + name}>{name}</option>)}</optgroup>
        <optgroup label="Component">{kinds.map(kind => <option key={kind} value={kind}>{kind.replace('_', ' ')}</option>)}</optgroup></select></Field>
    </div>}
    {draft && props && <fieldset className="production-files"><legend>{draft.index === null ? 'New' : 'Edit'} {String(draft.component.kind).replace('_', ' ')}</legend>
      <div className="field-pair">
        <Field label={'Starts on word #' + (said(draft.first) ? ` (“${said(draft.first)}”)` : '')}><input type="number" min="0" value={draft.first}
          onChange={event => setDraft({ ...draft, first: Math.max(0, Math.round(Number(event.target.value))) })} /></Field>
        <Field label="Seconds on screen"><input type="number" min=".6" max="12" step=".1" value={draft.seconds}
          onChange={event => setDraft({ ...draft, seconds: Number(event.target.value) })} /></Field>
      </div>
      <div className="field-pair">{Object.entries(props.properties).filter(([key]) => key !== 'kind').map(([key, schema]) => input(key, schema))}</div>
      <label className="check-label"><input type="checkbox" checked={draft.behind} onChange={event => setDraft({ ...draft, behind: event.target.checked })} />
        Behind the presenter{edit.matte ? '' : ' (find the presenter first)'}</label>
      <label className="check-label"><input type="checkbox" checked={!!draft.box} onChange={event => setDraft({ ...draft,
        box: event.target.checked ? components.data![draft.component.kind as string].box : null })} />Place it myself</label>
      {draft.box && <div className="field-pair">{(['Left', 'Top', 'Width', 'Height'] as const).map((name, k) =>
        <Field key={name} label={name + ' (%)'}><input type="number" min="0" max="100" value={Math.round(draft.box![k] * 100)}
          onChange={event => setDraft({ ...draft, box: draft.box!.map((v, j) => j === k ? clamp(Number(event.target.value) / 100) : v) })} /></Field>)}</div>}
      <div className="actions"><Button onClick={save}>{draft.index === null ? 'Add graphic' : 'Update graphic'}</Button>
        <Button variant="ghost" onClick={() => setDraft(null)}>Cancel</Button></div>
      <p className="muted">Changes apply when you save the edit; invalid values are reported then.</p>
    </fieldset>}
  </div>;
}
