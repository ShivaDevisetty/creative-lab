import { lazy, Suspense, useMemo, useState } from 'react';
import { api, notify, preferences, useResource, useStudio } from './data';
import { productionUrl, useProductionAction, type Production } from './production-v10';
import { Button, ErrorState, Field, Loading } from './ui';

const WritingAssist = lazy(() => import('./ollama-settings').then(module => ({ default: module.WritingAssist })));

interface Prompt { id: string; title: string; category: string; text: string }
interface Integration {
  name: string; url: string; category: string; decision: string; kind: string; license: string; version: string; note: string;
}

export function ProductionPrompts({ slug, openPlanner, compact = false }: { slug?: string; openPlanner: () => void; compact?: boolean }) {
  const source = useResource<{ version: number; entries: Prompt[] }>('/production-prompts');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [selected, select] = useState<Prompt>();
  const [draft, setDraft] = useState('');
  const [writing, showWriting] = useState<string>();
  const [favoritesOnly, showFavorites] = useState(false);
  const favorites = useStudio(state => state.prefs.favorite_prompts);
  const action = useProductionAction();
  const rows = source.data?.entries || [];
  const visible = rows.filter(item => (!category || category === item.category) && (!favoritesOnly || favorites.includes(item.id)) &&
    (item.title + ' ' + item.category + ' ' + item.text).toLowerCase().includes(query.toLowerCase()));
  function edit(item: Prompt) { select(item); setDraft(item.text); showWriting(undefined); }
  function exportPrompt() {
    if (!selected) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify({ ...selected, text: draft, version: 1 }, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url; link.download = 'creative-lab-prompt.json'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  async function importPrompt(file: File) {
    if (file.size > 80_000) throw new Error('Use a prompt JSON under 80 kB');
    const json = JSON.parse(await file.text());
    if (json.version !== 1 || typeof json.text !== 'string' || !json.text.trim() || json.text.length > 16000) {
      throw new Error('Expected version 1 prompt JSON with up to 16,000 text characters');
    }
    edit({ id: 'imported', title: 'Imported prompt', text: json.text, category: 'Project' });
  }
  return <Loading {...source} retry={source.refresh}>
    <section className="panel stack"><div className="section-heading"><h2>{compact ? 'Workflow guides' : 'Production prompts'}</h2>
      <span className="muted">Registry version {source.data?.version}</span></div>
      <div className="field-pair">
        <Field label="Search prompts"><input type="search" value={query} onChange={event => setQuery(event.target.value)} /></Field>
        <Field label="Prompt category"><select value={category} onChange={event => setCategory(event.target.value)}>
          <option value="">All categories</option>{[...new Set(rows.map(item => item.category))].map(item => <option key={item}>{item}</option>)}
        </select></Field>
      </div>
      <label className="check-label"><input type="checkbox" checked={favoritesOnly} onChange={event => showFavorites(event.target.checked)} />Show only favorite prompts</label>
      <ul className="production-evidence">{visible.map(item => <li className="section-heading" key={item.id}>
        <Button variant="ghost" onClick={() => edit(item)}>{item.title}</Button>
        <Button variant="ghost" aria-pressed={favorites.includes(item.id)} onClick={() => preferences({
          favorite_prompts: favorites.includes(item.id) ? favorites.filter(id => id !== item.id) : [...favorites, item.id].slice(-24),
        })}>{favorites.includes(item.id) ? 'Remove favorite' : 'Save favorite'}</Button>
      </li>)}</ul>
      {!visible.length && <p className="muted">No matching prompts.</p>}
      <Field label="Import prompt JSON"><input type="file" accept=".json,application/json" onChange={event => {
        const file = event.currentTarget.files?.[0];
        if (file) void action.run('import', () => importPrompt(file));
        event.currentTarget.value = '';
      }} /></Field>
      {action.error && <ErrorState message={action.error} />}
      {selected && <div className="stack compact">
        <Field label={selected.title}><textarea rows={6} maxLength={16000} value={draft} onChange={event => setDraft(event.target.value)} /></Field>
        <div className="actions">
          <Button onClick={() => void action.run('copy', async () => { await navigator.clipboard.writeText(draft); notify('Prompt copied'); })}>Copy prompt</Button>
          <Button onClick={exportPrompt}>Export JSON</Button>
          {slug && <Button disabled={!draft.trim()} onClick={() => showWriting(draft)}>Open in local writing</Button>}
          <Button disabled={selected.text === draft} onClick={() => setDraft(selected.text)}>Restore template text</Button>
          {slug && <Button variant="primary" disabled={!draft.trim() || Boolean(action.busy)} onClick={() => void action.run('use', async () => {
            const url = productionUrl(slug);
            const project = await api<Production>(url);
            await api(url + '/requirement', 'PUT', { ...project.draft, text: draft });
            notify('Prompt saved as a project requirement'); openPlanner();
          })}>Use in project</Button>}
        </div>
      </div>}
    </section>
    {slug && writing !== undefined && <Suspense fallback={<p role="status">Loading writing tools…</p>}>
      <WritingAssist key={writing} slug={slug} prompt={writing} onUse={text => { setDraft(text); showWriting(undefined); }} />
    </Suspense>}
  </Loading>;
}

export function OpenSourceIntegrations() {
  const data = useResource<{ entries: Integration[] }>('/integrations-v10');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [decision, setDecision] = useState('');
  const [kind, setKind] = useState('');
  const [limit, setLimit] = useState(30);
  const rows = useMemo(() => data.data?.entries || [], [data.data]);
  const visible = rows.filter(item => (!category || item.category === category) && (!decision || item.decision === decision) &&
    (!kind || item.kind === kind) && [item.name, item.note, item.url].join(' ').toLowerCase().includes(query.toLowerCase()));
  return <Loading {...data} retry={data.refresh}><section className="panel stack">
    <div className="section-heading"><h2>Open-Source Integrations</h2><span className="muted">{visible.length} entries</span></div>
    <div className="field-pair">
      <Field label="Search integrations"><input type="search" value={query} onChange={event => { setQuery(event.target.value); setLimit(30); }} /></Field>
      {([['Integration category', 'category', category, setCategory], ['Integration status', 'decision', decision, setDecision],
        ['Integration type', 'kind', kind, setKind]] as const).map(([label, key, value, choose]) =>
        <Field label={label} key={key}><select value={value} onChange={event => { choose(event.target.value); setLimit(30); }}>
          <option value="">All</option>{[...new Set(rows.map(item => item[key]))].sort().map(item => <option key={item}>{item}</option>)}
        </select></Field>)}
    </div>
    <ul className="production-evidence">{visible.slice(0, limit).map(item => <li key={item.name}>
      <details><summary>{item.name} <span className="muted">· {item.decision}</span></summary>
        <p>{item.note}</p>
        <p className="muted">{item.category} · {item.kind} · {item.license || 'License review required'}</p>
        {item.version && <p className="muted break-all">{item.version}</p>}
        {/^https:\/\//.test(item.url) && <a className="doc-link" href={item.url} target="_blank" rel="noreferrer">Open upstream project</a>}
      </details>
    </li>)}</ul>
    {visible.length > limit && <div><Button onClick={() => setLimit(value => value + 30)}>Show more integrations</Button></div>}
    {!visible.length && <p className="muted">No matching integrations.</p>}
  </section></Loading>;
}
