import { useEffect, useState } from 'react';
import { api, fileUrl, notify, projectPath, useQueue, useResource } from './data';
import { Button, ErrorState, Field } from './ui';
import type { Edit } from './auto-editor';

type Action = { busy: string; run: (label: string, fn: () => Promise<void>) => Promise<void> };
export type Proposal = { edit: Edit; changes?: string[]; rejected?: string[]; summary?: string; model?: string; output_seconds?: [number, number];
  placements?: { file: string; phrase: string; start: number; reason: string }[]; source?: string };
type Common = { slug: string; edit: Edit; revision: number; dirty: boolean; action: Action; propose: (proposal: Proposal, title: string) => void };
type LibraryItem = { file: string; kind: string; description: string; label: string; provenance: { final_url: string; rights_label: string; captured_at: string } | null };
type Snapshots = { revision: number; frames: { t: number; reason: string; file: string }[] };
type Track = { summary: { samples: number; with_face: number; face_ratio: number; median: [number, number] | null }; engine: { model: string } };
const rights = { own: 'My own site or product', permission: 'Written permission from the owner', licensed: 'Licensed to me for this use',
  'creative-commons': 'Creative Commons licence that permits this use', 'public-domain': 'Public domain' } as const;

function useJobDone(id: string, done: (output: string) => void) {
  const job = useQueue(store => store.jobs.find(row => row.id === id));
  useEffect(() => { if (job?.status === 'done') done(job.output); }, [job?.status]);
  return job;
}

export function ProposalCard({ title, proposal, apply, dismiss }: { title: string; proposal: Proposal; apply: () => void; dismiss: () => void }) {
  return <div className="panel stack compact auto-proposal" role="region" aria-label={title}>
    <h3>{title}</h3>
    {proposal.summary && <p>{proposal.summary}</p>}
    {proposal.model && <p className="muted">Proposed by {proposal.model}; checked against the transcript and the edit rules. Nothing is saved until you apply it.</p>}
    {proposal.placements && <ul>{proposal.placements.map(row => <li key={row.file}><strong>{row.file}</strong> at {row.start.toFixed(2)}s over “{row.phrase}” — {row.reason}</li>)}</ul>}
    {!!proposal.changes?.length && <ul>{proposal.changes.map(row => <li key={row}>{row}</li>)}</ul>}
    {proposal.changes && !proposal.changes.length && !proposal.placements?.length && <p className="muted">No changes proposed.</p>}
    {proposal.output_seconds && <p className="muted">Length {proposal.output_seconds[0].toFixed(2)}s → {proposal.output_seconds[1].toFixed(2)}s.</p>}
    {!!proposal.rejected?.length && <details><summary>{proposal.rejected.length} rejected by validation</summary>
      <ul>{proposal.rejected.map(row => <li key={row}>{row}</li>)}</ul></details>}
    <div className="actions"><Button variant="primary" onClick={apply}>Apply proposal</Button><Button variant="ghost" onClick={dismiss}>Dismiss</Button></div>
  </div>;
}

export function Tracking({ slug, edit, revision, dirty, action, change }: Omit<Common, 'propose'> & { change: (update: Partial<Edit>) => void }) {
  const url = projectPath(slug) + '/auto-editor';
  const [job, setJob] = useState('');
  const engines = useResource<{ face_tracking: { ready: boolean; remediation: string | null; version: string | null } }>('/auto-editor/engines');
  const report = useResource<Track>(edit.tracking ? projectPath(slug) + '/files/exports/' + encodeURIComponent(edit.tracking) : null);
  const running = useJobDone(job, output => { change({ tracking: output }); notify('Face tracking finished. Save the edit to keep it.'); });
  const face = engines.data?.face_tracking;
  const summary = report.data?.summary;
  return <div className="stack compact">
    <Field label="Zoom framing"><select value={edit.motion.anchor} onChange={event => change({ motion: { ...edit.motion, anchor: event.target.value as 'auto' | 'manual' } })}>
      <option value="auto">Follow the tracked face</option><option value="manual">Manual subject point</option></select></Field>
    {summary && <p className="muted">Face found in {summary.with_face} of {summary.samples} sampled frames ({Math.round(summary.face_ratio * 100)}%)
      {summary.median ? `, usually at ${Math.round(summary.median[0] * 100)}% across and ${Math.round(summary.median[1] * 100)}% down` : ''}; {report.data?.engine.model}.
      {edit.motion.anchor === 'auto' ? ' Each zoom centres on the face during its own words; the manual point is used only where no face or movement is found.' : ' Tracking is ignored: every zoom uses the manual point.'}</p>}
    {face && !face.ready && <p className="muted">Face tracking is not ready. {face.remediation}</p>}
    <div><Button disabled={!face?.ready || dirty || !edit.analysis || !!action.busy} busy={action.busy === 'track'}
      onClick={() => void action.run('track', async () => {
        const queued = await api<{ id: string }>(url + '/track', 'POST', { revision });
        setJob(queued.id); notify('Face tracking queued');
      })}>{edit.tracking ? 'Track the face again' : 'Track the face'}</Button></div>
    {running && running.status !== 'done' && <p className="muted">{running.phase ?? running.status}{running.error ? ': ' + running.error : ''}</p>}
  </div>;
}

