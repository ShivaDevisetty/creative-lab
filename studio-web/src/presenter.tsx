import { useState } from 'react';
import { api, notify, projectPath, useResource } from './data';
import { Button, ErrorState, Field, Loading } from './ui';
import { useProductionAction } from './production-v10';
import { AssetPicker } from './v101-shared';

type Status = { ready: boolean; version?: string; license?: string; remediation?: string | null };
type Correction = { mode: 'keep' | 'remove'; x: number; y: number; w: number; h: number; start: number; end: number };
type Shot = { at: number; shot: 'full' | 'medium' | 'close' | 'custom'; box?: [number, number, number, number] | null };
type Report = {
  summary: { frames: number; with_presenter: number; ms_per_frame: number; flicker_raw: number; flicker: number; median_coverage: number;
    corrections: number; engine: { model: string; license: string } };
  crops?: { canvas: [number, number]; measured: { head_height: number; head_top: number };
    bounds: Record<string, { median: number[]; upscale: number; limited_by_frame: number }> };
};

const video = /\.(mp4|mov|mkv|webm)$/i;
const SHOTS = { full: 'Full body', medium: 'Medium', close: 'Close-up', custom: 'Custom' } as const;
const percent = (value: number) => (value * 100).toFixed(1) + ' %';

export const PRESENTER_OPERATIONS = ['matte-v101', 'behind-v101', 'crops-v101'];

