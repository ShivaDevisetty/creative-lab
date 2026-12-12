import { useState } from 'react';
import { api, notify, projectPath, useResource, type Media } from './data';
import { Button, Empty, ErrorState, Field, Loading } from './ui';
import { useProductionAction } from './production-v10';
import { AssetPicker, downloadJson, FinishingJobs, useCameras } from './v101-shared';
import { PRESENTER_OPERATIONS, PresenterReport, PresenterStudio } from './presenter';
import { RigEditor, RigReport } from './rig';

const stills = /\.(png|jpe?g|webp)$/i;
const video = /\.(mp4|mov|mkv|webm)$/i;

export function FinishingStudio({ slug, assets }: { slug: string; assets: Media[] }) {
  const url = projectPath(slug) + '/finishing-v101';
  const [key, setKey] = useState({ source: '', color: 'green', similarity: .23, softness: .08, despill: true, rights: false });
  const [background, setBackground] = useState('');
  const [aspect, setAspect] = useState('9:16');
  const [camera, setCamera] = useState({ source: '', camera: 'pan', seconds: 3, direction: 'right', strength: .6 });
  const [sound, setSound] = useState({ source: '', threshold: -36, pause: .12 });
  const [tab, setTab] = useState('key');
  const cameras = useCameras();
  const names = assets.map(asset => asset.name);
  const action = useProductionAction();
  const selected = cameras.data?.find(option => option.id === camera.camera);
  function queue(path: string, body: object) {
    void action.run(path, async () => { await api(url + '/' + path, 'POST', body); notify('Finishing job queued'); });
  }

  return <div className="stack">
    <div className="panel v101-tabs">{([['key', 'Green and blue screen'], ['presenter', 'Presenter'], ['camera', 'Camera library'], ['levels', 'Sound measurements'], ['rig', '2D rig']] as const)
      .map(([id, label]) => <Button key={id} aria-pressed={tab === id} onClick={() => setTab(id)}>{label}</Button>)}</div>
    {action.error && <ErrorState message={action.error} />}
    <div className="production-layout">
      {tab === 'key' && <section className="panel stack compact">
        <h2>Chroma key</h2>
        <p className="muted">Render an RGBA PNG from a still or transparent WebM from a clip up to 45 seconds. Source files stay intact.</p>
        <AssetPicker label="Chroma source" names={names.filter(name => stills.test(name) || video.test(name))}
          value={key.source} change={source => { setKey({ ...key, source, rights: false }); if (source === background) setBackground(''); }} />
        <div className="field-pair">
          <Field label="Key color"><select value={key.color} onChange={event => setKey({ ...key, color: event.target.value })}><option value="green">Green</option><option value="blue">Blue</option></select></Field>
          <Field label="Key similarity"><input type="number" min=".01" max=".65" step=".01" value={key.similarity}
            onChange={event => setKey({ ...key, similarity: Number(event.target.value) })} /></Field>
          <Field label="Edge softness"><input type="number" min="0" max=".35" step=".01" value={key.softness}
            onChange={event => setKey({ ...key, softness: Number(event.target.value) })} /></Field>
        </div>
        <label className="check-label"><input type="checkbox" checked={key.despill}
          onChange={event => setKey({ ...key, despill: event.target.checked })} />Reduce key-color spill</label>
        <label className="check-label"><input type="checkbox" checked={key.rights}
          onChange={event => setKey({ ...key, rights: event.target.checked })} />I have the rights to composite this source</label>
        <div><Button variant="primary" busy={action.busy === 'key'} disabled={!!action.busy || !key.source || !key.rights}
          onClick={() => queue('key', key)}>Render transparent asset</Button></div>
        <div className="v101-subpanel stack compact">
          <h3>Replace background</h3>
          <AssetPicker label="Replacement background" names={names.filter(name => stills.test(name) && name !== key.source)}
            value={background} change={name => { setBackground(name); setKey({ ...key, rights: false }); }} />
          <Field label="Composite canvas"><select value={aspect} onChange={event => setAspect(event.target.value)}>
            <option>9:16</option><option>16:9</option><option>1:1</option>
          </select></Field>
          {!!background && <p className="muted">Confirm usage rights for the foreground and background above.</p>}
          <div><Button busy={action.busy === 'composite'} disabled={!!action.busy || !key.source || !background || !key.rights}
            onClick={() => queue('composite', { ...key, background, aspect })}>Render composite</Button></div>
        </div>
      </section>}
      {tab === 'camera' && <section className="panel stack compact">
        <h2>Camera library</h2>
        <AssetPicker label="Camera test plate" names={names.filter(name => stills.test(name))} value={camera.source}
          change={source => setCamera({ ...camera, source })} />
        <div className="field-pair">
          <Field label="Camera test preset"><select value={camera.camera} onChange={event => setCamera({ ...camera, camera: event.target.value })}>
            {cameras.data?.map(option => <option value={option.id} key={option.id}>{option.title}</option>)}
          </select></Field>
          <Field label="Test duration in seconds"><input type="number" min={1} max={12} value={camera.seconds}
            onChange={event => setCamera({ ...camera, seconds: Number(event.target.value) })} /></Field>
          <Field label="Movement direction"><select value={camera.direction} onChange={event => setCamera({ ...camera, direction: event.target.value })}>
            <option value="right">Right</option><option value="left">Left</option>
          </select></Field>
          <Field label="Movement strength"><input type="range" min=".1" max="1" step=".05" value={camera.strength}
            onChange={event => setCamera({ ...camera, strength: Number(event.target.value) })} /></Field>
        </div>
        <p>{selected?.guidance}</p>
        <p className="muted">{selected?.movement === 'fixed' ? 'Framing test from a drawn viewpoint. Supply separately drawn views to depict a real camera arc.' : '2D plate movement only. A still cannot demonstrate actor motion or a new physical viewpoint.'}</p>
        {cameras.error && <ErrorState message={cameras.error} retry={cameras.refresh} />}
        <div><Button variant="primary" busy={action.busy === 'camera'} disabled={!!action.busy || !camera.source || !selected}
          onClick={() => queue('camera', camera)}>Render camera test</Button></div>
      </section>}
      {tab === 'levels' && <section className="panel stack compact">
        <h2>Sound measurements</h2>
        <p className="muted">Measure integrated loudness, true peak and quiet intervals before deciding what to trim.</p>
        <AssetPicker label="Sound measurement source"
          names={names.filter(name => video.test(name) || /\.(wav|mp3|m4a|flac)$/i.test(name))}
          value={sound.source} change={source => setSound({ ...sound, source })} />
        <div className="field-pair">
          <Field label="Silence threshold in dB"><input type="number" min={-70} max={-12} value={sound.threshold}
            onChange={event => setSound({ ...sound, threshold: Number(event.target.value) })} /></Field>
          <Field label="Minimum silence in seconds"><input type="number" min=".06" max="4" step=".01" value={sound.pause}
            onChange={event => setSound({ ...sound, pause: Number(event.target.value) })} /></Field>
        </div>
        <div><Button variant="primary" busy={action.busy === 'levels'} disabled={!!action.busy || !sound.source}
          onClick={() => queue('levels', sound)}>Measure sound</Button></div>
      </section>}
      {tab === 'presenter' && <PresenterStudio slug={slug} names={names} />}
      {tab === 'rig' && <RigEditor slug={slug} />}
      <FinishingJobs slug={slug} operations={tab === 'key' ? ['key-v101', 'composite-v101'] : tab === 'presenter' ? PRESENTER_OPERATIONS : [tab + '-v101']}
        extra={output => tab === 'rig' ? <RigReport slug={slug} output={output} /> : <PresenterReport slug={slug} output={output} />} />
    </div>
  </div>;
}