export function Broll({ slug, edit, revision, dirty, action, propose, change }: Common & { change: (update: Partial<Edit>) => void }) {
  const url = projectPath(slug) + '/auto-editor';
  const library = useResource<LibraryItem[]>(url + '/broll');
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [shot, setShot] = useState({ url: '', kind: 'website', device: 'desktop', rights: '', platform_terms: false, note: '' });
  const [job, setJob] = useState('');
  const capture = useJobDone(job, () => { library.refresh(); notify('Screenshot saved with its source record'); });
  const items = (library.data ?? []).filter(item => item.file !== edit.source);  // the list may predate the footage choice
  const match = (model: boolean) => action.run(model ? 'broll-model' : 'broll-words', async () => {
    const result = await api<Proposal>(url + '/broll/match', 'POST', { revision, model });
    propose({ ...result, changes: undefined }, model ? 'B-roll proposed by the local model' : 'B-roll matched by shared words');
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
      <span className="muted">{item.description ? `Description: ${item.label}` : 'Not described yet'}</span>
      <div className="actions">
        <Button aria-label={'Save description of ' + item.file} disabled={!notes[item.file]?.trim() || !!action.busy} onClick={() => void action.run('describe', async () => {
          await api(url + '/broll/describe', 'POST', { file: item.file, description: notes[item.file] });
          library.refresh(); notify('Description saved');
        })}>Save description</Button>
        <Button variant="ghost" aria-label={'Describe with local vision model: ' + item.file} disabled={!!action.busy} busy={action.busy === 'describe-' + item.file} onClick={() => void action.run('describe-' + item.file, async () => {
          await api(url + '/broll/describe', 'POST', { file: item.file });
          setNotes({ ...notes, [item.file]: '' }); library.refresh();
        })}>Describe with local vision model</Button>
      </div></li>)}</ul>
    <div className="actions">
      <Button disabled={dirty || !edit.analysis || !items.length || !!action.busy} busy={action.busy === 'broll-model'} onClick={() => void match(true)}>Match B-roll with local model</Button>
      <Button variant="ghost" disabled={dirty || !edit.analysis || !items.length || !!action.busy} onClick={() => void match(false)}>Match by shared words</Button>
    </div>
    {edit.broll.length > 0 && <ul>{edit.broll.map((row, index) => <li key={row.file + index}>
      <strong>{row.file}</strong> over words {row.first}–{row.last}: {row.reason}{' '}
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

export function Snapshots({ slug, edit, revision, dirty, action, propose, missing }: Common & { missing: boolean }) {
  const url = projectPath(slug) + '/auto-editor';
  const [job, setJob] = useState('');
  const [report, setReport] = useState('');
  const [at, setAt] = useState(0);
  const [instruction, setInstruction] = useState('');
  const done = useJobDone(job, output => setReport(output));
  const latest = useQueue(store => store.jobs.find(row => row.project === slug && row.spec.operation === 'auto-snapshots' && row.status === 'done'))?.output;
  const shown = report || latest || '';
  const snaps = useResource<Snapshots>(shown ? projectPath(slug) + '/files/exports/' + encodeURIComponent(shown) : null);
  return <div className="stack compact">
    <h3>Keyframe snapshots</h3>
    <p className="muted">Renders this saved revision once and keeps a still after every cut and at each heading, card, zoom and B-roll, so you can check framing before the final export.</p>
    <div><Button disabled={dirty || missing || !!action.busy} busy={action.busy === 'snapshots'} onClick={() => void action.run('snapshots', async () => {
      const queued = await api<{ id: string }>(url + '/snapshots', 'POST', { revision, output: `auto-snapshots-r${revision}-${Date.now() % 100000}.json` });
      setJob(queued.id); notify('Snapshots queued');
    })}>Make keyframe snapshots</Button></div>
    {done && done.status !== 'done' && <p className="muted">{done.phase ?? done.status}{done.error ? ': ' + done.error : ''}</p>}
    {snaps.data && <>
      {snaps.data.revision !== revision && <p className="muted">These snapshots show revision {snaps.data.revision}.</p>}
      <ul className="auto-snapshots">{snaps.data.frames.map(frame => <li key={frame.file}>
        <button type="button" className="auto-snapshot" aria-pressed={Math.abs(at - frame.t) < .01} onClick={() => setAt(frame.t)}
          title={frame.reason}><img src={fileUrl(slug, 'exports', frame.file)} alt={`Frame at ${frame.t.toFixed(2)} seconds: ${frame.reason}`} loading="lazy" />
          <span>{frame.t.toFixed(2)}s · {frame.reason}</span></button></li>)}</ul></>}
    <h3>Revise at a moment</h3>
    <div className="field-pair">
      <Field label="Output time (s)"><input type="number" min="0" step=".05" value={at} onChange={event => setAt(Number(event.target.value))} /></Field>
      <Field label="Change at this moment"><input value={instruction} maxLength={300} placeholder="For example: cut this sentence, or emphasize the price"
        onChange={event => setInstruction(event.target.value)} /></Field>
    </div>
    <div><Button disabled={dirty || !edit.analysis || instruction.trim().length < 3 || !!action.busy} busy={action.busy === 'revise'}
      onClick={() => void action.run('revise', async () => {
        const result = await api<Proposal>(url + '/revise', 'POST', { revision, at, instruction });
        propose(result, `Revision at ${at.toFixed(2)}s`);
      })}>Propose revision</Button></div>
    {edit.requests.length > 0 && <details><summary>{edit.requests.length} revision request{edit.requests.length === 1 ? '' : 's'}</summary><ul>
      {edit.requests.map((row, index) => <li key={index}>{row.at.toFixed(2)}s · “{row.instruction}” → {row.applied.join('; ') || 'no change'}</li>)}</ul></details>}
  </div>;
}
