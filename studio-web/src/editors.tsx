import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ArrowDown, ArrowUp, Clapperboard, Download, Plus, Save, Trash2 } from 'lucide-react';
import { api, fileUrl, notify, projectPath, titleCase, useResource, type Catalog, type Operations, type Media, type Timeline } from './data';
import { Button, Empty, Field } from './ui';
import { Preview } from './media';
import { EditorPanels } from './editor-panels';
import { Loading } from './ui';

const clipTypes = /\.(mp4|mov|mkv|webm|png|jpe?g|webp)$/i;
const audioTypes = /\.(wav|mp3|m4a|flac|mp4|mov|mkv|webm)$/i;

function AssetSelect({ assets, value, change }: { assets: Media[]; value: string; change: (value: string) => void }) {
  return <select value={value} onChange={event => change(event.target.value)} required>
    <option value="">Choose asset</option>{value && !assets.some(asset => asset.name === value) && <option value={value}>{value} (missing)</option>}
    {assets.map(asset => <option key={asset.name}>{asset.name}</option>)}
  </select>;
}

function Num({ value, change, min = 0, max, step = 'any' }: { value: number; change: (value: number) => void; min?: number; max?: number; step?: number | 'any' }) {
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (input.current && input.current !== document.activeElement) input.current.value = String(value);
  }, [value]);
  return <input ref={input} type="number" defaultValue={value} min={min} max={max} step={step} required
    onChange={event => {
      if (Number.isFinite(event.currentTarget.valueAsNumber)) change(event.currentTarget.valueAsNumber);
    }} />;
}

export function TimelineEditor({ slug, assets, operations, onQueued }: { slug: string; assets: Media[]; operations?: Operations; onQueued: () => void }) {
  const resource = useResource<Timeline>(projectPath(slug) + '/timeline');
  return <Loading {...resource} retry={resource.refresh}>
    {resource.data && <TimelineForm slug={slug} assets={assets} operations={operations} original={resource.data} onQueued={onQueued} />}
  </Loading>;
}

