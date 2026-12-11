import { create } from 'zustand';
import type { Palette } from './themes';
import { useCallback, useEffect, useState } from 'react';

export interface Project { slug: string; title: string; selections: Record<string, string>; archived: number | boolean; modified?: number }
export interface Media { name: string; bytes: number; modified?: number }
export interface Job { id: string; project: string; output: string; spec: { operation: string }; status: string; progress: number | null; phase: string | null; error: string | null; started: number | null; created: number; finished: number | null }
export interface Timeline {
  width: number; height: number; fps: number; framing: 'fit' | 'fill'; look: string; caption_style: 'plain' | 'animated';
  clips: { file: string; start: number; duration: number; speed?: number; fade?: number; keep_audio?: boolean }[];
  audio: { file: string; offset: number; gain: number }[];
  captions: { start: number; end: number; text: string }[];
  overlays: { file: string; x: number; y: number; width: number; height: number; offset: number; duration: number; opacity: number }[];
}
export interface Preferences {
  theme: 'light' | 'dark' | 'system'; collapsed: boolean; project: string;
  palette: Palette; custom_accent: string | null; density: 'comfortable' | 'compact';
  reduce_motion: boolean; render_notifications: boolean; editor_autosave: boolean;
  inspector_width: number; hidden_groups: string[]; favorite_tools: string[]; recent_tools: string[]; favorite_prompts: string[];
}
export interface Entry { id?: string; name?: string; description?: string; category?: string; url?: string; colors?: Record<string, string>; recipe?: unknown; family?: string }
export interface Catalog { styles: Entry[]; logos: Entry[]; fonts: { families: Entry[] }; icons: Entry[]; templates: Entry[]; motion: Entry[]; prompts: string; references: unknown; engines: Entry[]; presets: Record<string, { width: number; height: number; fps: number }> }
export type Operations = Record<string, { available: boolean; requires: string[] }>;
export interface Engines { executables: Record<string, string | null>; operations: Operations; optional: Record<string, boolean>; platform: string; nvidia_gpu: string | null }
export const defaults: Preferences = {
  theme: 'system', collapsed: false, project: '', palette: 'telegram-blue', custom_accent: null,
  density: 'comfortable', reduce_motion: false, render_notifications: true, editor_autosave: false,
  inspector_width: 280, hidden_groups: [], favorite_tools: [], recent_tools: [], favorite_prompts: [],
};

export async function api<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  const headers: Record<string, string> = { 'X-Studio-Request': '1' };
  const form = body instanceof FormData;
  if (body !== undefined && !form) headers['Content-Type'] = 'application/json';
  const response = await fetch('/api' + path, {
    method, headers, signal, body: body === undefined ? undefined : form ? body : JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail :
    Array.isArray(data.detail) ? data.detail.map((item: { loc: string[]; msg: string }) =>
      item.loc.slice(1).join('.') + ' · ' + item.msg).join('\n') : 'Request failed. Reload Studio and try again.');
  return data;
}

export function useResource<T>(url: string | null, enabled = true) {
  const [revision, setRevision] = useState(0);
  const [result, set] = useState<{ url: string; revision: number; data?: T; error?: string }>();
  const refresh = useCallback(() => setRevision(value => value + 1), []);
  useEffect(() => {
    if (!url || !enabled || (result?.url === url && result.revision === revision)) return;
    const controller = new AbortController();
    api<T>(url, 'GET', undefined, controller.signal)
      .then(data => { if (!controller.signal.aborted) set({ url, revision, data }); })
      .catch(error => { if (!controller.signal.aborted) set(previous => ({
        url, revision, error: error.message, data: previous?.url === url ? previous.data : undefined,
      })); });
    return () => controller.abort();
  }, [url, revision, enabled, result]);
  const current = result?.url === url ? result : undefined;
  const pending = Boolean(url && enabled && current?.revision !== revision);
  return { data: current?.data, error: current?.error, loading: pending && !current?.data, refreshing: pending, refresh };
}

export const useQueue = create<{ jobs: Job[]; connection: 'Connecting' | 'Local' | 'Reconnecting' }>(
  () => ({ jobs: [], connection: 'Connecting' }),
);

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
    set(state => ({ notices: [...state.notices.slice(-2), { id, message, error }] }));
    window.setTimeout(() => get().dismiss(id), error ? 9000 : 4500);
  },
}));

let preferenceWrite = Promise.resolve();
export function preferences(change: Partial<Preferences>) {
  const state = useStudio.getState();
  const next = { ...state.prefs, ...change };
  state.setPrefs(next);
  preferenceWrite = preferenceWrite.then(async () => {
    try { await api('/preferences', 'PUT', change); }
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
