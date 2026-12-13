import { useEffect, useState } from 'react';
import { ImagePlus, Palette, Plus, Save, Trash2 } from 'lucide-react';
import { api, notify, useResource } from './data';
import { Button, Empty, Field, Loading, Modal } from './ui';

type Aspect = '9:16' | '16:9' | '1:1' | '4:5';
export interface BrandKit {
  slug?: string; name: string;
  colors: { primary: string; secondary: string; accent: string; background: string; text: string };
  typography: { heading_font: string; body_font: string; family: 'sans-serif' | 'serif' | 'monospace'; heading_case: 'as written' | 'upper' | 'title'; scale: number };
  style: string; avoid: string;
  captions: { font: string; color: string; highlight: string; outline: string; position: 'lower' | 'middle' | 'upper'; size: number };
  watermark: { enabled: boolean; logo: string; position: 'top-left' | 'top-right' | 'bottom-left' | 'bottom-right'; opacity: number; scale: number };
  narration: { voice: string; speed: number; tone: string };
  logos: string[]; references: string[];
  templates: Record<string, { aspect: Aspect; seconds: number; captions: boolean }>;
}

const blank = (): BrandKit => ({
  name: '', colors: { primary: '#8B5CF6', secondary: '#3B82F6', accent: '#F59E0B', background: '#0D0F1A', text: '#F5F7FF' },
  typography: { heading_font: 'Inter', body_font: 'Inter', family: 'sans-serif', heading_case: 'as written', scale: 1 },
  style: '', avoid: '',
  captions: { font: 'Arial', color: '#FFFFFF', highlight: '#FFD400', outline: '#000000', position: 'lower', size: 1 },
  watermark: { enabled: false, logo: '', position: 'top-right', opacity: .8, scale: .12 },
  narration: { voice: 'af_heart', speed: 1, tone: '' }, logos: [], references: [], templates: {},
});
const platforms: Record<string, string> = { 'instagram-reel': 'Instagram Reel', tiktok: 'TikTok', 'youtube-short': 'YouTube Short',
  youtube: 'YouTube', linkedin: 'LinkedIn', 'instagram-post': 'Instagram post' };
const kitPath = (slug: string) => '/brand-kits/' + encodeURIComponent(slug);

/** Brand kits list: pick one to edit or start a new one. */
export function BrandKits() {
  const kits = useResource<(BrandKit & { slug: string })[]>('/brand-kits');
  const [open, setOpen] = useState<string | null>(null);
  return <section className="panel stack" aria-labelledby="brand-kits-title">
    <div className="row-actions"><h2 id="brand-kits-title">Brand kits</h2>
      <Button onClick={() => setOpen('')}><Plus size={15} aria-hidden /> New brand kit</Button></div>
    <p className="muted">A brand kit keeps logos, colours, fonts, caption and watermark rules, a narration voice, reference media and
      platform templates. Pick it in AI Creative Chat and every image, logo, video, photo animation and reel follows it.</p>
    <Loading loading={kits.loading} error={kits.error} retry={kits.refresh}>
      {kits.data?.length ? <ul className="kit-list">{kits.data.map(kit => <li key={kit.slug}>
        <button type="button" className="kit-row" onClick={() => setOpen(kit.slug)} aria-label={'Edit ' + kit.name}>
          <span className="swatches" aria-hidden>{Object.values(kit.colors).map(color => <i key={color} style={{ background: color }} />)}</span>
          <strong>{kit.name}</strong><span className="muted small">{kit.logos.length} logos · {kit.references.length} references
            {kit.watermark.enabled ? ' · watermark' : ''}</span></button></li>)}</ul>
        : <Empty title="No brand kits yet" detail="Create one to keep your colours, fonts, voice and logos consistent." />}
    </Loading>
    {open !== null && <KitEditor key={open} slug={open} close={() => { setOpen(null); kits.refresh(); }}
      created={slug => { setOpen(slug); kits.refresh(); }} />}
  </section>;
}