export function PresenterStudio({ slug, names }: { slug: string; names: string[] }) {
  const url = projectPath(slug) + '/finishing-v101';
  const status = useResource<Status>('/presenter/status');
  const action = useProductionAction();
  const [matte, setMatte] = useState({ source: '', strength: .5, edge: 2.5, rights: false });
  const [corrections, setCorrections] = useState<Correction[]>([]);
  const [text, setText] = useState({ text: 'Behind me', font: 'Inter Tight', color: '#FFFFFF', top: .06, height: .36, start: .5, seconds: 4 });
  const [crop, setCrop] = useState<{ aspect: string; transition: number; shots: Shot[] }>({ aspect: '9:16', transition: .6,
    shots: [{ at: 0, shot: 'medium' }, { at: 4, shot: 'close' }, { at: 8, shot: 'full' }] });
  const base = { ...matte, corrections };
  const ready = !!status.data?.ready && !!matte.source && matte.rights && !action.busy;
  function queue(path: string, body: object) {
    void action.run(path, async () => { await api(url + '/' + path, 'POST', body); notify('Presenter job queued'); });
  }
  const setCorrection = (index: number, patch: Partial<Correction>) =>
    setCorrections(corrections.map((row, k) => k === index ? { ...row, ...patch } : row));
  const setShot = (index: number, patch: Partial<Shot>) =>
    setCrop({ ...crop, shots: crop.shots.map((row, k) => k === index ? { ...row, ...patch } : row) });

  return <section className="panel stack compact" aria-label="Presenter segmentation">
    <h2>Presenter segmentation</h2>
    <Loading loading={status.loading} error={status.error} retry={status.refresh}>{status.data && (status.data.ready
      ? <p className="muted">{status.data.version} ({status.data.license}) runs on the CPU. The matte is 192 × 192 and scaled to the frame,
        so fine hair and fast hands stay soft; use corrections for regions it misses. Clips up to 120 seconds.</p>
      : <ErrorState message={status.data.remediation || 'The segmentation model is not ready.'} />)}</Loading>
    <AssetPicker label="Presenter footage" names={names.filter(name => video.test(name))} value={matte.source}
      change={source => setMatte({ ...matte, source, rights: false })} />
    <div className="field-pair">
      <Field label="Temporal stabilisation"><input type="number" min="0" max=".9" step=".05" value={matte.strength}
        onChange={event => setMatte({ ...matte, strength: Number(event.target.value) })} /></Field>
      <Field label="Edge sharpness"><input type="number" min="1" max="6" step=".5" value={matte.edge}
        onChange={event => setMatte({ ...matte, edge: Number(event.target.value) })} /></Field>
    </div>
    <div className="v101-subpanel stack compact">
      <h3>Mask corrections</h3>
      <p className="muted">Force a rectangle into or out of the presenter for a time range. Positions are fractions of the frame (0 to 1).</p>
      {corrections.map((row, k) => <fieldset key={k} className="field-pair">
        <legend>Correction {k + 1}</legend>
        <Field label="Action"><select value={row.mode} onChange={event => setCorrection(k, { mode: event.target.value as Correction['mode'] })}>
          <option value="keep">Keep as presenter</option><option value="remove">Remove from presenter</option></select></Field>
        {(['x', 'y', 'w', 'h'] as const).map(key => <Field key={key} label={{ x: 'Left', y: 'Top', w: 'Width', h: 'Height' }[key]}>
          <input type="number" min="0" max="1" step=".01" value={row[key]} onChange={event => setCorrection(k, { [key]: Number(event.target.value) })} /></Field>)}
        <Field label="From second"><input type="number" min="0" step=".1" value={row.start} onChange={event => setCorrection(k, { start: Number(event.target.value) })} /></Field>
        <Field label="To second"><input type="number" min="0" step=".1" value={row.end} onChange={event => setCorrection(k, { end: Number(event.target.value) })} /></Field>
        <div><Button onClick={() => setCorrections(corrections.filter((_, i) => i !== k))}>Remove correction {k + 1}</Button></div>
      </fieldset>)}
      <div><Button disabled={corrections.length >= 20} onClick={() => setCorrections([...corrections,
        { mode: 'remove', x: 0, y: 0, w: .2, h: .2, start: 0, end: 120 }])}>Add correction</Button></div>
    </div>
    <label className="check-label"><input type="checkbox" checked={matte.rights}
      onChange={event => setMatte({ ...matte, rights: event.target.checked })} />I have the rights to edit this presenter footage</label>
    {action.error && <ErrorState message={action.error} />}
    <div><Button variant="primary" busy={action.busy === 'matte'} disabled={!ready} onClick={() => queue('matte', base)}>Render presenter layer</Button></div>

    <div className="v101-subpanel stack compact">
      <h3>Text behind the presenter</h3>
      <div className="field-pair">
        <Field label="Behind text"><input maxLength={80} value={text.text} onChange={event => setText({ ...text, text: event.target.value })} /></Field>
        <Field label="Font"><select value={text.font} onChange={event => setText({ ...text, font: event.target.value })}>
          {['Inter Tight', 'Inter', 'Impact', 'Georgia', 'Arial'].map(font => <option key={font}>{font}</option>)}</select></Field>
        <Field label="Text color"><input type="color" value={text.color} onChange={event => setText({ ...text, color: event.target.value.toUpperCase() })} /></Field>
        <Field label="Box top"><input type="number" min="0" max=".9" step=".01" value={text.top} onChange={event => setText({ ...text, top: Number(event.target.value) })} /></Field>
        <Field label="Box height"><input type="number" min=".05" max="1" step=".01" value={text.height} onChange={event => setText({ ...text, height: Number(event.target.value) })} /></Field>
        <Field label="Text starts at second"><input type="number" min="0" step=".1" value={text.start} onChange={event => setText({ ...text, start: Number(event.target.value) })} /></Field>
        <Field label="Text seconds"><input type="number" min=".5" max="20" step=".5" value={text.seconds} onChange={event => setText({ ...text, seconds: Number(event.target.value) })} /></Field>
      </div>
      <div><Button busy={action.busy === 'behind'} disabled={!ready || !text.text.trim()} onClick={() => queue('behind', {
        ...base, start: text.start, seconds: text.seconds, box: [.04, text.top, .92, Math.min(text.height, 1 - text.top)],
        component: { kind: 'kinetic', text: text.text.trim(), font: text.font, color: text.color, blur: false } })}>Render text behind presenter</Button></div>
    </div>

    <div className="v101-subpanel stack compact">
      <h3>Measured crops</h3>
      <p className="muted">Shot sizes come from the measured head and body in every frame, smoothed over about a second. With several people the
        highest head is framed; use a custom crop for anyone else.</p>
      <div className="field-pair">
        <Field label="Crop canvas"><select value={crop.aspect} onChange={event => setCrop({ ...crop, aspect: event.target.value })}>
          {['9:16', '4:5', '1:1', '16:9'].map(value => <option key={value}>{value}</option>)}</select></Field>
        <Field label="Transition seconds"><input type="number" min="0" max="2" step=".1" value={crop.transition}
          onChange={event => setCrop({ ...crop, transition: Number(event.target.value) })} /></Field>
      </div>
      {crop.shots.map((row, k) => <fieldset key={k} className="field-pair">
        <legend>Shot {k + 1}</legend>
        <Field label="Starts at second"><input type="number" min="0" step=".5" value={row.at} disabled={k === 0}
          onChange={event => setShot(k, { at: Number(event.target.value) })} /></Field>
        <Field label="Shot size"><select value={row.shot} onChange={event => {
          const shot = event.target.value as Shot['shot'];
          setShot(k, { shot, box: shot === 'custom' ? [.3, .05, .4, .6] : null });
        }}>{Object.entries(SHOTS).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></Field>
        {row.shot === 'custom' && row.box && (['Left', 'Top', 'Width', 'Height'] as const).map((label, i) => <Field key={label} label={'Custom ' + label.toLowerCase()}>
          <input type="number" min="0" max="1" step=".01" value={row.box![i]} onChange={event =>
            setShot(k, { box: row.box!.map((v, j) => j === i ? Number(event.target.value) : v) as Shot['box'] })} /></Field>)}
        {k > 0 && <div><Button onClick={() => setCrop({ ...crop, shots: crop.shots.filter((_, i) => i !== k) })}>Remove shot {k + 1}</Button></div>}
      </fieldset>)}
      <div className="actions">
        <Button disabled={crop.shots.length >= 20} onClick={() => setCrop({ ...crop, shots: [...crop.shots,
          { at: crop.shots[crop.shots.length - 1].at + 4, shot: 'close' }] })}>Add shot</Button>
        <Button busy={action.busy === 'crops'} disabled={!ready} onClick={() => queue('crops', {
          ...base, aspect: crop.aspect, transition: crop.transition,
          shots: crop.shots.map(row => row.shot === 'custom' ? row : { at: row.at, shot: row.shot }) })}>Render crop sequence</Button>
      </div>
    </div>
  </section>;
}

export function PresenterReport({ slug, output }: { slug: string; output: string }) {
  const report = useResource<Report>(PRESENTER_OPERATIONS.some(op => output.startsWith(op + '-'))
    ? projectPath(slug) + '/finishing-v101/report/' + encodeURIComponent(output) : null);
  if (!report.data) return report.error ? <ErrorState message={report.error} retry={report.refresh} /> : null;
  const s = report.data.summary;
  return <section className="stack compact" aria-label={'Presenter measurements for ' + output}>
    <table>
      <caption>Matte measurements</caption>
      <tbody>
        <tr><th scope="row">Frames with a presenter</th><td>{s.with_presenter} of {s.frames}</td></tr>
        <tr><th scope="row">Segmentation speed</th><td>{s.ms_per_frame} ms per frame</td></tr>
        <tr><th scope="row">Frame-to-frame mask change</th><td>{percent(s.flicker_raw)} raw, {percent(s.flicker)} stabilised</td></tr>
        <tr><th scope="row">Median presenter area</th><td>{percent(s.median_coverage)}</td></tr>
        <tr><th scope="row">Corrections applied</th><td>{s.corrections}</td></tr>
        <tr><th scope="row">Model</th><td>{s.engine.model} ({s.engine.license})</td></tr>
      </tbody>
    </table>
    {report.data.crops && <table>
      <caption>Crop bounds (fractions of the source; {report.data.crops.canvas.join(' × ')} canvas)</caption>
      <thead><tr><th scope="col">Shot</th><th scope="col">Left, top, width, height</th><th scope="col">Scale</th><th scope="col">Limited by frame</th></tr></thead>
      <tbody>{Object.entries(report.data.crops.bounds).map(([shot, row]) => <tr key={shot}>
        <th scope="row">{SHOTS[shot as keyof typeof SHOTS] ?? shot}</th><td>{row.median.join(', ')}</td>
        <td>{row.upscale}×{row.upscale > 1.5 ? ' (soft)' : ''}</td><td>{percent(row.limited_by_frame)} of frames</td></tr>)}</tbody>
    </table>}
  </section>;
}
