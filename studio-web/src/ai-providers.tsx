import { useState } from 'react';
import { CheckCircle2, CircleAlert, ExternalLink, KeyRound, PlugZap, Trash2 } from 'lucide-react';
import { api, notify, useResource } from './data';
import { Button, Field, Loading } from './ui';

export interface ProviderRow {
  id: string; name: string; kind: 'local' | 'cloud'; auth: string; link: string; capabilities: string[]; chat: boolean;
  credential: string | null; saved_at: string | null; status: string; last_ok: string | null; last_error: string | null;
  models: string[]; rate_limits: Record<string, string>;
  settings: { cloud_allowed: boolean; media_allowed: boolean; default_model: string; base_url: string; budget: { requests: number | null; tokens: number | null } };
  usage: { requests: number; succeeded: number; input_tokens: number; output_tokens: number; reported_cost_usd: number | null; cost_note: string };
}
export interface ProviderOverview {
  global: { local_only: boolean; default_provider: string; fallback: string[] };
  providers: ProviderRow[];
  clis: { id: string; name: string; installed: boolean; note: string }[];
}

function ProviderCard({ row, refresh }: { row: ProviderRow; refresh: () => void }) {
  const [secret, setSecret] = useState('');
  const [busy, setBusy] = useState('');
  async function act(label: string, work: () => Promise<unknown>, done: string) {
    setBusy(label);
    try { await work(); notify(done); refresh(); }
    catch (error) { notify((error as Error).message, true); refresh(); }
    finally { setBusy(''); }
  }
  const settings = (change: Partial<ProviderRow['settings']>) =>
    act('settings', () => api(`/providers/${row.id}/settings`, 'PUT', { ...row.settings, ...change }), 'Saved');
  const ok = row.status === 'connected';
  return <article className="provider-card" aria-label={row.name}>
    <header>
      <div><h3>{row.name}</h3><p className="muted">{row.kind === 'local' ? 'Runs on this computer' : row.auth}</p></div>
      <span className={'provider-status ' + (ok ? 'ok' : row.status === 'failed' ? 'failed' : '')} role="status">
        {ok ? <CheckCircle2 size={14} aria-hidden /> : <CircleAlert size={14} aria-hidden />}{row.status}</span>
    </header>
    {row.kind === 'cloud' && <div className="provider-key">
      {row.credential && <p><KeyRound size={14} aria-hidden /> Saved key <code>{row.credential}</code>{row.saved_at && <span className="muted"> · {row.saved_at.slice(0, 10)}</span>}</p>}
      {row.id === 'custom' && <Field label="Base URL"><input defaultValue={row.settings.base_url} placeholder="https://example.com/v1"
        onBlur={event => event.target.value !== row.settings.base_url && settings({ base_url: event.target.value })} /></Field>}
      <form onSubmit={event => { event.preventDefault(); if (secret.trim()) act('save', () => api(`/providers/${row.id}/credential`, 'PUT', { secret }), 'Key saved to Windows Credential Manager').then(() => setSecret('')); }}>
        <Field label={(row.credential ? 'Replace ' : 'Add ') + row.auth.replace(' (optional)', '')}>
          <input type="password" autoComplete="off" spellCheck={false} value={secret} onChange={event => setSecret(event.target.value)}
            placeholder={row.credential ? 'Paste a new key to replace the saved one' : 'Paste your key'} /></Field>
        <div className="row-actions">
          <Button type="submit" variant="primary" busy={busy === 'save'} disabled={!secret.trim()}>Save key</Button>
          {row.credential && <Button type="button" busy={busy === 'remove'} onClick={() => act('remove', () => api(`/providers/${row.id}/credential`, 'DELETE'), 'Key removed')}>
            <Trash2 size={15} aria-hidden /> Remove</Button>}
          {row.link && <a className="button ghost" href={row.link} target="_blank" rel="noreferrer noopener">Get a key <ExternalLink size={13} aria-hidden /></a>}
        </div>
      </form>
    </div>}
    <div className="row-actions">
      <Button busy={busy === 'test'} disabled={row.kind === 'cloud' && !row.credential && row.id !== 'custom'}
        onClick={() => act('test', () => api(`/providers/${row.id}/test`, 'POST'), `${row.name} connected`)}><PlugZap size={15} aria-hidden /> Test connection</Button>
      {row.last_ok && <span className="muted">Last connected {row.last_ok.replace('T', ' ').slice(0, 16)} UTC</span>}
    </div>
    {row.last_error && <p className="error-text" role="alert">{row.last_error}</p>}
    {row.models.length > 0 && <Field label="Default model"><select value={row.settings.default_model} onChange={event => settings({ default_model: event.target.value })}>
      {!row.models.includes(row.settings.default_model) && <option value={row.settings.default_model}>{row.settings.default_model || 'Choose a model'}</option>}
      {row.models.map(model => <option key={model}>{model}</option>)}</select></Field>}
    {row.kind === 'cloud' && <div className="provider-permissions">
      <label><input type="checkbox" checked={row.settings.cloud_allowed} onChange={event => settings({ cloud_allowed: event.target.checked })} />
        Allow cloud processing <span className="muted">(prompts and conversation text are sent to {row.name})</span></label>
      <label><input type="checkbox" checked={row.settings.media_allowed} disabled={!row.settings.cloud_allowed}
        onChange={event => settings({ media_allowed: event.target.checked })} /> Allow sending attachments</label>
      <div className="budget">
        <Field label="Monthly request budget"><input type="number" min={0} placeholder="No limit" defaultValue={row.settings.budget.requests ?? ''}
          onBlur={event => settings({ budget: { ...row.settings.budget, requests: event.target.value === '' ? null : Number(event.target.value) } })} /></Field>
        <Field label="Monthly token budget"><input type="number" min={0} placeholder="No limit" defaultValue={row.settings.budget.tokens ?? ''}
          onBlur={event => settings({ budget: { ...row.settings.budget, tokens: event.target.value === '' ? null : Number(event.target.value) } })} /></Field>
      </div>
    </div>}
    <p className="muted small">{row.capabilities.join(' · ')}{row.usage.requests > 0 && ` · this month: ${row.usage.requests} requests, ${row.usage.input_tokens + row.usage.output_tokens} tokens`}
      {row.usage.reported_cost_usd !== null && `, $${row.usage.reported_cost_usd.toFixed(4)} reported`}</p>
    {Object.keys(row.rate_limits).length > 0 && <details><summary>Rate limits from the last response</summary>
      <dl className="limits">{Object.entries(row.rate_limits).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl></details>}
  </article>;
}

export function AIProviders() {
  const data = useResource<ProviderOverview>('/providers');
  const save = async (change: Partial<ProviderOverview['global']>) => {
    try { await api('/providers/global', 'PUT', { ...data.data?.global, ...change }); data.refresh(); notify('Saved'); }
    catch (error) { notify((error as Error).message, true); }
  };
  return <Loading {...data} retry={data.refresh}>{data.data && <div className="stack">
    <section className="panel stack" aria-label="Provider defaults">
      <h2>AI providers and connections</h2>
      <p className="muted">Keys are stored in Windows Credential Manager and used only by this computer's Studio. The browser sees a masked hint,
        never the key. Cloud providers stay off until you allow them, and Creative Lab never switches to another provider unless you list it as a fallback.</p>
      <div className="provider-defaults">
        <Field label="Default provider"><select value={data.data.global.default_provider} onChange={event => save({ default_provider: event.target.value })}>
          {data.data.providers.filter(row => row.chat).map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></Field>
        <Field label="Fallback (only if you choose one)"><select value={data.data.global.fallback[0] || ''} onChange={event => save({ fallback: event.target.value ? [event.target.value] : [] })}>
          <option value="">No fallback</option>
          {data.data.providers.filter(row => row.chat && row.id !== data.data?.global.default_provider).map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></Field>
        <label className="toggle-line"><input type="checkbox" checked={data.data.global.local_only} onChange={event => save({ local_only: event.target.checked })} />
          Local-only mode <span className="muted">(block every cloud provider)</span></label>
      </div>
    </section>
    <div className="provider-grid">{data.data.providers.map(row => <ProviderCard key={row.id} row={row} refresh={data.refresh} />)}</div>
    <section className="panel stack" aria-label="Command-line assistants">
      <h2>Account-based assistants</h2>
      <p className="muted">Claude Code, Codex CLI and Gemini CLI sign in with their own accounts. Creative Lab does not handle those sign-ins; instead the
        assistants can call Creative Lab's production tools through its MCP server (<code>python mcp_server.py</code>).</p>
      <ul className="cli-list">{data.data.clis.map(cli => <li key={cli.id}><strong>{cli.name}</strong> <span className={cli.installed ? 'ok' : 'muted'}>{cli.installed ? 'installed' : 'not found'}</span></li>)}</ul>
    </section>
  </div>}</Loading>;
}

interface UsageRow { at: number; provider: string; model: string; purpose: string; input_tokens: number | null; output_tokens: number | null; cost_usd: number | null; ok: number; error: string }

export function UsageCosts() {
  const data = useResource<{ month: Record<string, ProviderRow['usage']>; history: UsageRow[] }>('/usage');
  return <Loading {...data} retry={data.refresh}>{data.data && <div className="stack">
    <section className="panel stack"><h2>This month</h2>
      <p className="muted">Token counts come from each provider's response. Cost is shown only where the provider reports it (OpenRouter);
        other providers' billing pages are the source of truth. Local models cost nothing per request.</p>
      <table className="data-table"><thead><tr><th>Provider</th><th>Requests</th><th>Succeeded</th><th>Input tokens</th><th>Output tokens</th><th>Reported cost</th></tr></thead>
        <tbody>{Object.entries(data.data.month).map(([provider, row]) => <tr key={provider}><td>{provider}</td><td>{row.requests}</td><td>{row.succeeded}</td>
          <td>{row.input_tokens}</td><td>{row.output_tokens}</td><td>{row.reported_cost_usd === null ? 'not reported' : '$' + row.reported_cost_usd.toFixed(4)}</td></tr>)}
          {!Object.keys(data.data.month).length && <tr><td colSpan={6} className="muted">No requests yet this month.</td></tr>}</tbody></table>
    </section>
    <section className="panel stack"><h2>Recent requests</h2>
      <table className="data-table"><thead><tr><th>When</th><th>Provider</th><th>Model</th><th>Purpose</th><th>Tokens</th><th>Result</th></tr></thead>
        <tbody>{data.data.history.map((row, i) => <tr key={i}><td>{new Date(row.at * 1000).toLocaleString()}</td><td>{row.provider}</td><td>{row.model}</td>
          <td>{row.purpose}</td><td>{(row.input_tokens ?? 0) + (row.output_tokens ?? 0)}</td><td>{row.ok ? 'ok' : row.error}</td></tr>)}</tbody></table>
    </section>
  </div>}</Loading>;
}

interface EngineStatus { id: string; installed?: boolean; ready?: boolean; image_ready?: boolean; video_ready?: boolean; version: string; license: string;
  cuda?: boolean; torch?: string; remediation: string; packs?: Record<string, { downloaded: boolean; approved: boolean; license: string; bytes: number }> }

export function GenerationEngines({ openManager }: { openManager: () => void }) {
  const engines = useResource<EngineStatus[]>('/generation-engines');
  const label: Record<string, string> = { comfyui: 'ComfyUI (images and video)', siglip: 'SigLIP (picture–text matching for B-roll)' };
  const pack: Record<string, string> = { sdxl: 'SDXL base 1.0 — images', 'wan-vace': 'Wan 2.1 VACE 1.3B — video' };
  return <section className="panel stack" aria-label="Generation engines">
    <div className="section-heading"><h2>Generation engines</h2><Button onClick={openManager}>Open engine manager</Button></div>
    <p className="muted">These engines run on this computer. AI providers plan and write; these engines make the pictures, video and sound.</p>
    <Loading {...engines} retry={engines.refresh}><ul className="provider-grid">{engines.data?.map(engine => {
      const ok = engine.ready ?? engine.installed;
      return <li key={engine.id} className="provider-card">
        <h3>{label[engine.id] || engine.id}</h3>
        <p className={'provider-status ' + (ok ? 'ok' : 'off')}>{ok ? <CheckCircle2 size={15} aria-hidden /> : <CircleAlert size={15} aria-hidden />}
          {ok ? 'Ready' : 'Not installed'}</p>
        <p className="muted small">{engine.version} · {engine.license}{engine.torch ? ` · torch ${engine.torch}${engine.cuda ? ' (CUDA)' : ''}` : ''}</p>
        {engine.packs && <ul className="small">{Object.entries(engine.packs).map(([id, item]) => <li key={id}>
          {pack[id] || id}: {item.downloaded && item.approved ? 'ready' : item.downloaded ? 'needs approval' : 'not downloaded'} · {item.license} · {(item.bytes / 1e9).toFixed(1)} GB</li>)}</ul>}
        {engine.remediation && <p className="small">{engine.remediation}</p>}
      </li>;
    })}</ul></Loading>
  </section>;
}
