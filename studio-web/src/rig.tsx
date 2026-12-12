import { useEffect, useRef, useState } from 'react';
import { api, notify, projectPath, useResource } from './data';
import { Button, ErrorState, Field } from './ui';
import { useProductionAction } from './production-v10';

type Point = [number, number];
type Part = { id: string; parent: string; x: number; y: number; shape: 'polygon' | 'ellipse'; points: Point[]; rx: number; ry: number; cx: number; cy: number; color: string; z: number };
type Key = { t: number; angle: number; dx: number; dy: number; scale: number; points: Point[] | null; ease: 'linear' | 'smooth' | 'hold' };
type Track = { part: string; keys: Key[]; cycle: number | null };
type Contact = { part: string; x: number; y: number; start: number; end: number; every: number | null };
type Spring = { part: string; stiffness: number; damping: number; limit: number };
export type Rig = { name: string; width: number; height: number; seconds: number; fps: number; background: string; parts: Part[]; tracks: Track[]; contacts: Contact[]; springs: Spring[] };
type Frame = Record<string, { m: number[]; points?: Point[] }>;
type Motion = { fps: number; frames: Frame[]; report: { frames: number; travel_px: number[]; contact_windows: number; max_contact_slip_px: number | null } };

const outline = (points: Point[]) => 'M ' + points.map(([x, y]) => `${x} ${y}`).join(' L ') + ' Z';
const parsePoints = (text: string): Point[] => text.trim().split(/\s+/).map(pair => pair.split(',').map(Number) as Point).filter(p => p.length === 2 && p.every(Number.isFinite));
const showPoints = (points: Point[]) => points.map(p => p.join(',')).join(' ');

function Num({ label, value, change, step = 1, min, max }: { label: string; value: number | null; change: (value: number | null) => void; step?: number; min?: number; max?: number }) {
  return <Field label={label}><input type="number" step={step} min={min} max={max} value={value ?? ''} onChange={event => change(event.target.value === '' ? null : Number(event.target.value))} /></Field>;
}

