import { useState, type ReactNode } from 'react';
import { api, fileUrl, notify, projectPath, titleCase, useQueue, useResource } from './data';
import { Button, Empty, ErrorState, Field, Loading } from './ui';
import { useProductionAction } from './production-v10';

export type Camera = { id: string; title: string; guidance: string; movement: string };
export const useCameras = () => useResource<Camera[]>('/v101/cameras');

export function downloadJson(name: string, data: unknown) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2) + '\n'], { type: 'application/json' }));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function AssetPicker({ label, value, names, change }: { label: string; value: string; names: string[]; change: (value: string) => void }) {
  return <Field label={label}><select value={value} onChange={event => change(event.target.value)}>
    <option value="">Choose a project asset</option>
    {value && !names.includes(value) && <option value={value}>{value} (unavailable)</option>}
    {names.map(name => <option value={name} key={name}>{name}</option>)}
  </select></Field>;
}

interface Measurement {
  source: string; lufs: number | null; true_peak_dbtp: number | null; range_lu: number | null;
  duration: number; silence: { start: number; end: number }[];
}

function LevelsResult({ slug, output }: { slug: string; output: string }) {
  const resource = useResource<Measurement>(projectPath(slug) + '/files/exports/' + encodeURIComponent(output));
  return <Loading {...resource} retry={resource.refresh}>{resource.data && <div className="stack compact">
    <p>{resource.data.source} · {resource.data.duration.toFixed(2)}s analyzed</p>
    <p>{resource.data.lufs?.toFixed(1) ?? 'Unavailable'} LUFS · {resource.data.true_peak_dbtp?.toFixed(1) ?? 'Unavailable'} dBTP</p>
    <details><summary>Measured quiet intervals ({resource.data.silence.length})</summary>
      {resource.data.silence.length ? <ul className="production-evidence">{resource.data.silence.map(row =>
        <li key={row.start}>{row.start.toFixed(3)}s–{row.end.toFixed(3)}s</li>)}</ul> : <p>No intervals matched the threshold.</p>}
    </details>
  </div>}</Loading>;
}

export function FinishingJobs({ slug, operations, title = 'Recent jobs', extra }: { slug: string; operations: string[]; title?: string; extra?: (output: string) => ReactNode }) {
  const rows = useQueue(store => store.jobs).filter(row => row.project === slug && operations.includes(row.spec.operation)).slice(0, 8);
  const action = useProductionAction();
  const [open, setOpen] = useState('');
  return <section className="panel stack compact">
    <h2>{title}</h2>
    {!rows.length && <Empty title="No jobs yet" detail="Results remain with this project after the worker finishes." />}
    {action.error && <ErrorState message={action.error} />}
    {rows.map(row => <div key={row.id} className="production-stage stack compact">
      <div className="section-heading"><strong className="break-all">{row.output}</strong><span className="muted">{titleCase(row.status)}</span></div>
      {row.phase && <p className="muted">{row.phase}</p>}
      {row.status === 'running' && <progress aria-label={'Render progress for ' + row.output} max={1} value={row.progress ?? undefined} />}
      {row.error && <ErrorState message={row.error} />}
      <div className="actions">
        {(row.status === 'queued' || row.status === 'running') && <Button disabled={!!action.busy} onClick={() =>
          void action.run('cancel', async () => { await api('/jobs/' + row.id + '/cancel', 'POST', {}); notify('Job cancelled'); })}>Cancel job</Button>}
        {['failed', 'cancelled'].includes(row.status) && <Button disabled={!!action.busy} onClick={() =>
          void action.run('retry', async () => { await api('/jobs/' + row.id + '/retry', 'POST', {}); notify('Job queued again'); })}>Retry job</Button>}
        {row.status === 'done' && <><Button onClick={() => setOpen(open === row.id ? '' : row.id)}>{open === row.id ? 'Hide result' : 'Open result'}</Button>
          <Button asChild><a href={fileUrl(slug, 'exports', row.output) + '?download=true'}>Download</a></Button></>}
      </div>
      {row.status === 'done' && open === row.id && (row.output.endsWith('.json') ? <LevelsResult slug={slug} output={row.output} />
        : row.output.endsWith('.png') ? <img className="v101-media v101-alpha" src={fileUrl(slug, 'exports', row.output)}
            alt={(row.spec.operation === 'key-v101' ? 'Keyed still ' : 'Composite still ') + row.output} />
        : <video className={'v101-media ' + (row.output.endsWith('.webm') ? 'v101-alpha' : '')} src={fileUrl(slug, 'exports', row.output)}
            controls playsInline preload="metadata" aria-label={'Playback for ' + row.output} />)}
      {row.status === 'done' && open === row.id && extra?.(row.output)}
    </div>)}
  </section>;
}
