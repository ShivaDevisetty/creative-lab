import { useState } from 'react';
import { api, fileUrl, notify, projectPath, useResource, type Media } from './data';
import { Button, Empty, ErrorState, Field, Loading, Modal } from './ui';
import { useProductionAction } from './production-v10';
import { AssetPicker, downloadJson, FinishingJobs, useCameras } from './v101-shared';

type PropState = { item: string; owner: string; position: string };
type Shot = {
  frames: number; place: string; action: string; consequence: string; start_pose: string; end_pose: string;
  screen: string; light: string; camera: string; sound: string; props_before: PropState[]; props_after: PropState[];
  footage: string; offset: number;
};
type Reference = { file: string; role: string; label: string; observations: string; provenance: string; source: string; shot: number | null; approved: boolean };
type Film = {
  title: string; idea: string; story: string; goal: string; obstacle: string; response: string; payoff: string;
  style: string; negative: string; seconds: number; fps: number; aspect: string; take: string; references_mode: string;
  audio_mode: string; music: string; narration?: string; media_rights: boolean; shots: Shot[]; references: Reference[];
};
type FilmSave = { revision: number; film: Film; digests: Record<string, string> };
type PromptPack = {
  revision: number; master: string | null; qa: string; problems: string[]; warnings: string[]; handoff_issues: string[];
  references: (Reference & { index: number; sha256?: string })[];
  plate_prompts: { role: string; prompt: string }[]; settings: Record<string, unknown>; shots: string[];
};
const imagePattern = /\.(png|jpe?g|webp)$/i;
const clipPattern = /\.(mp4|mov|mkv|webm)$/i;
const audioPattern = /\.(wav|mp3|m4a|flac)$/i;
const newShot = (fps: number): Shot => ({ frames: fps * 5, place: '', action: '', consequence: '', start_pose: '', end_pose: '', screen: 'neutral',
  light: '', camera: 'pan', sound: '', props_before: [], props_after: [], footage: '', offset: 0 });
const newReference: Reference = { file: '', role: 'opening', label: '', observations: '', provenance: '', source: '', shot: null, approved: false };

const themeFields = [['Title', 'title', 100], ['Story sentence', 'story', 900], ['Goal', 'goal', 200], ['Obstacle', 'obstacle', 200],
  ['Response', 'response', 200], ['Payoff', 'payoff', 200], ['Style bible', 'style', 1300], ['Negative constraints', 'negative', 500]] as const;
const shotFields = [['Location', 'place', 150], ['Shot action', 'action', 400], ['Consequence', 'consequence', 240],
  ['Start pose', 'start_pose', 160], ['End pose', 'end_pose', 160], ['Light and time of day', 'light', 80], ['Sound intent', 'sound', 160]] as const;

export function AnimatedFilm({ slug, assets }: { slug: string; assets: Media[] }) {
  const url = projectPath(slug) + '/film-v101';
  const resource = useResource<FilmSave>(url);
  return <Loading {...resource} retry={resource.refresh}>{resource.data && <FilmEditor key={slug} slug={slug} assets={assets} url={url} initial={resource.data} />}</Loading>;
}

