import { useEffect, useState } from 'react';
import { api, fileUrl, notify, projectPath, useQueue, useResource } from './data';
import { Button, ErrorState, Field } from './ui';

type Voice = { id: string; lang: 'a' | 'b'; accent: string; gender: string; name: string };
type Status = { ready: boolean; license: string | null; version: string | null; reviewer: string | null; limitation: string;
  remediation: string | null; voices: Voice[] };
type Sentence = { text: string; take: number };
type Narration = { voice: string; speed: number; pause: number; lufs: number; true_peak: number; sentences: Sentence[] };
type Take = { file: string; seconds: number; unspoken: string[] } | null;
type Saved = { narration: Narration; takes: Take[]; renders: string[] };
type Report = { output: string; seconds: number; voice: string; accent: string; wer: number; words: number; unspoken: string[];
  measured: { lufs: number; true_peak: number }; targets: { lufs: number; true_peak: number };
  synthesis: { generated: number; reused: number; real_time_factor: number | null; peak_memory_mb: number | null };
  sentences: { index: number; text: string; wer: number; heard: string; unspoken: string[] }[]; note: string };

const empty: Narration = { voice: 'af_heart', speed: 1, pause: .35, lufs: -16, true_peak: -1.5, sentences: [] };

export function NarrationStudio({ slug }: { slug: string }) {
  const status = useResource<Status>('/narration/status');
  const saved = useResource<Saved>(projectPath(slug) + '/narration');
  const [doc, setDoc] = useState<Narration>(empty);
  const [script, setScript] = useState('');
  const [output, setOutput] = useState('narration.wav');
  const [job, setJob] = useState('');
  const [busy, setBusy] = useState('');
  const [report, setReport] = useState<Report>();
  const [offset, setOffset] = useState(0);
  const [captions, setCaptions] = useState(true);
  const running = useQueue(store => store.jobs.find(row => row.id === job));
  useEffect(() => { if (saved.data) setDoc(saved.data.narration); }, [saved.data]);
  useEffect(() => {
    if (running?.status === 'done') {
      saved.refresh();
      if (running.output.endsWith('.wav')) void load(running.output);
      notify(running.output.endsWith('.wav') ? 'Narration rendered and aligned' : 'Sentence takes ready to preview');
    } else if (running?.status === 'failed') notify(running.error || 'Narration failed', true);
  }, [running?.status]);

  async function act(label: string, fn: () => Promise<void>) {
    setBusy(label);
    try { await fn(); } catch (error) { notify((error as Error).message, true); } finally { setBusy(''); }
  }
  const load = (name: string) => act('report', async () => setReport(await api<Report>(projectPath(slug) + '/narration/report/' + encodeURIComponent(name))));
  const queue = (path: string, body: object) => act(path, async () => {
    const created = await api<{ id: string }>(projectPath(slug) + '/narration/' + path, 'POST', body);
    setJob(created.id);  // progress and Cancel stay in this panel; no jump to the queue
  });
  const update = (index: number, next: Partial<Sentence>) =>
    setDoc({ ...doc, sentences: doc.sentences.map((row, i) => i === index ? { ...row, ...next } : row) });

  if (status.error) return <ErrorState message={status.error} retry={status.refresh} />;
  const info = status.data;
  if (!info) return null;
  const base = saved.data?.narration;
  // A cached take still matches a sentence when its text, take number, voice and speed are unchanged.
  const takes = doc.sentences.map((row, i) => base && base.voice === doc.voice && base.speed === doc.speed
    && base.sentences[i]?.text === row.text && base.sentences[i]?.take === row.take ? saved.data!.takes[i] ?? null : null);
  const active = running && (running.status === 'queued' || running.status === 'running');
  return <section className="panel stack compact" aria-label="Narration">
    <h2>Narration with Kokoro</h2>
    {!info.ready ? <p className="muted">{info.remediation}</p> : <p className="muted">
      Kokoro-82M ({info.license}), approved by {info.reviewer}. Runs on this computer. {info.limitation}</p>}
    <Field label="Narration script"><textarea rows={5} maxLength={40000} value={script} onChange={event => setScript(event.target.value)}
      placeholder="Write the script. Give unusual names a pronunciation as [Nakamura](/nˌɑkəmˈʊɹə/)." /></Field>
    <div className="actions"><Button variant="secondary" busy={busy === 'split'} disabled={!script.trim()} onClick={() => act('split', async () => {
      const result = await api<{ sentences: string[] }>('/narration/split', 'POST', { script });
      setDoc({ ...doc, sentences: result.sentences.map(text => ({ text, take: 0 })) });
    })}>Split into sentences</Button></div>
    <div className="field-pair">
      <Field label="Voice"><select value={doc.voice} onChange={event => setDoc({ ...doc, voice: event.target.value })}>
        {['a', 'b'].map(lang => <optgroup key={lang} label={lang === 'a' ? 'American English' : 'British English'}>
          {info.voices.filter(v => v.lang === lang).map(v => <option key={v.id} value={v.id}>{v.name} ({v.gender})</option>)}</optgroup>)}
      </select></Field>
      <Field label="Language"><input readOnly value={doc.voice.startsWith('b') ? 'English (UK)' : 'English (US)'} /></Field>
      <Field label="Speaking speed"><input type="number" min={.5} max={2} step={.05} value={doc.speed} onChange={event => setDoc({ ...doc, speed: Number(event.target.value) })} /></Field>
      <Field label="Pause between sentences (s)"><input type="number" min={0} max={3} step={.05} value={doc.pause} onChange={event => setDoc({ ...doc, pause: Number(event.target.value) })} /></Field>
      <Field label="Loudness (LUFS)"><input type="number" min={-24} max={-12} step={.5} value={doc.lufs} onChange={event => setDoc({ ...doc, lufs: Number(event.target.value) })} /></Field>
    </div>
    {doc.sentences.length > 0 && <ol className="stack compact" aria-label="Narration sentences">
      {doc.sentences.map((row, i) => <li key={i} className="stack compact">
        <div className="actions"><input aria-label={`Sentence ${i + 1}`} value={row.text} maxLength={600} style={{ flex: 1 }}
          onChange={event => update(i, { text: event.target.value })} />
          <Button variant="secondary" onClick={() => update(i, { take: row.take + 1 })} disabled={!info.ready}>Regenerate</Button>
          <Button variant="secondary" onClick={() => setDoc({ ...doc, sentences: doc.sentences.filter((_, k) => k !== i) })}>Remove</Button></div>
        {takes[i] && <div className="actions"><audio controls preload="none" src={`/api${projectPath(slug)}/narration/takes/${takes[i]!.file}`} aria-label={`Preview sentence ${i + 1}`} />
          <span className="muted">Take {row.take + 1} · {takes[i]!.seconds.toFixed(1)} s</span>
          {takes[i]!.unspoken.length > 0 && <strong role="alert">Not spoken: {takes[i]!.unspoken.join(', ')}. Add a pronunciation.</strong>}</div>}
      </li>)}</ol>}
    <div className="actions">
      <Button variant="secondary" busy={busy === 'takes'} disabled={!info.ready || !doc.sentences.length || Boolean(active)}
        onClick={() => queue('takes', { narration: doc })}>Generate sentence previews</Button>
      <Field label="Narration file"><input value={output} onChange={event => setOutput(event.target.value)} /></Field>
      <Button busy={busy === 'render'} disabled={!info.ready || !doc.sentences.length || !output.endsWith('.wav') || Boolean(active)}
        onClick={() => queue('render', { narration: doc, output })}>Render and align narration</Button>
      {active && <Button variant="secondary" onClick={() => act('cancel', async () => { await api('/jobs/' + job + '/cancel', 'POST'); })}>
        Cancel</Button>}
      {active && <span className="muted" role="status">{running?.phase ?? 'Queued'}</span>}
    </div>
    {(saved.data?.renders.length ?? 0) > 0 && <Field label="Rendered narrations"><select value={report?.output ?? ''} onChange={event => event.target.value && load(event.target.value)}>
      <option value="">Choose a render</option>{saved.data!.renders.map(name => <option key={name}>{name}</option>)}</select></Field>}
    {report && <section className="stack compact" aria-label="Narration report">
      <audio controls src={fileUrl(slug, 'exports', report.output)} aria-label="Play the mastered narration" />
      <p><strong>{report.output}</strong>: {report.seconds.toFixed(1)} s, {report.accent}, measured {report.measured.lufs.toFixed(1)} LUFS and
        {' '}{report.measured.true_peak.toFixed(1)} dBTP (target {report.targets.lufs} / {report.targets.true_peak}).
        {' '}Word error rate {(report.wer * 100).toFixed(1)}% over {report.words} words.
        {' '}{report.synthesis.generated} takes generated, {report.synthesis.reused} reused
        {report.synthesis.real_time_factor ? `, ${report.synthesis.real_time_factor}× real time` : ''}.</p>
      {report.unspoken.length > 0 && <p role="alert">Skipped words: {report.unspoken.join(', ')}</p>}
      <table><thead><tr><th>#</th><th>Script</th><th>Heard by Faster Whisper</th><th>WER</th></tr></thead>
        <tbody>{report.sentences.map(row => <tr key={row.index}><td>{row.index + 1}</td><td>{row.text}</td><td>{row.heard}</td>
          <td>{(row.wer * 100).toFixed(0)}%</td></tr>)}</tbody></table>
      <p className="muted">{report.note}</p>
      <div className="actions">
        <Field label="Start in timeline (s)"><input type="number" min={0} max={600} step={.1} value={offset} onChange={event => setOffset(Number(event.target.value))} /></Field>
        <label className="check-label"><input type="checkbox" checked={captions} onChange={event => setCaptions(event.target.checked)} /> Add aligned captions when the timeline has none</label>
        <Button busy={busy === 'insert'} onClick={() => act('insert', async () => {
          const result = await api<{ captions_added: number; captions_kept: boolean }>(projectPath(slug) + '/narration/insert', 'POST',
            { output: report.output, offset, captions });
          notify(`Narration added to the timeline on the voice bus${result.captions_added ? ` with ${result.captions_added} captions` : ''}` +
            (result.captions_kept ? '. Existing captions were kept.' : '.'));
        })}>Insert into timeline</Button>
      </div>
    </section>}
  </section>;
}