export function RigEditor({ slug }: { slug: string }) {
  const url = projectPath(slug) + '/rig-v101';
  const list = useResource<{ rigs: string[] }>(url);
  const [rig, setRig] = useState<Rig | null>(null);
  const [motion, setMotion] = useState<Motion | null>(null);
  const [error, setError] = useState('');
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [selected, setSelected] = useState('');
  const [format, setFormat] = useState<'webm' | 'mp4'>('webm');
  const [name, setName] = useState('walker');
  const action = useProductionAction();
  const timer = useRef<number>(undefined);

  useEffect(() => {  // re-evaluate shortly after each edit; the server validates and computes every frame
    if (!rig) return;
    const controller = new AbortController();
    const wait = window.setTimeout(() => {
      api<Motion>(url + '/evaluate', 'POST', rig, controller.signal)
        .then(result => { setMotion(result); setError(''); setFrame(f => Math.min(f, result.frames.length - 1)); })
        .catch(e => { if (!controller.signal.aborted) setError(e.message); });
    }, 350);
    return () => { controller.abort(); window.clearTimeout(wait); };
  }, [rig, url]);

  useEffect(() => {
    if (!playing || !motion) return;
    timer.current = window.setInterval(() => setFrame(f => (f + 1) % motion.frames.length), 1000 / motion.fps);
    return () => window.clearInterval(timer.current);
  }, [playing, motion]);

  const update = (change: Partial<Rig>) => setRig(current => current && { ...current, ...change });
  const part = rig?.parts.find(p => p.id === selected);
  const track = rig?.tracks.find(t => t.part === selected);
  const time = motion ? frame / motion.fps : 0;
  const setTrack = (next: Track | null) => rig && update({ tracks: [...rig.tracks.filter(t => t.part !== selected), ...(next ? [next] : [])] });
  const setPart = (next: Partial<Part>) => rig && update({ parts: rig.parts.map(p => p.id === selected ? { ...p, ...next } : p) });

  async function open(name: string) {
    setRig(await api<Rig>(url + '/' + encodeURIComponent(name)));
    setSelected('');
  }
  async function starter(name: string) {
    const start = await api<Rig>('/rig-v101/starter');
    setRig({ ...start, name });
    setSelected('torso');
  }

  return <section className="panel stack compact" aria-label="2D rig">
    <h2>2D rig</h2>
    <p className="muted">Parts hang from joints. Key their angle, offset, scale or outline over time; cycles repeat, contacts keep a point planted and move the character, and springs add follow-through. The preview shows the frames the render will use.</p>
    {action.error && <ErrorState message={action.error} />}
    <div className="field-pair">
      <Field label="Open a saved rig"><select value="" onChange={event => event.target.value && void action.run('open', () => open(event.target.value))}>
        <option value="">Choose…</option>{(list.data?.rigs ?? []).map(name => <option key={name} value={name}>{name}</option>)}</select></Field>
      <Field label="New rig name"><input value={name} pattern="[a-z][a-z0-9-]*" maxLength={24} onChange={event => setName(event.target.value.toLowerCase())} /></Field>
    </div>
    <div className="actions">
      <Button variant="ghost" onClick={() => void action.run('starter', () => starter(name || 'walker'))}>Start from the walking figure</Button>
      <Button disabled={!rig || !!error} busy={action.busy === 'save'} onClick={() => rig && void action.run('save', async () => {
        const saved = await api<{ saved: string }>(url + '/' + rig.name, 'PUT', rig); notify('Saved ' + saved.saved); list.refresh();
      })}>Save rig</Button>
      <Field label="Render as"><select value={format} onChange={event => setFormat(event.target.value as 'webm' | 'mp4')}>
        <option value="webm">WebM with transparency</option><option value="mp4">MP4</option></select></Field>
      <Button disabled={!rig || !list.data?.rigs.includes(rig.name)} busy={action.busy === 'render'} onClick={() => rig && void action.run('render', async () => {
        await api(url + '/render', 'POST', { name: rig.name, format }); notify('Rig render queued');
      })}>Render saved rig</Button>
    </div>
    {error && <ErrorState message={error} />}
    {rig && <>
      <svg role="img" aria-label="Rig preview" viewBox={`0 0 ${rig.width} ${rig.height}`} style={{ width: '100%', maxHeight: 360, background: rig.background || 'repeating-conic-gradient(#ddd 0 25%, #fff 0 50%) 0 0 / 20px 20px' }}>
        {motion && [...rig.parts].sort((a, b) => a.z - b.z).map(p => {
          const pose = motion.frames[frame]?.[p.id];
          if (!pose) return null;
          const transform = `matrix(${pose.m.join(',')})`;
          const stroke = p.id === selected ? { stroke: '#e63946', strokeWidth: 3 } : {};
          return p.shape === 'polygon'
            ? <path key={p.id} d={outline(pose.points ?? p.points)} fill={p.color} transform={transform} onClick={() => setSelected(p.id)} {...stroke} />
            : <ellipse key={p.id} cx={p.cx} cy={p.cy} rx={p.rx} ry={p.ry} fill={p.color} transform={transform} onClick={() => setSelected(p.id)} {...stroke} />;
        })}
      </svg>
      <div className="actions">
        <Button variant="ghost" onClick={() => setPlaying(p => !p)}>{playing ? 'Pause' : 'Play'}</Button>
        <input type="range" aria-label="Preview time" min={0} max={Math.max(0, (motion?.frames.length ?? 1) - 1)} value={frame} onChange={event => { setPlaying(false); setFrame(Number(event.target.value)); }} />
        <span>{time.toFixed(2)} s</span>
      </div>
      {motion && <p className="muted" aria-label="Rig measurements">{motion.report.frames} frames · travel {motion.report.travel_px.map(v => v.toFixed(0)).join(', ')} px
        {motion.report.max_contact_slip_px !== null && ` · planted points slip at most ${motion.report.max_contact_slip_px.toFixed(2)} px over ${motion.report.contact_windows} contacts`}</p>}
      <div className="field-pair">
        <Num label="Width" value={rig.width} change={v => update({ width: v ?? 720 })} min={64} max={1920} />
        <Num label="Height" value={rig.height} change={v => update({ height: v ?? 720 })} min={64} max={1920} />
        <Num label="Seconds" value={rig.seconds} step={.5} change={v => update({ seconds: v ?? 2 })} min={.5} max={20} />
        <Field label="Background"><input value={rig.background} placeholder="transparent" onChange={event => update({ background: event.target.value })} /></Field>
      </div>
      <Field label="Part"><select value={selected} onChange={event => setSelected(event.target.value)}>
        <option value="">Choose a part (or click it)</option>{rig.parts.map(p => <option key={p.id} value={p.id}>{p.id}{p.parent ? ' on ' + p.parent : ''}</option>)}</select></Field>
      <div className="actions">
        <Button variant="ghost" onClick={() => {
          const id = 'part-' + (rig.parts.length + 1);
          update({ parts: [...rig.parts, { id, parent: selected, x: selected ? 0 : rig.width / 2, y: selected ? 40 : rig.height / 2, shape: 'polygon', points: [[-10, 0], [10, 0], [10, 40], [-10, 40]], rx: 20, ry: 20, cx: 0, cy: 0, color: '#e76f51', z: 6 }] });
          setSelected(id);
        }}>Add a part{selected ? ' on ' + selected : ''}</Button>
        {part && <Button variant="ghost" onClick={() => {
          const gone = new Set([part.id]);
          for (let grew = true; grew;) { grew = false; for (const p of rig.parts) if (!gone.has(p.id) && gone.has(p.parent)) { gone.add(p.id); grew = true; } }
          update({ parts: rig.parts.filter(p => !gone.has(p.id)), tracks: rig.tracks.filter(t => !gone.has(t.part)), contacts: rig.contacts.filter(c => !gone.has(c.part)), springs: rig.springs.filter(s => !gone.has(s.part)) });
          setSelected('');
        }}>Remove {part.id} and what hangs from it</Button>}
      </div>
      {part && <fieldset className="production-files rig-fields"><legend>Geometry of {part.id}</legend>
        <div className="field-pair">
          <Field label="Hangs from"><select value={part.parent} onChange={event => setPart({ parent: event.target.value })}>
            <option value="">Nothing (a root)</option>{rig.parts.filter(p => p.id !== part.id).map(p => <option key={p.id} value={p.id}>{p.id}</option>)}</select></Field>
          <Num label="Joint across" value={part.x} change={v => setPart({ x: v ?? 0 })} />
          <Num label="Joint down" value={part.y} change={v => setPart({ y: v ?? 0 })} />
          <Num label="Layer" value={part.z} change={v => setPart({ z: v ?? 0 })} min={-50} max={50} />
          <Field label="Colour"><input type="color" value={part.color} onChange={event => setPart({ color: event.target.value })} /></Field>
        </div>
        {part.shape === 'polygon'
          ? <Field label="Outline points (x,y around the joint)"><input key={part.id + showPoints(part.points)} defaultValue={showPoints(part.points)} onBlur={event => { const points = parsePoints(event.target.value); if (points.length >= 3) setPart({ points }); }} /></Field>
          : <div className="field-pair"><Num label="Width radius" value={part.rx} change={v => setPart({ rx: v ?? 20 })} /><Num label="Height radius" value={part.ry} change={v => setPart({ ry: v ?? 20 })} />
            <Num label="Centre across" value={part.cx} change={v => setPart({ cx: v ?? 0 })} /><Num label="Centre down" value={part.cy} change={v => setPart({ cy: v ?? 0 })} /></div>}
      </fieldset>}
      {part && <fieldset className="production-files rig-fields"><legend>Poses of {part.id}</legend>
        <Num label="Repeat every (s, empty for no cycle)" value={track?.cycle ?? null} step={.25} change={v => setTrack({ part: part.id, keys: track?.keys ?? [{ t: 0, angle: 0, dx: 0, dy: 0, scale: 1, points: null, ease: 'smooth' }], cycle: v })} />
        {(track?.keys ?? []).map((key, k) => <div className="field-pair" key={k}>
          <Num label="At (s)" value={key.t} step={.05} change={v => setTrack({ ...track!, keys: track!.keys.map((x, i) => i === k ? { ...x, t: v ?? 0 } : x) })} />
          <Num label="Angle" value={key.angle} change={v => setTrack({ ...track!, keys: track!.keys.map((x, i) => i === k ? { ...x, angle: v ?? 0 } : x) })} />
          <Num label="Move across" value={key.dx} change={v => setTrack({ ...track!, keys: track!.keys.map((x, i) => i === k ? { ...x, dx: v ?? 0 } : x) })} />
          <Num label="Move down" value={key.dy} change={v => setTrack({ ...track!, keys: track!.keys.map((x, i) => i === k ? { ...x, dy: v ?? 0 } : x) })} />
          <Num label="Scale" value={key.scale} step={.05} change={v => setTrack({ ...track!, keys: track!.keys.map((x, i) => i === k ? { ...x, scale: v ?? 1 } : x) })} />
          <Field label="To the next key"><select value={key.ease} onChange={event => setTrack({ ...track!, keys: track!.keys.map((x, i) => i === k ? { ...x, ease: event.target.value as Key['ease'] } : x) })}>
            <option value="smooth">Ease in and out</option><option value="linear">Even</option><option value="hold">Hold, then jump</option></select></Field>
          {part.shape === 'polygon' && <Field label="Redrawn outline (empty keeps the drawing)"><input defaultValue={key.points ? showPoints(key.points) : ''} onBlur={event => {
            const points = event.target.value.trim() ? parsePoints(event.target.value) : null;
            setTrack({ ...track!, keys: track!.keys.map((x, i) => i === k ? { ...x, points } : x) });
          }} /></Field>}
          <Button variant="ghost" onClick={() => setTrack(track!.keys.length > 1 ? { ...track!, keys: track!.keys.filter((_, i) => i !== k) } : null)}>Remove key</Button>
        </div>)}
        <Button variant="ghost" onClick={() => setTrack({ part: part.id, cycle: track?.cycle ?? null, keys: [...(track?.keys ?? []), { t: Math.round((track?.cycle ? time % track.cycle : time) * 100) / 100, angle: 0, dx: 0, dy: 0, scale: 1, points: null, ease: 'smooth' }] })}>Add a key at {time.toFixed(2)} s</Button>
      </fieldset>}
      <fieldset className="production-files rig-fields"><legend>Contacts and follow-through</legend>
        {rig.contacts.map((c, k) => <div className="field-pair" key={'c' + k}>
          <Field label="Planted part"><select value={c.part} onChange={event => update({ contacts: rig.contacts.map((x, i) => i === k ? { ...x, part: event.target.value } : x) })}>{rig.parts.map(p => <option key={p.id}>{p.id}</option>)}</select></Field>
          {(['x', 'y', 'start', 'end', 'every'] as const).map(field => <Num key={field} label={{ x: 'Point across', y: 'Point down', start: 'From (s)', end: 'To (s)', every: 'Repeat every (s)' }[field]} value={c[field]} step={field === 'x' || field === 'y' ? 1 : .25}
            change={v => update({ contacts: rig.contacts.map((x, i) => i === k ? { ...x, [field]: field === 'every' ? v : v ?? 0 } : x) })} />)}
          <Button variant="ghost" onClick={() => update({ contacts: rig.contacts.filter((_, i) => i !== k) })}>Remove contact</Button>
        </div>)}
        {rig.springs.map((s, k) => <div className="field-pair" key={'s' + k}>
          <Field label="Follow-through part"><select value={s.part} onChange={event => update({ springs: rig.springs.map((x, i) => i === k ? { ...x, part: event.target.value } : x) })}>{rig.parts.filter(p => p.parent).map(p => <option key={p.id}>{p.id}</option>)}</select></Field>
          {(['stiffness', 'damping', 'limit'] as const).map(field => <Num key={field} label={{ stiffness: 'Stiffness', damping: 'Damping', limit: 'Limit (degrees)' }[field]} value={s[field]}
            change={v => update({ springs: rig.springs.map((x, i) => i === k ? { ...x, [field]: v ?? 1 } : x) })} />)}
          <Button variant="ghost" onClick={() => update({ springs: rig.springs.filter((_, i) => i !== k) })}>Remove follow-through</Button>
        </div>)}
        <div className="actions">
          <Button variant="ghost" disabled={!part} onClick={() => part && update({ contacts: [...rig.contacts, { part: part.id, x: 0, y: 0, start: 0, end: Math.min(rig.seconds, .5), every: null }] })}>Plant {part?.id ?? 'a part'}</Button>
          <Button variant="ghost" disabled={!part?.parent} onClick={() => part && update({ springs: [...rig.springs, { part: part.id, stiffness: 80, damping: 6, limit: 45 }] })}>Add follow-through to {part?.id ?? 'a part'}</Button>
        </div>
      </fieldset>
    </>}
  </section>;
}

export function RigReport({ slug, output }: { slug: string; output: string }) {
  const report = useResource<{ frames: number; travel_px: number[]; contact_windows: number; max_contact_slip_px: number | null; render?: { seconds: number; version: string } }>(
    output.startsWith('rig-v101-') ? projectPath(slug) + '/rig-v101-report/' + encodeURIComponent(output) : null);
  if (!report.data) return null;
  const r = report.data;
  return <p className="muted" aria-label={'Rig measurements for ' + output}>{r.frames} frames · travel {r.travel_px.map(v => v.toFixed(0)).join(', ')} px
    {r.max_contact_slip_px !== null && ` · contact slip at most ${r.max_contact_slip_px.toFixed(2)} px`}{r.render && ` · rendered in ${r.render.seconds} s with HyperFrames ${r.render.version}`}</p>;
}
