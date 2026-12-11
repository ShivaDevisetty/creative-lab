import { useRef, useState } from 'react';
import { ArrowDownToLine } from 'lucide-react';
import { api, fileUrl, notify, titleCase, useQueue, useResource } from './data';
import { ProductionEmpty, productionUrl, useProduction, useProductionAction, type Production, type Result } from './production-v10';
import { Button, ErrorState, Field, Loading, Modal } from './ui';

interface Manifest { snapshot: { text?: string; approval?: unknown }; result?: string; notes?: { line: number; suggestion: string }[] }
type Elements = { base: string; look: string; audio: string; captions: string };
const initial: Elements = { base: '', look: '', audio: '', captions: '' };

export function PreviewGallery({ slug, openPlanner, openEditor }: { slug: string; openPlanner: () => void; openEditor: () => void }) {
  const data = useProduction(slug);
  return <Loading {...data} retry={data.refresh}>{data.data && <Gallery key={slug} slug={slug} data={data.data}
    refresh={data.refresh} openPlanner={openPlanner} openEditor={openEditor} />}</Loading>;
}

function Gallery({ slug, data, refresh, openPlanner, openEditor }: { slug: string; data: Production; refresh: () => void; openPlanner: () => void; openEditor: () => void }) {
  const url = productionUrl(slug);
  const action = useProductionAction();
  const active = data.results.filter(result => result.operation === 'production-v10');
  const choices = active.filter(item => item.status === 'done' && !item.final && !item.stale);
  const videos = choices.filter(item => Boolean(item.range));
  const [group, setGroup] = useState<'all' | 'current' | 'final'>('current');
  const [sync, setSync] = useState(false);
  const [selection, setSelection] = useState<string[]>([]);
  const [note, setNote] = useState('');
  const [marked, mark] = useState('');
  const [approved, approve] = useState<Result>();
  const [timeline, requestTimeline] = useState<Result>();
  const [elements, setElements] = useState<Elements>(initial);
  const [revision, setRevision] = useState({ variant: '', start: 0, end: 1, caption: '', note: '' });
  const players = useRef<Record<string, HTMLVideoElement | null>>({});
  const visible = active.filter(item => group === 'all' || (group === 'final' ? item.final : !item.stale));
  const markedVideo = videos.find(item => item.id === marked);
  const busy = Boolean(action.busy);

  function run(label: string, endpoint: string, body: object, message: string) {
    void action.run(label, async () => {
      await api(url + '/' + endpoint, 'POST', body);
      notify(message);
      refresh();
      if (label === 'note') setNote('');
      if (label === 'approved') approve(undefined);
    });
  }

  function syncPlayers(source: string, play?: boolean) {
    if (!sync || !selection.includes(source)) return;
    const player = players.current[source];
    if (!player) return;
    for (const other of selection) {
      const peer = players.current[other];
      if (other === source || !peer || !Number.isFinite(peer.duration)) continue;
      const target = Math.min(player.currentTime, peer.duration);
      if (Math.abs(peer.currentTime - target) > .16) peer.currentTime = target;
      if (play === true && peer.paused) void peer.play().catch(() => {});
      if (play === false && !peer.paused) peer.pause();
    }
  }

  function choose(id: string) {
    setSelection(items => items.includes(id) ? items.filter(item => item !== id) : [...items.slice(-1), id]);
  }

  function inspect(item: Result) {
    const offset = item.range?.[0] || 0;
    const time = Number(((players.current[item.id]?.currentTime || 0) + offset).toFixed(3));
    const end = item.range?.[1] ?? time + 1;
    mark(item.id);
    setRevision({ variant: item.id, start: Math.max(0, Math.min(time, end - .2)), end: Math.min(end, time + 1), caption: '', note: '' });
  }

  const renderCard = (item: Result) => <PreviewCard key={item.id} slug={slug} item={item} compare={selection.includes(item.id)} select={() => choose(item.id)}
    refPlayer={player => { players.current[item.id] = player; }} onSync={play => syncPlayers(item.id, play)}
    inspect={() => inspect(item)} approve={() => approve(item)} openTimeline={() => requestTimeline(item)}
    cancel={() => void action.run('job', async () => { await api('/jobs/' + item.id + '/cancel', 'POST', {}); refresh(); })}
    retry={() => void action.run('job', async () => { await api('/jobs/' + item.id + '/retry', 'POST', {}); refresh(); })}
    regenerate={() => run('regenerate', 'previews', { revision: item.revision, slot: item.slot }, 'A new version is queued')}
    notes={data.annotations.filter(row => row.variant === item.id)} />;

  if (!active.length) return <ProductionEmpty><Button onClick={openPlanner}>Open production planner</Button></ProductionEmpty>;
  const comparable = selection.map(id => videos.find(item => item.id === id)).filter((item): item is Result => !!item);
  return <div className="stack">
    <div className="panel section-heading production-toolbar">
      <Field label="Show variants"><select value={group} onChange={event => setGroup(event.target.value as typeof group)}>
        <option value="current">Current revision</option><option value="all">All revisions</option><option value="final">Final exports</option>
      </select></Field>
      <div className="actions"><Button onClick={openPlanner}>Production planner</Button><Button onClick={refresh}>Refresh results</Button></div>
    </div>
    {action.error && <ErrorState message={action.error} />}
    {comparable.length === 2 && <section className="panel stack">
      <div className="section-heading"><h2>Side-by-side comparison</h2><label className="check-label">
        <input type="checkbox" checked={sync} onChange={event => setSync(event.target.checked)} /> Synchronize playback
      </label></div>
      <div className="production-variants">{comparable.map(item => <div className="stack compact" key={item.id}>
        <strong>{item.style_name} · Variant {item.slot}</strong>
        <video className="production-player" src={fileUrl(slug, 'exports', item.output)} ref={node => { players.current[item.id] = node; }}
          controls playsInline preload="metadata" aria-label={'Compare ' + item.style_name + ' variant ' + item.slot}
          onPlay={() => syncPlayers(item.id, true)} onPause={() => syncPlayers(item.id, false)} onSeeking={() => syncPlayers(item.id)}
          onTimeUpdate={() => syncPlayers(item.id)} />
        <div className="actions"><Button onClick={() => inspect(item)}>Annotate this time</Button><Button onClick={() => choose(item.id)}>Remove from comparison</Button></div>
      </div>)}</div>
    </section>}
    {markedVideo && <section className="panel stack">
      <div className="section-heading"><h2>Timeline notes</h2><span className="muted">{markedVideo.style_name}</span></div>
      <Field label="Timestamp note"><textarea rows={2} value={note} maxLength={2000} onChange={event => setNote(event.target.value)} /></Field>
      <div><Button disabled={busy || !note.trim()} onClick={() => run('note', 'annotations', {
        variant: marked, text: note,
        time: Math.min(markedVideo.range?.[1] ?? 120, (markedVideo.range?.[0] || 0) + (players.current[marked]?.currentTime || 0)),
      }, 'Annotation saved')}>Save timestamp note</Button></div>
      <details><summary>Revise captions in a selected range</summary><div className="stack compact">
        <div className="field-pair">
          <Field label="Revision start (s)"><input type="number" min={0} step=".1" value={revision.start} onChange={event => setRevision({ ...revision, start: Number(event.target.value) })} /></Field>
          <Field label="Revision end (s)"><input type="number" min={0} step=".1" value={revision.end} onChange={event => setRevision({ ...revision, end: Number(event.target.value) })} /></Field>
        </div>
        <Field label="Replacement caption"><textarea rows={2} value={revision.caption} maxLength={200} onChange={event => setRevision({ ...revision, caption: event.target.value })} /></Field>
        <Field label="Revision reason"><input value={revision.note} maxLength={1000} onChange={event => setRevision({ ...revision, note: event.target.value })} /></Field>
        <div><Button disabled={busy || revision.end <= revision.start} onClick={() => run('revision', 'revise', revision, 'Revised preview queued')}>Render caption revision</Button></div>
      </div></details>
    </section>}
    {videos.length >= 2 && <details className="panel"><summary>Combine compatible variants</summary>
      <div className="stack compact">
        <p className="muted">Choose which preview supplies each part. Production checks source identity, playback timing and frame settings before rendering.</p>
        <div className="field-pair">{([['Base timeline', 'base'], ['Color treatment', 'look'], ['Audio mix', 'audio'], ['Captions', 'captions']] as const)
          .map(([label, key]) => <Field label={label} key={key}>
            <select value={elements[key]} onChange={event => setElements({ ...elements, [key]: event.target.value })}>
              <option value="">Choose a preview</option>{videos.map(item => <option key={item.id} value={item.id}>{item.style_name} · {item.output}</option>)}
            </select>
          </Field>)}</div>
        <div><Button disabled={busy || Object.values(elements).some(value => !value)} onClick={() => run('combine', 'combine', elements, 'Combined preview queued')}>Generate combined preview</Button></div>
      </div>
    </details>}
    {visible.length ? <div className="production-variants">{visible.filter(item => !comparable.some(other => other.id === item.id)).map(renderCard)}</div>
      : <p className="muted">There are no outputs in this view.</p>}
    <Modal open={Boolean(approved)} onOpenChange={open => { if (!open) approve(undefined); }} title="Approve final export?"
      description="Studio will render the approved variant at its saved output settings and preserve previous previews.">
      <Button variant="primary" busy={action.busy === 'approved'} onClick={() => approved && run('approved', 'final',
        { variant: approved.id, approved: true }, 'Approved final export queued')}>Approve and render</Button>
    </Modal>
    <Modal open={Boolean(timeline)} onOpenChange={open => { if (!open) requestTimeline(undefined); }} title="Open variant in Video Editor?"
      description="Studio archives the saved timeline draft before loading this variant.">
      <Button variant="primary" busy={action.busy === 'timeline'} onClick={() => timeline && void action.run('timeline', async () => {
        try {
          await api(url + '/open-timeline', 'POST', { variant: timeline.id, approved: true });
        } catch (error) {
          requestTimeline(undefined);
          throw error;
        }
        requestTimeline(undefined);
        notify('Variant loaded in Video Editor');
        openEditor();
      })}>Load variant timeline</Button>
    </Modal>
  </div>;
}