type Cohort = {
  videos: { id: string; title: string; seconds: number; published: string; value: number; views: number | null; likes: number | null }[];
  summary: { minimum: number; median: number; maximum: number; n: number };
  opening_evidence: { video: string; text: string; at: number | null }[];
  transcript_coverage: number; question_openings: number;
};
type Edit = { id: string; video_id: string; original: string; text: string; source: string };
type Audit = { revision: number; edits: Edit[]; report: {
  provenance: string; source: string; metric: string; group: Record<string, string | number>;
  imported: number; matched: number; middle: number; missing_rank_metric: number; missing: Record<string, number>;
  limitations: string[]; lower: Cohort; higher: Cohort; videos: { id: string; title: string; transcript?: string; segments: { text: string }[] }[];
} | null };

export function StoryAudit({ slug }: { slug: string }) {
  const url = projectPath(slug) + '/story-audit-v101';
  const status = useResource<Audit>(url);
  return <Loading {...status} retry={status.refresh}>{status.data && <AuditEditor key={slug} initial={status.data} url={url} />}</Loading>;
}

function AuditEditor({ initial, url }: { initial: Audit; url: string }) {
  const [saved, setSaved] = useState(initial);
  const [dataset, setDataset] = useState('');
  const [encoding, setEncoding] = useState('csv');
  const [provenance, setProvenance] = useState('synthetic');
  const [source, setSource] = useState('');
  const [metric, setMetric] = useState('views');
  const [count, setCount] = useState(3);
  const [filters, setFilters] = useState({ platform: '', channel: '', topic: '', format: '', after: '', before: '' });
  const [days, setDays] = useState('');
  const [min, setMin] = useState('');
  const [max, setMax] = useState('');
  const [videoId, setVideo] = useState('');
  const [edit, setEdit] = useState('');
  const action = useProductionAction();
  const report = saved.report;
  const selected = report?.videos.find(row => row.id === videoId);
  const original = selected?.transcript || selected?.segments.map(segment => segment.text).join('\n') || '';
  const hasPending = !!action.busy;

  function compare() {
    void action.run('compare', async () => {
      const data = await api<Audit>(url, 'POST', { dataset, encoding, provenance, source_label: source, metric, cohort_size: count,
        ...filters, after: filters.after || null, before: filters.before || null,
        observation_days: days ? Number(days) : null, length_min: min ? Number(min) : null, length_max: max ? Number(max) : null });
      setSaved(data); setVideo(''); setEdit(''); notify('Audit saved');
    });
  }

  function saveEdit(local_ai: boolean) {
    void action.run('edit', async () => {
      const data = await api<Audit>(url + '/edits', 'POST', { revision: saved.revision, video_id: videoId, text: edit, local_ai });
      setSaved(data); setEdit(data.edits.at(-1)?.text || ''); notify('Script revision saved');
    });
  }

  return <div className="stack">
    {action.error && <ErrorState message={action.error} />}
    <section className="panel stack compact">
      <div className="section-heading"><h2>Import comparable videos</h2>{saved.revision > 0 && <span className="muted">Saved audit {saved.revision}</span>}</div>
      <p className="muted">Compare one platform, channel, topic, format and observation window. Add transcripts for evidence about opening lines.</p>
      <div className="field-pair">
        <Field label="Dataset format"><select value={encoding} onChange={event => setEncoding(event.target.value)}><option value="csv">CSV</option><option value="json">JSON</option></select></Field>
        <Field label="Dataset provenance"><select value={provenance} onChange={event => setProvenance(event.target.value)}>
          <option value="synthetic">Synthetic fixture</option><option value="authorized">Authorized export</option>
        </select></Field>
        <Field label="Dataset source label"><input value={source} maxLength={200} onChange={event => setSource(event.target.value)} /></Field>
        <Field label="Analytics file"><input type="file" accept=".csv,.json" onChange={event => {
          const file = event.currentTarget.files?.[0];
          if (file) void action.run('read', async () => {
            if (file.size > 500000) throw new Error('Choose an analytics export of at most 500 KB.');
            setEncoding(file.name.toLowerCase().endsWith('.json') ? 'json' : 'csv');
            setDataset(await file.text()); setSource(file.name);
          });
          event.currentTarget.value = '';
        }} /></Field>
      </div>
      <Field label="Analytics data"><textarea rows={5} value={dataset} maxLength={500000} onChange={event => setDataset(event.target.value)} /></Field>
      <details><summary>Filters and cohort settings</summary><div className="field-pair v101-subpanel">
        {(['platform', 'channel', 'topic', 'format', 'after', 'before'] as const).map(key => <Field key={key}
          label={key === 'after' ? 'Published from' : key === 'before' ? 'Published through' : 'Filter ' + key}>
          <input type={['after', 'before'].includes(key) ? 'date' : 'text'} value={filters[key]}
            onChange={event => setFilters({ ...filters, [key]: event.target.value })} />
        </Field>)}
        <Field label="Observation days"><input type="number" min={1} max={730} value={days} onChange={event => setDays(event.target.value)} /></Field>
        <Field label="Minimum clip length"><input type="number" min={0} step=".1" value={min} onChange={event => setMin(event.target.value)} /></Field>
        <Field label="Maximum clip length"><input type="number" min={.1} step=".1" value={max} onChange={event => setMax(event.target.value)} /></Field>
        <Field label="Ranking metric"><select value={metric} onChange={event => setMetric(event.target.value)}>
          <option value="views">Views</option><option value="likes_per_view">Likes per view</option>
          <option value="average_seconds">Average seconds viewed</option><option value="completion">Completion ratio</option>
        </select></Field>
        <Field label="Maximum videos per cohort"><input type="number" min={2} max={30} value={count} onChange={event => setCount(Number(event.target.value))} /></Field>
      </div></details>
      <div className="actions"><Button variant="primary" disabled={hasPending || !dataset.trim() || !source.trim()}
        busy={action.busy === 'compare'} onClick={compare}>Run story audit</Button>
        {report && <Button onClick={() => downloadJson('story-audit-r' + saved.revision + '.json', saved)}>Download audit</Button>}
      </div>
    </section>
    {!report && <Empty title="No saved audit" detail="Import analytics and run a comparison to view the evidence and edit a script." />}
    {report && <>
      <section className="panel stack compact">
        <h2>{report.provenance === 'synthetic' ? 'Synthetic cohort comparison' : 'Authorized cohort comparison'}</h2>
        <p>{report.source} · {report.matched}/{report.imported} matched · {report.group.days_observed} days observed · {report.missing_rank_metric} missing the ranking metric</p>
        <p className="muted">{report.middle} middle rows excluded from cohort comparison. Metric: {report.metric.replaceAll('_', ' ')}.</p>
        <details><summary>Missing metrics in matched rows</summary><p className="muted">{Object.entries(report.missing).map(([key, value]) => key.replaceAll('_', ' ') + ' ' + value).join(' · ')}</p></details>
        {report.limitations.map(item => <p key={item} className="muted">{item}</p>)}
      </section>
      <div className="production-layout">
        <CohortView title="Higher cohort" data={report.higher} /><CohortView title="Lower cohort" data={report.lower} />
      </div>
      <section className="panel stack compact">
        <h2>Script revision</h2>
        <Field label="Script source video"><select value={videoId} onChange={event => {
          setVideo(event.target.value);
          const record = report.videos.find(row => row.id === event.target.value);
          setEdit([...saved.edits].reverse().find(row => row.video_id === event.target.value)?.text ?? record?.transcript ??
            record?.segments.map(segment => segment.text).join('\n') ?? '');
        }}><option value="">Choose a video with a transcript</option>
          {report.videos.filter(row => row.transcript || row.segments.length).map(row => <option key={row.id} value={row.id}>{row.title || row.id}</option>)}
        </select></Field>
        {selected && <div className="field-pair"><Field label="Original script"><textarea readOnly rows={6} value={original} /></Field>
          <Field label="Revised script"><textarea rows={6} maxLength={12000} value={edit} onChange={event => setEdit(event.target.value)} /></Field></div>}
        <div className="actions"><Button disabled={!original || hasPending} busy={action.busy === 'edit'} onClick={() => saveEdit(true)}>Draft with local model</Button>
          <Button variant="primary" disabled={!original || !edit.trim() || hasPending} onClick={() => saveEdit(false)}>Save script revision</Button></div>
        <p className="muted">{saved.edits.length} saved script revisions. Editorial suggestions are hypotheses for a future comparison.</p>
      </section>
    </>}
  </div>;
}

function CohortView({ title, data }: { title: string; data: Cohort }) {
  return <section className="panel stack compact">
    <h2>{title}</h2>
    <p>Median {data.summary.median.toLocaleString()} · Range {data.summary.minimum.toLocaleString()}–{data.summary.maximum.toLocaleString()} · {data.summary.n} videos</p>
    <table className="v101-table"><thead><tr><th scope="col">Video</th><th scope="col">Rank value</th><th scope="col">Views</th></tr></thead>
      <tbody>{data.videos.map(row => <tr key={row.id}><th scope="row">{row.title || row.id}</th>
        <td>{row.value.toLocaleString(undefined, { maximumFractionDigits: 4 })}</td><td>{row.views?.toLocaleString() ?? 'Missing'}</td></tr>)}</tbody></table>
    <h3>Opening evidence</h3>
    <p className="muted">{data.question_openings} question openings in {data.transcript_coverage} available excerpts</p>
    <ul className="production-evidence">{data.opening_evidence.map(row => <li key={row.video}><strong>{row.video} · {row.at === null ? 'Untimed' : row.at.toFixed(2) + 's'}</strong>
      <p className="v101-script">{row.text}</p></li>)}</ul>
  </section>;
}
