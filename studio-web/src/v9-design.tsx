import { useEffect, useRef, useState, type ReactNode } from 'react';
import { api, fileUrl, notify, projectPath, useResource, useStudio, type Media } from './data';
import { Button, ErrorState, Field, Loading } from './ui';
import { EditorPanels } from './editor-panels';

export type EditorProps = { slug: string; assets: Media[]; onQueued: () => void };
type Kind = 'graphic' | 'storyboard' | 'chart' | 'cues' | 'workflow';
type Shape = { kind: 'rect' | 'ellipse' | 'text' | 'image'; x: number; y: number; width: number; height: number; rotation: number; opacity: number; fill: string; text: string; font_size: number; font: string; file: string };
type Graphic = { version: 1; width: number; height: number; background: string; layers: Shape[] };
type Board = { version: 1; title: string; scenes: { title: string; notes: string; duration: number; image: string }[] };
type Chart = { version: 1; title: string; kind: 'bar' | 'line' | 'donut'; color: string; data: { label: string; value: number }[] };

export function Numeric({ label, value, min, max, step = 1, change }: { label: string; value: number; min: number; max: number; step?: number; change: (v: number) => void }) {
  return <Field label={label}><input type="number" min={min} max={max} step={step} value={value} onChange={event => {
    if (Number.isFinite(event.currentTarget.valueAsNumber)) change(event.currentTarget.valueAsNumber);
  }} /></Field>;
}

export function Asset({ label, assets, value, change }: { label: string; assets: Media[]; value: string; change: (v: string) => void }) {
  return <Field label={label}><select value={value} onChange={event => change(event.target.value)}>
    <option value="">Choose project media</option>{assets.map(asset => <option key={asset.name}>{asset.name}</option>)}</select></Field>;
}

export function replace<T>(rows: T[], index: number, value: T) { return rows.map((row, i) => i === index ? value : row); }
function swap<T>(items: T[], index: number, offset: number) {
  const rows = [...items];
  [rows[index], rows[index + offset]] = [rows[index + offset], rows[index]];
  return rows;
}
const images = (assets: Media[]) => assets.filter(asset => /\.(png|jpe?g|webp)$/i.test(asset.name));

export function useDraft<T>(initial: T, slug: string, kind: Kind, onQueued: () => void) {
  const path = projectPath(slug);
  const [history, set] = useState<{ before: T[]; value: T; after: T[] }>({ before: [], value: initial, after: [] });
  const [saved, setSaved] = useState(initial);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [auto, setAuto] = useState(useStudio.getState().prefs.editor_autosave);
  const [output, setOutput] = useState(kind + (kind === 'cues' ? '.wav' : kind === 'workflow' ? '.json' : '.svg'));
  const dirty = history.value !== saved;
  const change = (value: T) => { setError(''); set(state => ({ before: [...state.before.slice(-29), state.value], value, after: [] })); };
  const undo = () => set(state => state.before.length ? { before: state.before.slice(0, -1), value: state.before[state.before.length - 1], after: [state.value, ...state.after] } : state);
  const redo = () => set(state => state.after.length ? { before: [...state.before, state.value], value: state.after[0], after: state.after.slice(1) } : state);
  async function save(render = false) {
    if (busy) return;
    setBusy(render ? 'render' : 'save');
    setError('');
    try {
      await api(path + '/documents/' + kind, 'PUT', history.value);
      setSaved(history.value);
      if (render) {
        await api(path + '/jobs', 'POST', { operation: kind === 'cues' ? 'sound-cues' : kind, output });
        notify('Added to render queue');
        onQueued();
      }
    } catch (error) { setError((error as Error).message); }
    finally { setBusy(''); }
  }
  useEffect(() => {
    if (!auto || !dirty || busy || error) return;
    const timer = window.setTimeout(() => { void save(); }, 800);
    return () => window.clearTimeout(timer);
  });
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);
  return { value: history.value, change, undo, redo, canUndo: !!history.before.length, canRedo: !!history.after.length,
    dirty, auto, setAuto, output, setOutput, busy, save, error };
}