function TimelineForm({ slug, assets, original, operations, onQueued }: {
  slug: string; assets: Media[]; original: Timeline; operations?: Operations; onQueued: () => void;
}) {
  const [value, set] = useState(original);
  const [selected, choose] = useState(0);
  const [busy, setBusy] = useState<'save' | 'render' | ''>('');
  const [output, setOutput] = useState('timeline.mp4');
  const [previewOutput, setPreviewOutput] = useState('range-preview.mp4');
  const [subtitleOutput, setSubtitleOutput] = useState('captions.vtt');
  const [previewStart, setPreviewStart] = useState(0);
  const [previewEnd, setPreviewEnd] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [playhead, setPlayhead] = useState(0);
  const [saved, setSaved] = useState(original);
  const [past, setPast] = useState<Timeline[]>([]);
  const [future, setFuture] = useState<Timeline[]>([]);
  const [extraBusy, setExtraBusy] = useState(false);
  const dragging = useRef<number | null>(null);
  function apply(next: Timeline) {
    setPast(previous => [...previous.slice(-29), value]);
    setFuture([]);
    set(next);
  }
  function undo() {
    if (!past.length) return;
    setFuture(previous => [value, ...previous]);
    set(past[past.length - 1]);
    setPast(previous => previous.slice(0, -1));
    choose(0);
  }
  function redo() {
    if (!future.length) return;
    setPast(previous => [...previous.slice(-29), value]);
    set(future[0]);
    setFuture(previous => previous.slice(1));
    choose(0);
  }
  const [importing, setImporting] = useState(false);
  async function importManifest(file: File) {
    setImporting(true);
    try {
      if (file.size > 2 * 1024 * 1024) throw new Error('Choose a timeline manifest under 2 MiB');
      const data = JSON.parse(await file.text());
      apply(await api<Timeline>(projectPath(slug) + '/timeline/check', 'POST', data));
      choose(0);
      notify('Timeline opened as a draft');
    } catch (error) { notify((error as Error).message, true); }
    finally { setImporting(false); }
  }
  const clips = assets.filter(asset => clipTypes.test(asset.name));
  const audio = assets.filter(asset => audioTypes.test(asset.name));
  const duration = value.clips.reduce((total, clip) => total + clip.duration, 0);
  const current = value.clips[selected];
  const frames = Math.floor(duration * value.fps + 1e-7);
  const rangeEnd = previewEnd || frames;
  const selectedStart = value.clips.slice(0, selected).reduce((total, clip) => total + clip.duration, 0);
  const splitAt = Math.round((playhead - selectedStart) * value.fps) / value.fps;
  const change = <K extends keyof Timeline>(key: K, next: Timeline[K]) => apply({ ...value, [key]: next });
  function scrub(time: number) {
    setPlayhead(time);
    let position = 0;
    const index = value.clips.findIndex(clip => (position += clip.duration) > time);
    if (index >= 0) choose(index);
  }
  async function extra(operation: 'range-preview' | 'subtitle' | 'import') {
    setExtraBusy(true);
    try {
      if (operation === 'import') {
        const data = await api<{ captions: Timeline['captions'] }>(projectPath(slug) + '/captions/' + encodeURIComponent(subtitleOutput));
        change('captions', data.captions);
        notify('Subtitles opened as a draft');
      } else {
        await api(projectPath(slug) + '/timeline', 'PUT', value);
        setSaved(value);
        const params = operation === 'range-preview'
          ? { output: previewOutput, preview_start_frame: previewStart, preview_end_frame: rangeEnd } : { output: subtitleOutput };
        await api(projectPath(slug) + '/jobs', 'POST', { operation, ...params });
        notify(operation === 'range-preview' ? 'Range preview queued' : 'Subtitle export queued');
        onQueued();
      }
    } catch (error) { notify((error as Error).message, true); }
    finally { setExtraBusy(false); }
  }
  function editRow<K extends 'clips' | 'audio' | 'captions' | 'overlays'>(key: K, index: number, row: Timeline[K][number]) {
    change(key, value[key].map((item, i) => i === index ? row : item) as Timeline[K]);
  }
  function remove<K extends 'clips' | 'audio' | 'captions' | 'overlays'>(key: K, index: number) {
    change(key, value[key].filter((_, i) => i !== index) as Timeline[K]);
    if (key === 'clips') choose(0);
  }
  function move(index: number, direction: number) {
    const reordered = [...value.clips];
    [reordered[index], reordered[index + direction]] = [reordered[index + direction], reordered[index]];
    change('clips', reordered);
    choose(index + direction);
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const render = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'render';
    setBusy(render ? 'render' : 'save');
    try {
      await api(projectPath(slug) + '/timeline', 'PUT', value);
      setSaved(value);
      if (render) {
        await api(projectPath(slug) + '/jobs', 'POST', { operation: 'timeline', output });
        notify('Timeline added to the render queue');
        onQueued();
      } else notify('Timeline saved');
    } catch (error) { notify((error as Error).message, true); }
    finally { setBusy(''); }
  }
  function download() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url; link.download = 'timeline.json'; link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <form className="stack" onSubmit={submit}>
    <div className="actions"><Field label="Open timeline manifest (JSON)">
      <input type="file" accept=".json,application/json" disabled={importing || !!busy} onChange={event => {
        const file = event.currentTarget.files?.[0];
        if (file) void importManifest(file);
        event.currentTarget.value = '';
      }} />
    </Field>{importing && <span role="status">Checking manifest…</span>}</div>
    <EditorPanels>
      <div className="preview-stage" aria-label="Clip preview">
        {current?.file ? <Preview key={selected + current.file} name={current.file} url={fileUrl(slug, 'source', current.file)}
          start={current.start + Math.max(0, Math.min(current.duration - 1 / value.fps, playhead - selectedStart)) * (current.speed || 1)}
          end={current.start + current.duration * (current.speed || 1)} /> :
          <Empty title="Clip preview" detail="Add a clip to preview its source and trim." />}
      </div>
      <div className="panel stack compact"><h2>Composition</h2>
        <Field label="Width"><Num value={value.width} change={v => change('width', v)} min={64} max={3840} step={2} /></Field>
        <Field label="Height"><Num value={value.height} change={v => change('height', v)} min={64} max={3840} step={2} /></Field>
        <Field label="Frames per second"><Num value={value.fps} change={v => change('fps', v)} min={12} max={60} step={1} /></Field>
        <Field label="Frame filling"><select value={value.framing} onChange={event => change('framing', event.target.value as Timeline['framing'])}>
          <option value="fit">Fit complete frame</option><option value="fill">Fill with centered crop</option>
        </select></Field>
        <Field label="Color treatment"><select value={value.look} onChange={event => change('look', event.target.value)}>
          {['neutral', 'warm', 'cool', 'monochrome', 'vivid', 'soft'].map(look => <option value={look} key={look}>{titleCase(look)}</option>)}
        </select></Field>
        <div className="muted">{duration.toFixed(2)} s · {value.clips.length} clips</div>
      </div>
    </EditorPanels>
    <section className="panel stack compact">
      <div className="section-heading"><h2>Video clips</h2><Button type="button" disabled={!clips.length || value.clips.length >= 50}
        onClick={() => { change('clips', [...value.clips, { file: clips[0].name, start: 0, duration: 3 }]); choose(value.clips.length); }}><Plus size={16} /> Add clip</Button></div>
      <div className="actions"><Button type="button" disabled={!past.length} onClick={undo}>Undo timeline edit</Button>
        <Button type="button" disabled={!future.length} onClick={redo}>Redo timeline edit</Button>
        <span role="status" className="muted">{saved === value ? 'Timeline saved' : 'Timeline has unsaved changes'}</span></div>
      <div className="field-pair">
        <Field label="Timeline zoom"><input type="range" min="1" max="3" step=".25" value={zoom} onChange={event => setZoom(Number(event.target.value))} /></Field>
        <Field label="Timeline playhead (seconds)"><input type="range" min={0} max={Math.max(duration, .01)} step={1/value.fps} disabled={!duration}
          value={Math.min(duration, playhead)} onChange={event => scrub(Number(event.target.value))} /></Field>
      </div>
      <p className="muted">{Math.min(duration, playhead).toFixed(2)} / {duration.toFixed(2)} s</p>
      <div className="v9-canvas-scroll"><div className="track" style={{ width: zoom * 100 + '%' }} aria-label="Clip order">{value.clips.map((clip, index) => <button type="button" key={index}
        className={index === selected ? 'clip selected' : 'clip'} aria-pressed={index === selected} draggable
        onDragStart={() => { dragging.current = index; }} onDragEnd={() => { dragging.current = null; }} onDragOver={event => event.preventDefault()}
        onDrop={event => { event.preventDefault(); const from = dragging.current; dragging.current = null;
          if (from === null || from === index) return;
          const next = [...value.clips]; const [removed] = next.splice(from, 1); next.splice(index, 0, removed); change('clips', next); choose(index);
        }} style={{ flexGrow: clip.duration }} onClick={() => { choose(index); setPlayhead(value.clips.slice(0, index).reduce((total, row) => total + row.duration, 0)); }}>{clip.file} · {clip.duration}s</button>)}</div></div>
      <div className="actions"><Button type="button" disabled={!current || value.clips.length >= 50} onClick={() => {
        if (current) change('clips', [...value.clips.slice(0,selected+1), { ...current }, ...value.clips.slice(selected+1)]);
      }}>Duplicate selected clip</Button>
      <Button type="button" disabled={!current || value.clips.length >= 50 || splitAt < .2 || current.duration - splitAt < .2} onClick={() => {
        if (!current) return;
        const still = /\.(png|jpe?g|webp)$/i.test(current.file);
        change('clips', [...value.clips.slice(0,selected), { ...current, duration: splitAt },
          { ...current, start: still ? 0 : current.start + splitAt * (current.speed || 1), duration: current.duration - splitAt }, ...value.clips.slice(selected+1)]);
      }}>Split at playhead</Button></div>
      {!value.clips.length && <p className="muted">{clips.length ? 'Add a clip to start your composition.' : 'Import video or still images in Asset Library first.'}</p>}
      {value.clips.map((clip, index) => <div className="stack compact" key={index}><div className="edit-row">
        <Field label={'Clip ' + (index + 1)}><AssetSelect assets={clips} value={clip.file} change={file => editRow('clips', index, { ...clip, file })} /></Field>
        <Field label="Trim start (s)"><Num value={clip.start} change={start => editRow('clips', index, { ...clip, start })} /></Field>
        <Field label="Duration (s)"><Num value={clip.duration} min={.2} max={120} change={duration => editRow('clips', index, { ...clip, duration })} /></Field>
        <div className="actions"><Button type="button" variant="ghost" aria-label="Move clip earlier" disabled={!index} onClick={() => move(index, -1)}><ArrowUp size={16} /></Button>
          <Button type="button" variant="ghost" aria-label="Move clip later" disabled={index === value.clips.length - 1} onClick={() => move(index, 1)}><ArrowDown size={16} /></Button>
          <Button type="button" variant="ghost" aria-label="Remove clip" onClick={() => remove('clips', index)}><Trash2 size={16} /></Button></div>
        </div>
        <details><summary>Clip {index + 1} timing and sound</summary>
          <div className="field-pair"><Field label="Speed"><Num value={clip.speed ?? 1} min={.5} max={2} step={.1}
            change={speed => editRow('clips', index, { ...clip, speed })} /></Field>
          <Field label="Fade (s)"><Num value={clip.fade ?? 0} max={1} step={.05}
            change={fade => editRow('clips', index, { ...clip, fade })} /></Field></div>
          <label className="check-label"><input type="checkbox" checked={clip.keep_audio ?? false}
            onChange={event => editRow('clips', index, { ...clip, keep_audio: event.target.checked })} />Keep original clip audio</label>
        </details>
      </div>)}
    </section>
    <section className="panel stack compact"><div className="section-heading"><h2>Overlay layers</h2>
      <Button type="button" disabled={!clips.length || duration < .2 || value.overlays.length >= 8} onClick={() => change('overlays',
        [...value.overlays, { file: clips[0].name, x: 0, y: 0, width: Math.max(16, Math.floor(value.width / 3)),
          height: Math.max(16, Math.floor(value.height / 3)), offset: 0, duration: Math.min(2, duration), opacity: 1 }])}>
        <Plus size={16} /> Add overlay layer</Button>
    </div>
    {!value.overlays.length && <p className="muted">Place an image or video above the base sequence and render a range to check the composite.</p>}
    {value.overlays.map((layer, index) => <div className="stack compact production-details" key={index}>
      <Field label={'Overlay ' + (index + 1)}><AssetSelect assets={clips} value={layer.file} change={file => editRow('overlays', index, { ...layer, file })} /></Field>
      <div className="field-pair">{([
        ['Overlay x', 'x', 0, 3840, 1], ['Overlay y', 'y', 0, 3840, 1], ['Overlay width', 'width', 16, 3840, 1],
        ['Overlay height', 'height', 16, 3840, 1], ['Overlay start (s)', 'offset', 0, 600, .05],
        ['Overlay length (s)', 'duration', .2, 120, .05], ['Overlay opacity', 'opacity', 0, 1, .05],
      ] as const).map(([label, key, min, max, step]) => <Field label={label} key={key}><Num value={layer[key]} min={min} max={max} step={step}
        change={next => editRow('overlays', index, { ...layer, [key]: next })} /></Field>)}</div>
      <div><Button type="button" onClick={() => remove('overlays', index)}>Remove overlay</Button></div>
    </div>)}
    </section>
    <section className="panel stack compact"><div className="section-heading"><h2>Audio tracks</h2>
      <Button type="button" disabled={!audio.length || value.audio.length >= 16} onClick={() => change('audio', [...value.audio, { file: audio[0].name, offset: 0, gain: 1 }])}><Plus size={16} /> Add track</Button></div>
      {!value.audio.length && <p className="muted">Add tracks for narration, music or sound effects. Enable original clip audio on individual clips when needed.</p>}
      {value.audio.map((track, index) => <div className="edit-row" key={index}>
        <Field label={'Track ' + (index + 1)}><AssetSelect assets={audio} value={track.file} change={file => editRow('audio', index, { ...track, file })} /></Field>
        <Field label="Offset (s)"><Num value={track.offset} max={600} change={offset => editRow('audio', index, { ...track, offset })} /></Field>
        <Field label="Gain"><Num value={track.gain} max={2} change={gain => editRow('audio', index, { ...track, gain })} /></Field>
        <Button type="button" variant="ghost" aria-label="Remove track" onClick={() => remove('audio', index)}><Trash2 size={16} /></Button>
      </div>)}
    </section>
    <section className="panel stack compact"><div className="section-heading"><h2>Captions</h2>
      <Button type="button" disabled={value.captions.length >= 2000} onClick={() => {
        const start = value.captions.at(-1)?.end || 0;
        change('captions', [...value.captions, { start, end: start + 1, text: '' }]);
      }}><Plus size={16} /> Add caption</Button></div>
      <Field label="Caption motion"><select value={value.caption_style} onChange={event => change('caption_style', event.target.value as Timeline['caption_style'])}>
        <option value="plain">Plain subtitles</option><option value="animated">Fade captions</option>
      </select></Field>
      {!value.captions.length && <p className="muted">Add timed captions to burn into the MP4.</p>}
      {value.captions.map((caption, index) => <div className="edit-row" key={index}>
        <Field label={'Caption ' + (index + 1)}><input required maxLength={300} value={caption.text} onChange={event => editRow('captions', index, { ...caption, text: event.target.value })} /></Field>
        <Field label="Start (s)"><Num value={caption.start} max={600} change={start => editRow('captions', index, { ...caption, start })} /></Field>
        <Field label="End (s)"><Num value={caption.end} min={.01} max={600} change={end => editRow('captions', index, { ...caption, end })} /></Field>
        <Button type="button" variant="ghost" aria-label="Remove caption" onClick={() => remove('captions', index)}><Trash2 size={16} /></Button>
      </div>)}
    </section>
    <section className="panel stack compact"><h2>Range preview and subtitles</h2>
      <div className="field-pair">
        <Field label="First preview frame"><input type="number" min={0} step={1} value={previewStart} onChange={event => setPreviewStart(Number(event.target.value))} /></Field>
        <Field label="End preview frame (exclusive)"><input type="number" min={0} step={1} value={rangeEnd} onChange={event => setPreviewEnd(Number(event.target.value))} /></Field>
      </div>
      <Field label="Preview output filename"><input value={previewOutput} onChange={event => setPreviewOutput(event.target.value)} /></Field>
      <div><Button type="button" disabled={extraBusy || !!busy || !previewOutput || !operations?.['range-preview'].available || previewStart < 0 || previewStart >= rangeEnd || rangeEnd > frames} onClick={() => extra('range-preview')}>Render selected range</Button></div>
      <Field label="Subtitle filename"><input value={subtitleOutput} onChange={event => setSubtitleOutput(event.target.value)} /></Field>
      <div className="actions"><Button type="button" disabled={extraBusy || !!busy || !value.captions.length || !subtitleOutput} onClick={() => extra('subtitle')}>Export subtitles</Button>
        <Button type="button" disabled={extraBusy || !!busy || !subtitleOutput} onClick={() => extra('import')}>Import exported subtitles</Button></div>
    </section>
    <div className="panel stack compact"><Field label="Export filename"><input required value={output} onChange={event => setOutput(event.target.value)} /></Field>
      {operations && !operations.timeline.available && <p className="muted">Rendering requires FFmpeg and ffprobe on PATH.</p>}
      <div className="actions"><Button type="submit" value="save" busy={busy === 'save'} disabled={!!busy}><Save size={16} /> Save timeline</Button>
        <Button type="button" onClick={download}><Download size={16} /> Download manifest</Button>
        <Button type="submit" value="render" variant="primary" busy={busy === 'render'} disabled={!!busy || !value.clips.length || !operations?.timeline.available}><Clapperboard size={16} /> Render timeline</Button></div></div>
  </form>;
}

