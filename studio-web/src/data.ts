import { create } from 'zustand';
import { useCallback, useEffect, useState } from 'react';

export interface Project { slug: string; title: string; selections: Record<string, string>; archived: number | boolean }
export interface Media { name: string; bytes: number }
export interface Job { id: string; project: string; output: string; spec: { operation: string }; status: string; progress: number | null; phase: string | null; error: string | null }
export interface Timeline { width: number; height: number; fps: number; clips: { file: string; start: number; duration: number }[]; audio: { file: string; offset: number; gain: number }[]; captions: { start: number; end: number; text: string }[] }
export interface Preferences { theme: 'light' | 'dark' | 'system'; collapsed: boolean; project: string }
export interface Entry { id?: string; name?: string; description?: string; category?: string; url?: string; colors?: Record<string, string>; recipe?: unknown; family?: string }
export interface Catalog { styles: Entry[]; logos: Entry[]; fonts: { families: Entry[] }; icons: Entry[]; templates: Entry[]; motion: Entry[]; prompts: string; references: unknown; engines: Entry[]; presets: Record<string, { width: number; height: number; fps: number }> }
export interface Engines { executables: Record<string, string | null>; operations: Record<string, { available: boolean; requires: string[] }>; optional: Record<string, boolean>; platform: string; nvidia_gpu: string | null }
export const defaults: Preferences = { theme: 'system', collapsed: false, project: '' };

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const headers: Record<string, string> = { 'X-Studio-Request': '1' };
  const form = body instanceof FormData;
  if (body !== undefined && !form) headers['Content-Type'] = 'application/json';
  const response = await fetch('/api' + path, {
    method, headers, body: body === undefined ? undefined : form ? body : JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail :
    Array.isArray(data.detail) ? data.detail.map((item: { loc: string[]; msg: string }) =>
      item.loc.slice(1).join('.') + ' · ' + item.msg).join('\n') : 'Request failed. Reload Studio and try again.');
  return data;
}

export function useResource<T>(url: string | null) {
  const [revision, setRevision] = useState(0);
  const [result, set] = useState<{ url: string; revision: number; data?: T; error?: string }>();
  const refresh = useCallback(() => setRevision(value => value + 1), []);
  useEffect(() => {
    if (!url) return;
    let active = true;
    api<T>(url).then(data => { if (active) set({ url, revision, data }); })
      .catch(error => { if (active) set({ url, revision, error: error.message }); });
    return () => { active = false; };
  }, [url, revision]);
  const current = result && result.url === url && result.revision === revision ? result : undefined;
  return { data: current?.data, error: current?.error, loading: Boolean(url && !current), refresh };
}

interface State {
  prefs: Preferences; notices: { id: number; message: string; error: boolean }[];
  setPrefs: (prefs: Preferences) => void; notify: (message: string, error?: boolean) => void;
  dismiss: (id: number) => void;
}
let noticeId = 0;
export const useStudio = create<State>((set, get) => ({
  prefs: defaults, notices: [], setPrefs: prefs => set({ prefs }),
  dismiss: id => set(state => ({ notices: state.notices.filter(item => item.id !== id) })),
  notify: (message, error = false) => {
    const id = ++noticeId;
    set(state => ({ notices: [...state.notices.slice(-3), { id, message, error }] }));
    window.setTimeout(() => get().dismiss(id), error ? 9000 : 4500);
  },
}));

let preferenceWrite = Promise.resolve();
export function preferences(change: Partial<Preferences>) {
  const state = useStudio.getState();
  const next = { ...state.prefs, ...change };
  state.setPrefs(next);
  preferenceWrite = preferenceWrite.then(async () => {
    try { await api('/preferences', 'PUT', next); }
    catch (error) { state.notify((error as Error).message, true); }
  });
}

export const notify = (message: string, error = false) => useStudio.getState().notify(message, error);
export const projectPath = (slug: string) => '/projects/' + encodeURIComponent(slug);
export const fileUrl = (slug: string, folder: 'source' | 'exports', name: string) =>
  '/api' + projectPath(slug) + '/files/' + folder + '/' + encodeURIComponent(name);
export const titleCase = (id: string) => id.replace(/[-_]/g, ' ').replace(/\b\w/g, match => match.toUpperCase());
export const entryName = (entry: Entry) => entry.name || titleCase(entry.id || '');
export function readableBytes(bytes: number) {
  return bytes >= 1048576 ? (bytes / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(bytes / 1024)) + ' KB';
}