function FilmEditor({ slug, assets, url, initial }: { slug: string; assets: Media[]; url: string; initial: FilmSave }) {
  const [saved, setSaved] = useState(initial);
  const [film, setFilm] = useState(initial.film);
  const [tab, setTab] = useState<'story' | 'references' | 'deliver'>('story');
  const [shotIndex, setShotIndex] = useState(0);
  const [promptPack, setPromptPack] = useState<PromptPack>();
  const [inference, setInference] = useState('');
  const [confirm, setConfirm] = useState(false);
  const [count, setCount] = useState(0);
  const action = useProductionAction();
  const cameras = useCameras();
  const names = assets.map(asset => asset.name);
  const changed = JSON.stringify(saved.film) !== JSON.stringify(film);
  const patch = <K extends keyof Film>(key: K, value: Film[K]) => setFilm(previous => ({ ...previous, [key]: value }));
  const shot = film.shots[shotIndex];
  const priorFrames = film.shots.slice(0, shotIndex).reduce((sum, item) => sum + item.frames, 0);
  const changeShot = (value: Shot) => patch('shots', film.shots.map((item, i) => i === shotIndex ? value : item));
  const changeRef = (index: number, value: Reference) => patch('references', film.references.map((item, i) => i === index ? value : item));
  const ready = saved.revision > 0 && !changed;
  const busy = Boolean(action.busy);

  function outline(local_ai: boolean) {
    void action.run('outline', async () => {
      const result = await api<{ film: Film; inference?: { model: string; metrics: { done_reason: string } } }>(url + '/draft', 'POST',
        { idea: film.idea, seconds: film.seconds, aspect: film.aspect, fps: film.fps, take: film.take, count: count || null, local_ai });
      setFilm(previous => ({ ...previous, shots: result.film.shots, ...(result.inference &&
        { story: result.film.story, goal: result.film.goal, obstacle: result.film.obstacle, response: result.film.response, payoff: result.film.payoff }) }));
      setInference(result.inference ? result.inference.model + ' · ' + result.inference.metrics.done_reason : 'Guided outline');
      setShotIndex(0);
    });
  }
  function render(selected: number | null) {
    void action.run('render', async () => {
      await api(url + '/render', 'POST', { revision: saved.revision, shot: selected, approved: selected === null });
      setConfirm(false);
      notify(selected === null ? 'Film assembly queued' : 'Shot preview queued');
      setTab('deliver');
    });
  }

  return <div className="stack">
    <section className="panel stack compact">
      <div className="section-heading"><h2>Film project</h2><span className="muted">{changed ? 'Unsaved edits' : (saved.revision ? 'Revision ' + saved.revision : 'New film')}</span></div>
      <div className="v101-tabs">
        <Button aria-pressed={tab === 'story'} onClick={() => setTab('story')}>Story and shots</Button>
        <Button aria-pressed={tab === 'references'} onClick={() => setTab('references')}>Character and references</Button>
        <Button aria-pressed={tab === 'deliver'} onClick={() => setTab('deliver')}>Prompts and assembly</Button>
        <Button variant="primary" busy={action.busy === 'save'} disabled={!changed || busy} onClick={() => void action.run('save', async () => {
          const result = await api<FilmSave>(url, 'PUT', { revision: saved.revision, film });
          setSaved(result); setFilm(result.film); setPromptPack(undefined); notify('Film saved');
        })}>Save film</Button>
      </div>
      {action.error && <ErrorState message={action.error} />}
    </section>

    {tab === 'story' && <div className="production-layout">
      <section className="panel stack compact">
        <h2>Story and format</h2>
        <Field label="Film idea"><textarea value={film.idea} maxLength={1800} rows={3} onChange={e => patch('idea', e.target.value)} /></Field>
        <div className="field-pair">
          <Field label="Film duration in seconds"><input type="number" min={1} max={120} step=".1" value={film.seconds} onChange={e => patch('seconds', Number(e.target.value))} /></Field>
          <Field label="Aspect ratio"><select value={film.aspect} onChange={e => patch('aspect', e.target.value)}><option>16:9</option><option>9:16</option><option>1:1</option></select></Field>
          <Field label="Frame rate"><select value={film.fps} onChange={e => patch('fps', Number(e.target.value))}><option>24</option><option>30</option></select></Field>
          <Field label="Filming mode"><select value={film.take} onChange={e => patch('take', e.target.value)}><option value="edited">Edited shots</option><option value="continuous">Continuous take</option></select></Field>
          {!film.shots.length && film.take === 'edited' && <Field label="Outline shot count"><input type="number" min={0} max={24} value={count}
            onChange={e => setCount(Number(e.target.value))} /><small>Leave at zero for an automatic count.</small></Field>}
        </div>
        {!film.shots.length && <div className="actions">
          <Button disabled={busy || !film.idea.trim()} onClick={() => outline(false)}>Create guided outline</Button>
          <Button disabled={busy || !film.idea.trim()} busy={action.busy === 'outline'} onClick={() => outline(true)}>Draft with local model</Button>
        </div>}
        {inference && <p className="muted" role="status">{inference}</p>}
        {themeFields.map(([label, field, limit]) => <Field label={label} key={field}><textarea rows={field === 'style' ? 4 : 2} maxLength={limit}
          value={film[field]} onChange={e => patch(field, e.target.value)} /></Field>)}
      </section>
      <section className="panel stack compact">
        <div className="section-heading"><h2>Shots</h2><Button disabled={busy || film.shots.length >= (film.take === 'continuous' ? 1 : 24)}
          onClick={() => { patch('shots', [...film.shots, newShot(film.fps)]); setShotIndex(film.shots.length); }}>Add shot</Button></div>
        {!shot && <Empty title="No shots yet" detail="Create an outline or add a shot to begin." />}
        {shot && <>
          <Field label="Selected shot"><select value={shotIndex} onChange={e => setShotIndex(Number(e.target.value))}>
            {film.shots.map((item, i) => <option value={i} key={i}>Shot {i + 1}{item.place ? ' · ' + item.place : ''}</option>)}
          </select></Field>
          <p className="muted">{(priorFrames / film.fps).toFixed(2)}–{((priorFrames + shot.frames) / film.fps).toFixed(2)}s ·
            {' '}{film.shots.reduce((sum, item) => sum + item.frames, 0)} total frames</p>
          <div className="field-pair">
            <Field label="Shot length in frames"><input type="number" min={6} max={3600} value={shot.frames} onChange={e => changeShot({ ...shot, frames: Number(e.target.value) })} /></Field>
            <Field label="Cinematic camera"><select value={shot.camera} onChange={e => changeShot({ ...shot, camera: e.target.value })}>
              {(cameras.data || []).map(camera => <option value={camera.id} key={camera.id}>{camera.title}</option>)}
            </select></Field>
            <Field label="Screen direction"><select value={shot.screen} onChange={e => changeShot({ ...shot, screen: e.target.value })}><option>neutral</option><option>left</option><option>right</option></select></Field>
            <AssetPicker label="Imported motion clip" names={names.filter(name => clipPattern.test(name))} value={shot.footage} change={footage => changeShot({ ...shot, footage })} />
            <Field label="Clip offset in seconds"><input type="number" min={0} max={86400} step=".01" value={shot.offset} onChange={e => changeShot({ ...shot, offset: Number(e.target.value) })} /></Field>
          </div>
          <p className="muted">{cameras.data?.find(camera => camera.id === shot.camera)?.guidance}</p>
          {shotFields.map(([label, field, limit]) => <Field label={label} key={field}><input value={shot[field]} maxLength={limit}
            onChange={e => changeShot({ ...shot, [field]: e.target.value })} /></Field>)}
          <details><summary>Prop continuity</summary><div className="stack compact">
            <PropRows title="Before the shot" rows={shot.props_before} change={props_before => changeShot({ ...shot, props_before })} />
            <PropRows title="After the shot" rows={shot.props_after} change={props_after => changeShot({ ...shot, props_after })} />
          </div></details>
          <div className="actions"><Button disabled={busy || !ready || !film.media_rights || !shot.footage} onClick={() => render(shotIndex + 1)}>Render selected shot</Button>
            <Button disabled={busy} onClick={() => { patch('shots', film.shots.filter((_, i) => i !== shotIndex)); setShotIndex(Math.max(0, shotIndex - 1)); }}>Remove shot from draft</Button></div>
        </>}
      </section>
    </div>}

    {tab === 'references' && <section className="panel stack">
      <div className="section-heading"><h2>Reference manifest</h2>
        <Button disabled={film.references.length === 16} onClick={() => patch('references', [...film.references, newReference])}>Add reference</Button>
      </div>
      <Field label="Reference mode"><select value={film.references_mode} onChange={e => patch('references_mode', e.target.value)}>
        <option value="multiple">Separate opening, identity and location references</option><option value="single">One composed opening frame</option>
      </select></Field>
      <p className="muted">Read the original assets here before approving them. Their order becomes the handoff order.</p>
      {film.references.map((ref, i) => <div key={i} className="v101-subpanel stack compact">
        <h3>Reference {i + 1}</h3>
        <div className="field-pair">
          <Field label={'Role for reference ' + (i + 1)}><select value={ref.role} onChange={e => changeRef(i, { ...ref, role: e.target.value, file: '', approved: false })}>
            {['opening', 'closing', 'identity', 'environment', 'vehicle', 'prop', 'style', 'audio'].map(role => <option key={role}>{role}</option>)}
          </select></Field>
          <AssetPicker label={'Asset for reference ' + (i + 1)} names={names.filter(name => (ref.role === 'audio' ? audioPattern : imagePattern).test(name))}
            value={ref.file} change={file => changeRef(i, { ...ref, file, approved: false, observations: '' })} />
          <Field label={'Label for reference ' + (i + 1)}><input value={ref.label} maxLength={100} onChange={e => changeRef(i, { ...ref, label: e.target.value })} /></Field>
          <Field label={'Shot for reference ' + (i + 1)}><select value={ref.shot || ''} onChange={e => changeRef(i, { ...ref, shot: Number(e.target.value) || null, approved: false })}>
            <option value="">All applicable shots</option>{film.shots.map((_, shot) => <option value={shot + 1} key={shot}>Shot {shot + 1}</option>)}
          </select></Field>
          <AssetPicker label={'Original for derivative reference ' + (i + 1)} names={names.filter(name => name !== ref.file)} value={ref.source}
            change={source => changeRef(i, { ...ref, source, approved: false })} />
        </div>
        {ref.file && imagePattern.test(ref.file) && <img className="v101-plate" src={fileUrl(slug, 'source', ref.file)} alt={ref.role + ' reference ' + ref.file} />}
        {ref.file && audioPattern.test(ref.file) && <audio src={fileUrl(slug, 'source', ref.file)} controls preload="metadata" aria-label={ref.file} />}
        <Field label={'Visual observations for reference ' + (i + 1)}><textarea maxLength={1500} rows={2} value={ref.observations}
          onChange={e => changeRef(i, { ...ref, observations: e.target.value, approved: false })} /></Field>
        <Field label={'Rights and provenance for reference ' + (i + 1)}><input maxLength={500} value={ref.provenance}
          onChange={e => changeRef(i, { ...ref, provenance: e.target.value, approved: false })} /></Field>
        <label className="check-label"><input type="checkbox" checked={ref.approved}
          disabled={!ref.file || !ref.provenance.trim() || !ref.observations.trim()} onChange={e => changeRef(i, { ...ref, approved: e.target.checked })} />
          Approve reference {i + 1}</label>
        <div className="actions">
          <Button disabled={i === 0} onClick={() => { const copy = [...film.references]; [copy[i], copy[i - 1]] = [copy[i - 1], copy[i]]; patch('references', copy); }}>Move reference {i + 1} earlier</Button>
          <Button onClick={() => patch('references', film.references.filter((_, index) => index !== i))}>Remove reference {i + 1} from draft</Button>
        </div>
      </div>)}
    </section>}

    {tab === 'deliver' && <div className="production-layout">
      <section className="panel stack compact">
        <h2>Prompt handoff</h2>
        <p className="muted">Prepare the plates and validate continuity. Prompt preparation does not submit a render job.</p>
        <div className="actions"><Button busy={action.busy === 'prompts'} disabled={!ready || busy} onClick={() => void action.run('prompts', async () => {
          setPromptPack(await api<PromptPack>(url + '/prompts'));
        })}>Review prompt package</Button>
          {promptPack && ready && <Button onClick={() => downloadJson('film-prompts-r' + promptPack.revision + '.json', promptPack)}>Download prompt package</Button>}</div>
        {promptPack && ready && <>
          {[...promptPack.problems, ...promptPack.warnings, ...promptPack.handoff_issues].map((item, i) => <p className="muted" key={i}>{item}</p>)}
          {promptPack.plate_prompts.map(item => <details key={item.role}><summary>{item.role} plate prompt</summary><p className="v101-script">{item.prompt}</p></details>)}
          <details><summary>Shot prompts</summary>{promptPack.shots.map((brief, i) => <p className="v101-script" key={i}>{brief}</p>)}</details>
          {promptPack.master && <Field label="Timestamped master prompt"><textarea readOnly value={promptPack.master} rows={8} /></Field>}
          {promptPack.master && <div><Button onClick={() => void action.run('copy', async () => {
            await navigator.clipboard.writeText(promptPack.master || ''); notify('Master prompt copied');
          })}>Copy master prompt</Button></div>}
          <p className="muted">{promptPack.qa}</p>
        </>}
      </section>
      <section className="panel stack compact">
        <h2>Assemble imported footage</h2>
        <p className="muted">FFmpeg joins the motion clips assigned to your saved shots. Camera prompts guide the external footage you import.</p>
        <Field label="Film audio"><select value={film.audio_mode} onChange={e => patch('audio_mode', e.target.value)}>
          <option value="native">Keep clip audio</option><option value="silent">Silent picture</option><option value="native-music">Clip audio with authorized music</option>
        </select></Field>
        {film.audio_mode === 'native-music' && <AssetPicker label="Music track" value={film.music}
          names={names.filter(name => audioPattern.test(name))} change={music => patch('music', music)} />}
        <AssetPicker label="Narration (optional, e.g. rendered in Audio Studio)" value={film.narration ?? ''}
          names={names.filter(name => audioPattern.test(name))} change={narration => patch('narration', narration)} />
        <label className="check-label"><input type="checkbox" checked={film.media_rights} onChange={e => patch('media_rights', e.target.checked)} />
          I have rights to use the assigned film and audio assets</label>
        <div><Button variant="primary" disabled={!ready || busy || !film.media_rights || !film.shots.length || film.shots.some(item => !item.footage)}
          onClick={() => setConfirm(true)}>Approve final assembly</Button></div>
      </section>
    </div>}
    {tab === 'deliver' && <FinishingJobs slug={slug} operations={['film-v101']} title="Film renders" />}
    <Modal open={confirm} onOpenChange={setConfirm} title="Render the approved film?" description="Studio assembles the saved revision and creates a new export.">
      <Button variant="primary" busy={action.busy === 'render'} onClick={() => render(null)}>Render approved film</Button>
    </Modal>
  </div>;
}

function PropRows({ title, rows, change }: { title: string; rows: PropState[]; change: (value: PropState[]) => void }) {
  return <fieldset className="production-files"><legend>{title}</legend>
    {rows.map((entry, i) => <div className="stack compact" key={i}>
      {(['item', 'owner', 'position'] as const).map(key => <Field key={key} label={title + ' · ' + key + ' ' + (i + 1)}>
        <input maxLength={80} value={entry[key]} onChange={e => change(rows.map((row, index) =>
          index === i ? { ...row, [key]: e.target.value } : row))} />
      </Field>)}
      <div><Button onClick={() => change(rows.filter((_, index) => i !== index))}>Remove prop {i + 1}</Button></div>
    </div>)}
    <Button disabled={rows.length === 12} onClick={() => change([...rows, { item: '', owner: '', position: '' }])}>Add prop</Button>
  </fieldset>;
}