const extensions: Record<string, string> = { logo: '.svg', social: '.svg', motion: '.mp4', master: '.wav', 'audio-extract': '.wav',
  'image-resize': '.png', 'video-trim': '.mp4', 'video-convert': '.mp4', grade: '.mp4', contact: '.jpg', gif: '.gif' };
const labels: Record<string, string> = { logo: 'Geometric logo starter', social: 'Social card', motion: 'Procedural motion',
  master: 'Loudness mastering', 'audio-extract': 'Extract audio', 'image-resize': 'Resize image',
  'video-trim': 'Trim video', 'video-convert': 'Convert video', grade: 'SDR grade', contact: 'Contact sheet', gif: 'Animated GIF' };

export function RenderForm({ slug, options, assets, catalog, operations, onQueued, initialStyle }: {
  slug: string; options: string[]; assets: Media[]; catalog?: Catalog; operations?: Operations; onQueued: () => void; initialStyle?: string;
}) {
  const [operation, setOperation] = useState(options[0]);
  const [output, setOutput] = useState(options[0] + extensions[options[0]]);
  const [source, setSource] = useState('');
  const [style, setStyle] = useState(initialStyle || '');
  const [busy, setBusy] = useState(false);
  const generated = ['logo', 'social', 'motion'].includes(operation);
  const capability = operations?.[operation];
  const resolvedStyle = style || initialStyle || 'hologram';
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const params: Record<string, unknown> = { operation, output };
    for (const key of ['source', 'title', 'subtitle', 'style', 'preset']) if (data.has(key)) params[key] = data.get(key);
    if (!generated) params.source = source;
    for (const key of ['width', 'height', 'start', 'seconds', 'count']) if (data.has(key)) params[key] = Number(data.get(key));
    if (data.has('values')) params.values = String(data.get('values')).trim().split(/[ ,]+/).filter(Boolean).map(Number);
    setBusy(true);
    try { await api(projectPath(slug) + '/jobs', 'POST', params); notify('Added to render queue'); onQueued(); }
    catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  return <form onSubmit={submit} className="panel stack form-panel"><h2>{labels[operation]}</h2>
    {options.length > 1 && <Field label="Operation"><select value={operation} onChange={event => {
      setOperation(event.target.value); setOutput(event.target.value + extensions[event.target.value]);
    }}>{options.map(key => <option key={key} value={key}>{labels[key]}</option>)}</select></Field>}
    {generated ? <Field label={operation === 'logo' ? 'Brand name' : 'Title'}><input name="title" maxLength={operation === 'logo' ? 40 : operation === 'motion' ? 80 : 120} required /></Field> :
      <Field label="Source asset"><AssetSelect assets={assets} value={source} change={setSource} /></Field>}
    {operation === 'social' && <><Field label="Subtitle"><input name="subtitle" maxLength={240} /></Field>
      <Field label="Platform"><select name="preset" defaultValue="instagram-portrait">{Object.entries(catalog?.presets || {}).map(([key, preset]) =>
        <option key={key} value={key}>{titleCase(key)} · {preset.width} × {preset.height}</option>)}</select></Field></>}
    {operation === 'motion' && <><Field label="Motion style"><select name="style" value={resolvedStyle} onChange={event => setStyle(event.target.value)}>
      {catalog?.motion.map(item => <option key={item.id} value={item.id}>{titleCase(item.id || '')}</option>)}</select></Field>
      {catalog?.motion.find(item => item.id === resolvedStyle)?.family === 'chart' && <Field label="Chart values (comma separated)"><input name="values" required placeholder="12, 24, 36" /></Field>}</>}
    {['image-resize', 'video-convert'].includes(operation) && <div className="field-pair">
      <Field label="Width"><input type="number" name="width" min={2} max={4096} step={2} defaultValue={1080} required /></Field>
      <Field label="Height"><input type="number" name="height" min={2} max={4096} step={2} defaultValue={1920} required /></Field></div>}
    {operation === 'video-trim' && <Field label="Trim start (s)"><input type="number" name="start" step="any" min={0} defaultValue={0} required /></Field>}
    {['motion', 'video-trim', 'gif'].includes(operation) && <Field label="Duration (s)"><input type="number" name="seconds" min={1} max={operation === 'motion' ? 30 : 3600} defaultValue={3} required /></Field>}
    {operation === 'contact' && <Field label="Number of frames"><input type="number" name="count" min={1} max={36} defaultValue={9} required /></Field>}
    <Field label="Output filename"><input required value={output} onChange={event => setOutput(event.target.value)} /></Field>
    {capability && !capability.available && <p className="muted">This operation requires {capability.requires.join(' and ')} on PATH.</p>}
    {!generated && !assets.length && <p className="muted">Import a source file in Asset Library to begin.</p>}
    {generated && operation !== 'logo' && !catalog && <p role="status" className="muted">Loading render choices…</p>}
    <div><Button variant="primary" busy={busy} disabled={!capability?.available || (!generated && !assets.length) || (generated && operation !== 'logo' && !catalog)}><Clapperboard size={17} /> Start render</Button></div>
  </form>;
}
