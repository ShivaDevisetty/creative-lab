import { useSyncExternalStore, type CSSProperties } from 'react';

export const palettes = {
  'creative-lab': { name: 'Creative Lab', primary: '#8B5CF6', secondary: '#3B82F6', light: '#F6F5FD', dark: '#0D0F1A' },
  'telegram-blue': { name: 'Telegram Blue', primary: '#3390EC', secondary: '#64748B', light: '#F4F7FA', dark: '#17212B' },
  ocean: { name: 'Ocean', primary: '#0077B6', secondary: '#00B4D8', light: '#F0F7FA', dark: '#101E2B' },
  graphite: { name: 'Graphite', primary: '#475569', secondary: '#94A3B8', light: '#F5F6F8', dark: '#181A1F' },
  emerald: { name: 'Emerald', primary: '#059669', secondary: '#14B8A6', light: '#F0F8F5', dark: '#10241E' },
  midnight: { name: 'Midnight', primary: '#6366F1', secondary: '#38BDF8', light: '#F4F5FC', dark: '#101426' },
  copper: { name: 'Copper', primary: '#B45309', secondary: '#D97706', light: '#FAF6F0', dark: '#241C17' },
  rose: { name: 'Rose', primary: '#BE456D', secondary: '#E8799B', light: '#FCF4F7', dark: '#261820' },
  monochrome: { name: 'Monochrome', primary: '#262626', secondary: '#737373', light: '#F5F5F5', dark: '#121212' },
  'classic-purple': { name: 'Classic Purple', primary: '#7C3AED', secondary: '#A78BFA', light: '#F7F5FC', dark: '#1C172B' },
} as const;

export type Palette = keyof typeof palettes;
export type ResolvedTheme = 'light' | 'dark';
export const logo = '/brand/logo.png';
export const compactLogo = '/brand/logo-128.png';

const systemTheme = window.matchMedia('(prefers-color-scheme: dark)');
function subscribeTheme(update: () => void) {
  systemTheme.addEventListener('change', update);
  return () => systemTheme.removeEventListener('change', update);
}
export function useResolvedTheme(mode: ResolvedTheme | 'system'): ResolvedTheme {
  const dark = useSyncExternalStore(subscribeTheme, () => systemTheme.matches);
  return mode === 'system' ? (dark ? 'dark' : 'light') : mode;
}

function channels(color: string) {
  return [1, 3, 5].map(index => Number.parseInt(color.slice(index, index + 2), 16));
}

function blend(base: string, tint: string, fraction: number) {
  const other = channels(tint);
  return '#' + channels(base).map((value, index) => Math.round(value * (1 - fraction) + other[index] * fraction).toString(16).padStart(2, '0')).join('');
}

function luminance(color: string) {
  const linear = channels(color).map(value => {
    const scaled = value / 255;
    return scaled <= .04045 ? scaled / 12.92 : ((scaled + .055) / 1.055) ** 2.4;
  });
  return linear[0] * .2126 + linear[1] * .7152 + linear[2] * .0722;
}

function contrast(a: string, b: string) {
  const x = luminance(a), y = luminance(b);
  return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
}

function readable(color: string, surfaces: string[], ink: string, minimum: number) {
  for (let step = 0; step < 20; step++) {
    const candidate = blend(color, ink, step / 20);
    if (surfaces.every(surface => contrast(candidate, surface) >= minimum)) return candidate;
  }
  return ink;
}

function themeValues(palette: Palette, theme: ResolvedTheme, custom: string | null) {
  const colors = palettes[palette];
  const dark = theme === 'dark';
  const bg = colors[theme];
  const text = dark ? '#eff4fa' : '#152436';
  const neutral = dark ? '#ffffff' : '#526985';
  const surface = dark ? blend(bg, neutral, .045) : '#ffffff';
  const raised = blend(bg, neutral, dark ? .085 : .065);
  const chosen = custom && /^#[0-9a-f]{6}$/i.test(custom) ? custom : colors.primary;
  const primary = readable(chosen, [surface, bg], dark ? '#ffffff' : '#000000', 3.15);
  const selected = blend(surface, primary, dark ? .17 : .12);
  const accent = readable(primary, [surface, raised, selected], text, 4.8);
  const ink = contrast(primary, '#ffffff') > contrast(primary, '#000000') ? '#ffffff' : '#000000';
  return {
    '--bg': bg, '--surface': surface, '--raised': raised, '--text': text,
    '--muted': dark ? '#a8b7c9' : '#52647b', '--line': blend(surface, neutral, dark ? .17 : .24),
    '--control-line': blend(surface, neutral, dark ? .4 : .64), '--primary': primary, '--accent': accent,
    '--accent-ink': ink, '--selected': selected, '--secondary': colors.secondary, '--focus': accent,
    '--success': dark ? '#8be1b6' : '#18634b', '--warning': dark ? '#ffd294' : '#804600',
    '--danger': dark ? '#ffacb7' : '#a42c43', '--info': accent,
  };
}

export function themePreview(palette: Palette, theme: ResolvedTheme): CSSProperties {
  return themeValues(palette, theme, null) as CSSProperties;
}

export function applyTheme(palette: Palette, theme: ResolvedTheme, custom: string | null) {
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.dataset.palette = palette;
  Object.entries(themeValues(palette, theme, custom)).forEach(([key, value]) => root.style.setProperty(key, value));
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', palettes[palette][theme]);
}
