import { useState } from 'react';
import { api, notify, projectPath, useQueue, useResource } from './data';
import { Button, ErrorState, Field } from './ui';
import { useProductionAction } from './production-v10';

export type StyleSummary = { slug: string; name: string; revision: number; updated: number };
type Reference = { cuts_per_minute: number; mean_shot_seconds: number; duration: number; pauses: { median: number | null; count: number } | null; color: { luma: number; saturation: number; spread: number } };
type Observation = { file: string; at: number; model: string; description: string; captions: string };
type Measurement = { rights: string; references: Record<string, Reference>; observations: Observation[]; warnings: string[] };
type Profile = StyleSummary & { notes: string; guide: string; history: { revision: number; at: number; reason: string }[] };

const rights = { own: 'I own it', licensed: 'Licensed to me', 'creative-commons': 'Creative Commons', 'public-domain': 'Public domain', permission: 'Written permission' } as const;

export function StyleStudio({ slug, names, styles }: { slug: string; names: string[]; styles: { data?: StyleSummary[]; refresh: () => void } }) {
  const [chosen, setChosen] = useState<string[]>([]);
  const [basis, setBasis] = useState<keyof typeof rights | ''>('');
  const [vision, setVision] = useState(false);
  const [job, setJob] = useState('');
  const [name, setName] = useState('');
  const [notes, setNotes] = useState('');
  const [open, setOpen] = useState('');
  const action = useProductionAction();
  const measuring = useQueue(store => store.jobs).find(row => row.id === job);
  const report = useResource<Measurement>(measuring?.status === 'done' ? projectPath(slug) + '/files/exports/' + encodeURIComponent(measuring.output) : null);
  const listed = styles.data?.find(row => row.slug === open)?.revision;  // refetch whenever the listed revision moves
  const profile = useResource<Profile>(open ? `/auto-styles/${open}?r=${listed ?? 0}` : null);

  return <section className="panel stack compact" aria-labelledby="auto-styles">
    <h2 id="auto-styles">6. Personal editing styles</h2>
    <p className="muted">Measure your own or licensed reference videos. Pacing and colour come from FFmpeg measurements; model notes are labelled inferred. Styles are shared by every project.</p>
    {action.error && <ErrorState message={action.error} />}
    <fieldset className="production-files"><legend>Reference videos</legend>
      {names.map(file => <label key={file} className="check-label"><input type="checkbox" checked={chosen.includes(file)}
        onChange={event => setChosen(event.target.checked ? [...chosen, file] : chosen.filter(row => row !== file))} />{file}</label>)}
    </fieldset>
    <div className="field-pair">
      <Field label="Your right to use them"><select value={basis} onChange={event => setBasis(event.target.value as keyof typeof rights)}>
        <option value="">Choose</option>
        {Object.entries(rights).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></Field>
      <label className="check-label"><input type="checkbox" checked={vision} onChange={event => setVision(event.target.checked)} />Add local vision model notes (Gemma)</label>
    </div>
    <div><Button disabled={!chosen.length || !basis || !!action.busy} busy={action.busy === 'measure'} onClick={() => void action.run('measure', async () => {
      const queued = await api<{ id: string }>(projectPath(slug) + '/auto-styles/measure', 'POST', { references: chosen, rights: basis, vision });
      setJob(queued.id);
      notify('Reference measurement queued');
    })}>Measure references</Button></div>
    {measuring && measuring.status !== 'done' && <p className="muted">{measuring.error ?? measuring.phase ?? measuring.status}</p>}
    {report.data && <div className="stack compact">
      <h3>Measured references</h3>
      <ul>{Object.entries(report.data.references).map(([file, row]) => <li key={file}>
        <strong>{file}</strong>: {row.cuts_per_minute.toFixed(1)} cuts/min, mean shot {row.mean_shot_seconds.toFixed(2)}s,
        {' '}median pause {row.pauses?.median != null ? row.pauses.median.toFixed(2) + 's' : 'none measured'}, luma {row.color.luma.toFixed(0)},
        {' '}saturation {row.color.saturation.toFixed(0)}</li>)}</ul>
      {report.data.observations.map(row => <p key={row.file} className="muted">Inferred by {row.model} at {row.at}s in {row.file}: {row.description} Captions: {row.captions}.</p>)}
      {report.data.warnings.map(text => <p key={text} className="muted">{text}</p>)}
      <div className="field-pair">
        <Field label="Style name"><input value={name} maxLength={60} onChange={event => setName(event.target.value)} /></Field>
        <Field label="Notes"><input value={notes} maxLength={2000} onChange={event => setNotes(event.target.value)} /></Field>
      </div>
      <div><Button variant="primary" disabled={!name.trim() || !!action.busy} onClick={() => void action.run('create', async () => {
        const made = await api<Profile>('/auto-styles', 'POST', { name, notes, project: slug, measurement: measuring?.output });
        styles.refresh(); setOpen(made.slug);
        notify(`Style “${made.name}” saved`);
      })}>Create style from measurements</Button></div>
    </div>}
    {!!styles.data?.length && <Field label="Saved style"><select value={open} onChange={event => { setOpen(event.target.value); styles.refresh(); }}>
      <option value="">Choose a style to review</option>
      {styles.data.map(row => <option key={row.slug} value={row.slug}>{row.name} (revision {row.revision})</option>)}</select></Field>}
    {profile.data && <div className="stack compact">
      <details open><summary>Style guide and editing skill</summary><pre className="auto-guide" tabIndex={0} aria-label="Style guide">{profile.data.guide}</pre></details>
      <div className="actions"><a className="button" download={profile.data.slug + '.md'}
        href={'data:text/markdown;charset=utf-8,' + encodeURIComponent(profile.data.guide)}>Download guide</a></div>
      <h3>Version history</h3>
      <ul>{[...profile.data.history].reverse().map(row => <li key={row.revision} className="actions">
        <span>Revision {row.revision}: {row.reason}</span>
        {row.revision !== profile.data!.revision && <Button variant="ghost" disabled={!!action.busy}
          onClick={() => void action.run('rollback', async () => {
            await api('/auto-styles/' + open + '/rollback', 'POST', { revision: profile.data!.revision, to: row.revision });
            styles.refresh();
            notify(`Rolled back to revision ${row.revision} as a new revision`);
          })}>Roll back</Button>}</li>)}</ul>
    </div>}
  </section>;
}