function PreviewCard({ slug, item, compare, select, refPlayer, onSync, inspect, approve, openTimeline, cancel, retry, regenerate, notes }: {
  slug: string; item: Result; compare: boolean; select: () => void; refPlayer: (video: HTMLVideoElement | null) => void;
  onSync: (play?: boolean) => void; inspect: () => void; approve: () => void; openTimeline: () => void; cancel: () => void; retry: () => void;
  regenerate: () => void; notes: { id: string; time: number; text: string }[];
}) {
  const live = useQueue(state => state.jobs.find(job => job.id === item.id));
  const status = live?.status || item.status;
  const [showManifest, setShowManifest] = useState(false);
  const outputUrl = fileUrl(slug, 'exports', item.output);
  const video = item.output.endsWith('.mp4');
  const writing = /\.(txt|md)$/.test(item.output);
  const info = useResource<Manifest>(showManifest || (writing && status === 'done') ? productionUrl(slug) + '/variant/' + item.id : null);
  return <article className="panel stack compact">
    <div className="section-heading"><h2>{item.final ? 'Final export' : item.style_name ? item.style_name + ' preview' : 'Preview'}{item.slot && !item.final ? ' ' + item.slot : ''}</h2>
      <span className={'pill ' + status}>{titleCase(status)}</span></div>
    <p className="muted production-file-name">{item.output} · Revision {item.revision}{item.stale ? ' · Earlier requirement' : ''}</p>
    {status === 'running' && <><p className="muted">{live?.phase || item.phase || 'Processing'}</p>
      <progress aria-label={'Progress for ' + item.output} max={1} value={live?.progress ?? item.progress ?? undefined} /></>}
    {(live?.error || item.error) && <ErrorState message={live?.error || item.error || ''} />}
    {status === 'done' && <>
      {video ? <video className="production-player" controls playsInline preload="metadata" src={outputUrl} ref={refPlayer}
        aria-label={(item.final ? 'Final video ' : 'Video preview ') + item.output} onPlay={() => onSync(true)} onPause={() => onSync(false)} onSeeking={() => onSync()} />
        : /\.(svg|png)$/.test(item.output) ? <img className="production-image" src={outputUrl} alt={'Rendered artwork for ' + item.title} /> : null}
      {writing && <Loading {...info} retry={info.refresh}>{info.data && <>
        <div className="field-pair"><div><h3>Original</h3><pre>{info.data.snapshot.text}</pre></div>
          <div><h3>Output</h3><pre>{info.data.result}</pre></div></div>
        {(info.data.notes || []).map(row => <p className="muted" key={row.line + row.suggestion}>Line {row.line} · {row.suggestion}</p>)}
      </>}</Loading>}
      <p className="muted">{Object.values(item.engines).map(titleCase).join(' · ')}</p>
      {live?.finished != null && live.started != null && <p className="muted">Worker time {(live.finished - live.started).toFixed(2)}s</p>}
      <div className="actions">
        <Button asChild><a href={outputUrl + '?download=true'}><ArrowDownToLine size={16} aria-hidden />Download</a></Button>
        {!item.final && !item.stale && <><Button variant="primary" onClick={approve}>Approve final</Button>
          {item.editable && <Button onClick={openTimeline}>Open in Video Editor</Button>}
          {video && <><Button onClick={inspect}>Annotate</Button><Button aria-pressed={compare} onClick={select}>Compare variant</Button></>}
          {!item.lineage && !!item.slot && <Button onClick={regenerate}>Regenerate</Button>}</>}
      </div>
    </>}
    {['queued', 'running'].includes(status) && <div><Button onClick={cancel}>Cancel</Button></div>}
    {['failed', 'cancelled'].includes(status) && !item.stale && <div><Button onClick={retry}>Retry</Button></div>}
    <details onToggle={event => setShowManifest(event.currentTarget.open)}><summary>Production manifest</summary>
      <Loading {...info} retry={info.refresh}><pre>{info.data ? JSON.stringify(info.data.snapshot, null, 2) : ''}</pre></Loading>
    </details>
    {!!notes.length && <ul className="production-evidence">{notes.map(note => <li key={note.id}>{note.time.toFixed(2)}s · {note.text}</li>)}</ul>}
  </article>;
}