function KitEditor({ slug, close, created }: { slug: string; close: () => void; created: (slug: string) => void }) {
  const loaded = useResource<BrandKit>(slug ? kitPath(slug) : null);
  const voices = useResource<{ voices: { id: string; name: string; accent: string; gender: string }[] }>('/narration/status');
  const [kit, setKit] = useState<BrandKit | null>(slug ? null : blank());
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  useEffect(() => { if (loaded.data && !kit) setKit(loaded.data); }, [loaded.data, kit]);
  if (!kit) return <Loading loading={loaded.loading} error={loaded.error} retry={loaded.refresh}><span /></Loading>;
  const set = <K extends keyof BrandKit>(key: K, value: BrandKit[K]) => setKit({ ...kit, [key]: value });
  const part = <K extends 'colors' | 'typography' | 'captions' | 'watermark' | 'narration'>(key: K, change: Partial<BrandKit[K]>) =>
    setKit({ ...kit, [key]: { ...kit[key], ...change } });
  const files = [...new Set([...kit.logos, ...kit.references])];

  async function save() {
    setBusy(true);
    try {
      const body = { ...kit, slug: undefined };
      const saved = await api<BrandKit>(slug ? kitPath(slug) : '/brand-kits', slug ? 'PUT' : 'POST', body);
      notify(slug ? `Saved brand kit ${saved.name}` : `Created ${saved.name}; you can add logos and references now`);
      if (slug) close(); else created(saved.slug!);
    } catch (error) { notify((error as Error).message, true); } finally { setBusy(false); }
  }
  async function upload(file: File, kind: 'logos' | 'references') {
    if (!slug) { notify('Save the kit first, then add files', true); return; }
    const form = new FormData();
    form.append('file', file);
    try {
      const done = await api<{ name: string }>(kitPath(slug) + '/files', 'POST', form);
      setKit(current => current && ({ ...current, [kind]: [...new Set([...current[kind], done.name])] }));
      notify(`Added ${done.name}; save the kit to keep it`);
    } catch (error) { notify((error as Error).message, true); }
  }
  async function remove() {
    setBusy(true);
    try { await api(kitPath(slug), 'DELETE'); notify('Brand kit deleted'); close(); }
    catch (error) { notify((error as Error).message, true); } finally { setBusy(false); setConfirm(false); }
  }
  const color = (group: 'colors' | 'captions', key: string, label: string) =>
    <Field label={label} key={key}><input type="color" value={(kit[group] as Record<string, string>)[key]}
      onChange={event => part(group, { [key]: event.target.value.toUpperCase() } as never)} /></Field>;

  return <form className="stack kit-editor" aria-label={slug ? 'Edit brand kit ' + kit.name : 'New brand kit'}
    onSubmit={event => { event.preventDefault(); void save(); }}>
    <Field label="Brand kit name"><input required maxLength={60} value={kit.name} onChange={event => set('name', event.target.value)} /></Field>
    <fieldset><legend>Colours</legend><div className="kit-grid">
      {color('colors', 'primary', 'Primary')}{color('colors', 'secondary', 'Secondary')}{color('colors', 'accent', 'Accent')}
      {color('colors', 'background', 'Background')}{color('colors', 'text', 'Text')}</div></fieldset>
    <fieldset><legend>Typography</legend><div className="kit-grid">
      <Field label="Heading font"><input value={kit.typography.heading_font} onChange={event => part('typography', { heading_font: event.target.value })} /></Field>
      <Field label="Body font"><input value={kit.typography.body_font} onChange={event => part('typography', { body_font: event.target.value })} /></Field>
      <Field label="Card lettering"><select value={kit.typography.family} onChange={event => part('typography', { family: event.target.value as BrandKit['typography']['family'] })}>
        <option value="sans-serif">Sans serif</option><option value="serif">Serif</option><option value="monospace">Monospace</option></select></Field>
      <Field label="Headings"><select value={kit.typography.heading_case} onChange={event => part('typography', { heading_case: event.target.value as BrandKit['typography']['heading_case'] })}>
        <option value="as written">As written</option><option value="upper">UPPER CASE</option><option value="title">Title Case</option></select></Field>
      <Field label="Text size"><input type="number" min={.7} max={1.5} step={.05} value={kit.typography.scale}
        onChange={event => part('typography', { scale: Number(event.target.value) })} /></Field></div></fieldset>
    <fieldset><legend>Visual style</legend>
      <Field label="Style for generated images and video"><textarea maxLength={300} rows={2} value={kit.style} placeholder="warm natural light, soft film grain, earthy tones"
        onChange={event => set('style', event.target.value)} /></Field>
      <Field label="Avoid in generated images"><input maxLength={300} value={kit.avoid} placeholder="neon colours, cluttered backgrounds"
        onChange={event => set('avoid', event.target.value)} /></Field></fieldset>
    <fieldset><legend>Captions</legend><div className="kit-grid">
      <Field label="Caption font"><input value={kit.captions.font} onChange={event => part('captions', { font: event.target.value })} /></Field>
      {color('captions', 'color', 'Caption colour')}{color('captions', 'highlight', 'Spoken word')}{color('captions', 'outline', 'Outline')}
      <Field label="Caption position"><select value={kit.captions.position} onChange={event => part('captions', { position: event.target.value as BrandKit['captions']['position'] })}>
        <option value="lower">Lower</option><option value="middle">Middle</option><option value="upper">Upper</option></select></Field>
      <Field label="Caption size"><input type="number" min={.6} max={1.6} step={.05} value={kit.captions.size}
        onChange={event => part('captions', { size: Number(event.target.value) })} /></Field></div></fieldset>
    <fieldset><legend>Narration</legend><div className="kit-grid">
      <Field label="Voice"><select value={kit.narration.voice} onChange={event => part('narration', { voice: event.target.value })}>
        {(voices.data?.voices.length ? voices.data.voices : [{ id: kit.narration.voice, name: kit.narration.voice, accent: '', gender: '' }])
          .map(voice => <option key={voice.id} value={voice.id}>{voice.name} {voice.accent && `(${voice.accent}, ${voice.gender})`}</option>)}</select></Field>
      <Field label="Speaking speed"><input type="number" min={.85} max={1.15} step={.01} value={kit.narration.speed}
        onChange={event => part('narration', { speed: Number(event.target.value) })} /></Field>
      <Field label="Tone"><input maxLength={200} value={kit.narration.tone} placeholder="friendly and practical"
        onChange={event => part('narration', { tone: event.target.value })} /></Field></div></fieldset>
    <fieldset><legend>Logos and reference media</legend>
      {!slug && <p className="muted small">Save the kit first, then add files.</p>}
      <div className="row-actions">
        <label className="button ghost"><ImagePlus size={15} aria-hidden /> Add logo
          <input className="visually-hidden" type="file" accept="image/png,image/jpeg,image/webp" disabled={!slug}
            onChange={event => { const file = event.target.files?.[0]; if (file) void upload(file, 'logos'); event.target.value = ''; }} /></label>
        <label className="button ghost"><ImagePlus size={15} aria-hidden /> Add reference
          <input className="visually-hidden" type="file" accept="image/*,video/*" disabled={!slug}
            onChange={event => { const file = event.target.files?.[0]; if (file) void upload(file, 'references'); event.target.value = ''; }} /></label></div>
      {files.length > 0 && <ul className="kit-files">{files.map(name => <li key={name}>
        {/\.(png|jpe?g|webp)$/i.test(name) && <img src={'/api' + kitPath(slug) + '/files/' + encodeURIComponent(name)} alt="" />}
        <span>{name}</span><span className="muted small">{kit.logos.includes(name) ? 'logo' : 'reference'}</span>
        <Button type="button" variant="ghost" aria-label={'Remove ' + name} onClick={() => setKit({ ...kit,
          logos: kit.logos.filter(item => item !== name), references: kit.references.filter(item => item !== name),
          watermark: kit.watermark.logo === name ? { ...kit.watermark, logo: '', enabled: false } : kit.watermark })}><Trash2 size={15} /></Button></li>)}</ul>}
    </fieldset>
    <fieldset><legend>Watermark</legend><div className="kit-grid">
      <label className="check-label"><input type="checkbox" checked={kit.watermark.enabled} disabled={!kit.logos.length}
        onChange={event => part('watermark', { enabled: event.target.checked, logo: kit.watermark.logo || kit.logos[0] || '' })} /> Add the logo to videos</label>
      <Field label="Watermark logo"><select value={kit.watermark.logo} onChange={event => part('watermark', { logo: event.target.value })}>
        <option value="">None</option>{kit.logos.map(name => <option key={name}>{name}</option>)}</select></Field>
      <Field label="Corner"><select value={kit.watermark.position} onChange={event => part('watermark', { position: event.target.value as BrandKit['watermark']['position'] })}>
        <option value="top-left">Top left</option><option value="top-right">Top right</option><option value="bottom-left">Bottom left</option><option value="bottom-right">Bottom right</option></select></Field>
      <Field label="Opacity"><input type="number" min={.1} max={1} step={.05} value={kit.watermark.opacity}
        onChange={event => part('watermark', { opacity: Number(event.target.value) })} /></Field></div></fieldset>
    <fieldset><legend>Platform templates</legend>
      <table className="kit-templates"><thead><tr><th scope="col">Platform</th><th scope="col">Shape</th><th scope="col">Seconds</th></tr></thead>
        <tbody>{Object.entries(platforms).map(([id, label]) => {
          const row = kit.templates[id] || { aspect: '9:16' as Aspect, seconds: 30, captions: true };
          const change = (patch: Partial<typeof row>) => set('templates', { ...kit.templates, [id]: { ...row, ...patch } });
          return <tr key={id}><th scope="row">{label}</th>
            <td><select aria-label={label + ' shape'} value={row.aspect} onChange={event => change({ aspect: event.target.value as Aspect })}>
              {(['9:16', '16:9', '1:1', '4:5'] as const).map(aspect => <option key={aspect}>{aspect}</option>)}</select></td>
            <td><input aria-label={label + ' seconds'} type="number" min={5} max={120} value={row.seconds}
              onChange={event => change({ seconds: Number(event.target.value) })} /></td></tr>;
        })}</tbody></table></fieldset>
    <div className="row-actions">
      <Button type="submit" busy={busy}><Save size={15} aria-hidden /> Save brand kit</Button>
      <Button type="button" variant="ghost" onClick={close}>Close</Button>
      {slug && <Button type="button" variant="ghost" onClick={() => setConfirm(true)}><Trash2 size={15} aria-hidden /> Delete</Button>}
    </div>
    <Modal open={confirm} onOpenChange={setConfirm} title={`Delete ${kit.name}?`} description="The kit and its uploaded logos and references are removed from this computer.">
      <div className="row-actions"><Button type="button" variant="ghost" onClick={() => setConfirm(false)}>Keep it</Button>
        <Button type="button" busy={busy} onClick={() => void remove()}><Trash2 size={15} aria-hidden /> Delete kit</Button></div></Modal>
  </form>;
}

/** The brand kit picker used by the chat composer. */
export function KitPicker({ value, change }: { value: string; change: (slug: string) => void }) {
  const kits = useResource<(BrandKit & { slug: string })[]>('/brand-kits');
  return <label className="field inline"><span><Palette size={14} aria-hidden /> Brand kit</span>
    <select value={value} onChange={event => change(event.target.value)}>
      <option value="">None</option>{kits.data?.map(kit => <option key={kit.slug} value={kit.slug}>{kit.name}</option>)}</select></label>;
}