export function DocumentActions<T>({ draft, label }: { draft: ReturnType<typeof useDraft<T>>; label: string }) {
  return <section className="panel stack compact">
    <div className="actions"><Button disabled={!draft.canUndo} onClick={draft.undo}>Undo</Button><Button disabled={!draft.canRedo} onClick={draft.redo}>Redo</Button>
      <label className="check-label"><input type="checkbox" checked={draft.auto} onChange={event => draft.setAuto(event.target.checked)} /> Autosave</label>
      <span role="status" className="muted">{draft.busy === 'save' ? 'Saving…' : draft.dirty ? 'Unsaved changes' : 'Saved'}</span></div>
    <Field label="Output filename"><input value={draft.output} onChange={event => draft.setOutput(event.target.value)} /></Field>
    {draft.error && <ErrorState message={draft.error} />}
    <div className="actions"><Button busy={draft.busy === 'save'} disabled={!!draft.busy || !draft.dirty} onClick={() => draft.save()}>Save document</Button>
      <Button variant="primary" busy={draft.busy === 'render'} disabled={!!draft.busy || !draft.output.trim()} onClick={() => draft.save(true)}>{label}</Button></div>
  </section>;
}

export function DocumentView<T>({ slug, kind, children }: { slug: string; kind: Kind; children: (initial: T) => ReactNode }) {
  const data = useResource<T>(projectPath(slug) + '/documents/' + kind);
  return <Loading {...data} retry={data.refresh}>{data.data ? children(data.data) : null}</Loading>;
}

export function GraphicStudio(props: EditorProps) {
  return <DocumentView<Graphic> slug={props.slug} kind="graphic">{initial => <GraphicEditor {...props} initial={initial} />}</DocumentView>;
}

function GraphicEditor({ initial, slug, assets, onQueued }: EditorProps & { initial: Graphic }) {
  const draft = useDraft(initial, slug, 'graphic', onQueued);
  const [selected, select] = useState(0);
  const [grid, setGrid] = useState(false);
  const [zoom, setZoom] = useState(1);
  const canvas = useRef<SVGSVGElement>(null);
  const pointer = useRef<{ index: number; x: number; y: number } | null>(null);
  const index = Math.min(selected, draft.value.layers.length - 1);
  const layer = draft.value.layers[index];
  const setLayers = (layers: Shape[]) => draft.change({ ...draft.value, layers });
  const update = (fields: Partial<Shape>) => setLayers(replace(draft.value.layers, index, { ...layer, ...fields }));
  function add(kind: Shape['kind']) {
    const count = draft.value.layers.length;
    const position = 40 + (count % 5) * 36;
    select(count);
    setLayers([...draft.value.layers, { kind, x: position, y: position, width: 240, height: 140, rotation: 0, opacity: 1,
      fill: '#A991FA', text: 'Your headline', font_size: 60, font: 'sans-serif', file: images(assets)[0]?.name || '' }]);
  }
  function location(event: React.PointerEvent) {
    const m = canvas.current?.getScreenCTM();
    return m ? new DOMPoint(event.clientX, event.clientY).matrixTransform(m.inverse()) : new DOMPoint();
  }
  return <div className="stack"><div className="actions">
    {(['text', 'rect', 'ellipse', 'image'] as const).map(kind => <Button key={kind} disabled={draft.value.layers.length >= 80 || (kind === 'image' && !images(assets).length)} onClick={() => add(kind)}>Add {kind === 'rect' ? 'rectangle' : kind}</Button>)}
  </div><EditorPanels>
    <section className="panel stack compact"><div className="section-heading"><h2>Canvas</h2><label className="check-label"><input type="checkbox" checked={grid} onChange={event => setGrid(event.target.checked)} /> Grid</label></div>
      <div className="v9-canvas-scroll" tabIndex={0} role="region" aria-label="Scrollable graphic canvas"><svg ref={canvas} viewBox={'0 0 ' + draft.value.width + ' ' + draft.value.height} className="v9-canvas"
        style={{ width: zoom * 100 + '%' }} role="img" aria-label="Graphic canvas preview">
        <defs><pattern id="design-grid" width={80} height={80} patternUnits="userSpaceOnUse"><path d="M80 0H0V80" fill="none" stroke="#ffffff44" /></pattern></defs>
        <rect width="100%" height="100%" fill={draft.value.background} />
        {grid && <rect width="100%" height="100%" fill="url(#design-grid)" />}
        {draft.value.layers.map((shape, i) => <g key={i} className="v9-draggable" opacity={shape.opacity}
          transform={'rotate(' + shape.rotation + ' ' + (shape.x + shape.width / 2) + ' ' + (shape.y + shape.height / 2) + ')'}
          onPointerDown={event => { if (event.button !== 0) return; const p = location(event); pointer.current = { index: i, x: p.x, y: p.y }; select(i); event.currentTarget.setPointerCapture(event.pointerId); }}
          onPointerCancel={() => { pointer.current = null; }}
          onPointerUp={event => {
            const from = pointer.current;
            pointer.current = null;
            if (from?.index !== i) return;
            const to = location(event);
            const x = Math.max(-4096, Math.min(8192, Math.round(shape.x + to.x - from.x)));
            const y = Math.max(-4096, Math.min(8192, Math.round(shape.y + to.y - from.y)));
            if (x !== shape.x || y !== shape.y) setLayers(replace(draft.value.layers, i, { ...shape, x, y }));
          }}>
          {shape.kind === 'rect' && <rect x={shape.x} y={shape.y} width={shape.width} height={shape.height} fill={shape.fill} />}
          {shape.kind === 'ellipse' && <ellipse cx={shape.x + shape.width / 2} cy={shape.y + shape.height / 2} rx={shape.width / 2} ry={shape.height / 2} fill={shape.fill} />}
          {shape.kind === 'text' && <text x={shape.x} y={shape.y + shape.font_size} fontSize={shape.font_size} fontFamily={shape.font} fill={shape.fill}>{shape.text}</text>}
          {shape.kind === 'image' && shape.file && <image x={shape.x} y={shape.y} width={shape.width} height={shape.height} href={fileUrl(slug, 'source', shape.file)} />}
        </g>)}
      </svg></div>
      <Field label="Canvas zoom"><input type="range" min=".5" max="2.5" step=".1" value={zoom} onChange={event => setZoom(Number(event.target.value))} /></Field>
    </section>
    <section className="panel stack compact"><h2>Properties</h2>
      <div className="field-pair">{(['width', 'height'] as const).map(key => <Numeric key={key} label={'Canvas ' + key} min={64} max={4096} value={draft.value[key]} change={value => draft.change({ ...draft.value, [key]: value })} />)}</div>
      <Field label="Canvas background"><input type="color" value={draft.value.background} onChange={event => draft.change({ ...draft.value, background: event.target.value })} /></Field>
      {layer && <>
        <Field label="Selected layer"><select value={index} onChange={event => select(Number(event.target.value))}>{draft.value.layers.map((row, i) => <option key={i} value={i}>{i+1}. {row.kind}</option>)}</select></Field>
        <div className="actions">
          <Button disabled={index === 0} onClick={() => { setLayers(swap(draft.value.layers, index, -1)); select(index - 1); }}>Send backward</Button>
          <Button disabled={index === draft.value.layers.length - 1} onClick={() => { setLayers(swap(draft.value.layers, index, 1)); select(index + 1); }}>Bring forward</Button>
          <Button onClick={() => setLayers(draft.value.layers.filter((_, i) => i !== index))}>Remove layer</Button>
        </div>
        <div className="field-pair">{(['x', 'y', 'width', 'height', 'rotation', 'opacity'] as const).map(key => <Numeric key={key} label={'Layer ' + key} value={layer[key]}
          min={{ x: -4096, y: -4096, width: 1, height: 1, rotation: -360, opacity: 0 }[key]} max={{ x: 8192, y: 8192, width: 4096, height: 4096, rotation: 360, opacity: 1 }[key]} step={key === 'opacity' ? .05 : 1}
          change={v => update({ [key]: v })} />)}</div>
        {layer.kind !== 'image' && <Field label="Layer color"><input type="color" value={layer.fill} onChange={event => update({ fill: event.target.value })} /></Field>}
        {layer.kind === 'image' && <Asset label="Layer image" assets={images(assets)} value={layer.file} change={file => update({ file })} />}
        {layer.kind === 'text' && <>
          <Field label="Layer text"><input value={layer.text} maxLength={300} onChange={event => update({ text: event.target.value })} /></Field>
          <Numeric label="Font size" min={8} max={384} value={layer.font_size} change={font_size => update({ font_size })} />
          <Field label="Font family"><select value={layer.font} onChange={event => update({ font: event.target.value })}><option>sans-serif</option><option>serif</option><option>monospace</option></select></Field>
        </>}
      </>}
    </section>
  </EditorPanels><DocumentActions draft={draft} label="Render graphic" /></div>;
}

export function StoryboardStudio(props: EditorProps) {
  return <DocumentView<Board> slug={props.slug} kind="storyboard">{initial => <BoardEditor {...props} initial={initial} />}</DocumentView>;
}

function BoardEditor({ initial, slug, assets, onQueued }: EditorProps & { initial: Board }) {
  const draft = useDraft(initial, slug, 'storyboard', onQueued);
  const [source, choose] = useState('');
  const [name, setName] = useState('reference-analysis.json');
  const [busy, setBusy] = useState(false);
  const setScenes = (scenes: Board['scenes']) => draft.change({ ...draft.value, scenes });
  async function analyze(open: boolean) {
    setBusy(true);
    try {
      if (open) {
        const report = await api<{ shots: { start: number; end: number; duration: number }[] }>(projectPath(slug) + '/files/exports/' + encodeURIComponent(name));
        if (!Array.isArray(report.shots)) throw new Error('This export is not a shot report');
        setScenes(report.shots.filter(shot => shot.duration >= .2).slice(0, 30).map((shot, i) => ({ title: 'Shot ' + (i + 1), duration: shot.duration, image: '',
          notes: 'Measured range ' + shot.start + '–' + shot.end + ' s. Review framing, subject and audio manually.' })));
      } else {
        await api(projectPath(slug) + '/jobs', 'POST', { operation: 'reference-analysis', source, output: name });
        notify('Reference analysis queued'); onQueued();
      }
    } catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  return <div className="stack">
    <section className="panel stack compact"><h2>Reference video</h2><p className="muted">Sample visual changes in the first 120 seconds and review suggested cuts.</p>
      <Asset label="Reference video" assets={assets.filter(asset => /\.(mp4|mov|mkv|webm)$/i.test(asset.name))} value={source} change={choose} />
      <Field label="Analysis filename"><input value={name} onChange={event => setName(event.target.value)} /></Field>
      <div className="actions"><Button disabled={busy || !source || !name} onClick={() => analyze(false)}>Analyze reference</Button>
        <Button disabled={busy || !name} onClick={() => analyze(true)}>Load shot report</Button></div></section>
    <Field label="Storyboard title"><input value={draft.value.title} maxLength={100} onChange={event => draft.change({ ...draft.value, title: event.target.value })} /></Field>
    {draft.value.scenes.map((scene, index) => {
      const update = (fields: Partial<typeof scene>) => setScenes(replace(draft.value.scenes, index, { ...scene, ...fields }));
      return <section className="panel stack compact" key={index}><h2>Shot {index+1}</h2>
        <Field label="Shot title"><input value={scene.title} maxLength={100} onChange={event => update({ title: event.target.value })} /></Field>
        <Field label="Shot notes"><textarea rows={3} value={scene.notes} maxLength={1000} onChange={event => update({ notes: event.target.value })} /></Field>
        <Numeric label="Shot duration (seconds)" min={.2} max={120} step={.1} value={scene.duration} change={duration => update({ duration })} />
        <Asset label="Storyboard image" assets={images(assets)} value={scene.image} change={image => update({ image })} />
        {scene.image && <img className="v9-shot" alt={scene.title} src={fileUrl(slug, 'source', scene.image)} />}
        <div className="actions"><Button disabled={!index} onClick={() => setScenes(swap(draft.value.scenes, index, -1))}>Move earlier</Button>
          <Button disabled={index + 1 === draft.value.scenes.length} onClick={() => setScenes(swap(draft.value.scenes, index, 1))}>Move later</Button>
          <Button onClick={() => setScenes(draft.value.scenes.filter((_, i) => i !== index))}>Remove shot</Button></div>
      </section>;
    })}
    <div><Button disabled={draft.value.scenes.length >= 30} onClick={() => setScenes([...draft.value.scenes, { title: 'Shot ' + (draft.value.scenes.length + 1), notes: '', duration: 3, image: '' }])}>Add shot</Button></div>
    <DocumentActions draft={draft} label="Export storyboard" />
  </div>;
}

export function ChartStudio(props: EditorProps) {
  return <DocumentView<Chart> slug={props.slug} kind="chart">{initial => <ChartEditor {...props} initial={initial} />}</DocumentView>;
}

function ChartEditor({ initial, slug, onQueued }: EditorProps & { initial: Chart }) {
  const draft = useDraft(initial, slug, 'chart', onQueued);
  const [preview, setPreview] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);
  async function show() {
    setBusy(true);
    try {
      const response = await fetch('/api' + projectPath(slug) + '/visual-preview/chart', { method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Studio-Request': '1' }, body: JSON.stringify(draft.value) });
      if (!response.ok) throw new Error('Check the chart data and try again');
      setPreview(URL.createObjectURL(await response.blob()));
    } catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  return <div className="stack"><EditorPanels>
    <section className="panel stack compact"><h2>Chart data</h2>
      <Field label="Chart title"><input value={draft.value.title} maxLength={100} onChange={event => draft.change({ ...draft.value, title: event.target.value })} /></Field>
      <Field label="Chart type"><select value={draft.value.kind} onChange={event => draft.change({ ...draft.value, kind: event.target.value as Chart['kind'] })}><option value="bar">Bar</option><option value="line">Line</option><option value="donut">Donut</option></select></Field>
      <Field label="Series color"><input type="color" value={draft.value.color} onChange={event => draft.change({ ...draft.value, color: event.target.value })} /></Field>
      {draft.value.data.map((row, i) => <div className="v9-inline-fields" key={i}>
        <Field label={'Label ' + (i+1)}><input value={row.label} maxLength={40} onChange={event => draft.change({ ...draft.value, data: replace(draft.value.data, i, { ...row, label: event.target.value }) })} /></Field>
        <Numeric label={'Value ' + (i+1)} min={0} max={1e12} step={.01} value={row.value} change={value => draft.change({ ...draft.value, data: replace(draft.value.data, i, { ...row, value }) })} />
        <Button onClick={() => draft.change({ ...draft.value, data: draft.value.data.filter((_, index) => index !== i) })}>Remove</Button></div>)}
      <div className="actions"><Button disabled={draft.value.data.length >= 24} onClick={() => draft.change({ ...draft.value, data: [...draft.value.data, { label: 'Series ' + (draft.value.data.length + 1), value: 0 }] })}>Add data point</Button>
        <Button busy={busy} disabled={!draft.value.data.length} onClick={show}>Preview chart</Button></div>
    </section>
    <section className="panel stack compact"><h2>Chart preview</h2>{preview ? <img src={preview} alt="Rendered chart with values from the chart data fields" /> : <p className="muted">Add data points, then preview the chart.</p>}</section>
  </EditorPanels><DocumentActions draft={draft} label="Render chart" /></div>;
}
