import {
  Activity, ArrowDownToLine, AudioLines, BookOpen, Box, ChartColumn, Clapperboard, Clock3, FileImage,
  Film, Folder, GalleryHorizontal, HelpCircle, Image, LayoutDashboard, ScanLine, Settings, Sparkles, Type,
  Bell, Cpu, Database, Info, Keyboard, Monitor, Scissors, Shield, SlidersHorizontal, Workflow,
} from 'lucide-react';

export const groups = [
  { id: 'workspace', label: 'Workspace', tools: [['Overview', LayoutDashboard], ['Projects', Folder], ['Creative Workspace', FileImage], ['Asset Library', GalleryHorizontal]] },
  { id: 'studios', label: 'Creative Studios', tools: [['Image Studio', Image], ['Logo Studio', ScanLine], ['Video Editor', Film], ['Auto Video Editor', Scissors], ['Motion Graphics', Clapperboard], ['Audio Studio', AudioLines],
    ['Storyboards', BookOpen], ['Animated Short Film', Clapperboard], ['Finishing Studio', ScanLine], ['3D Studio', Box], ['Data Visualization', ChartColumn], ['Social Media Studio', GalleryHorizontal]] },
  { id: 'ai', label: 'AI and Automation', tools: [['Production Planner', Sparkles], ['Writing Studio', Type], ['Story Audit', ChartColumn], ['AI Workflows', Workflow]] },
  { id: 'resources', label: 'Resources', tools: [['Styles and Templates', GalleryHorizontal], ['Fonts and Icons', Type], ['Prompt Library', Sparkles], ['Instructions and Guides', BookOpen]] },
  { id: 'production', label: 'Production', tools: [['Preview Gallery', Film], ['Render Queue', Activity], ['Exports', ArrowDownToLine], ['Production History', Clock3]] },
  { id: 'system', label: 'System', tools: [['Settings', Settings], ['Help and Documentation', HelpCircle]] },
] as const;

export const settingSections = [
  ['general', 'General', Folder, 'startup projects default workspace'],
  ['appearance', 'Appearance', Monitor, 'theme color accent light dark system density sidebar reduce motion'],
  ['workspace', 'Workspace and Projects', SlidersHorizontal, 'autosave inspector width assets'],
  ['providers', 'AI Providers and Assistants', Sparkles, 'ollama configuration advanced llama comfyui open-higgsfield claude chatgpt codex gemini external local'],
  ['models', 'AI Models', Box, 'installed compatible models licensing hardware'],
  ['engines', 'Creative Engines', Cpu, 'engine manager ffmpeg whisper remotion hyperframes paths'],
  ['rendering', 'Rendering and Export', Activity, 'resolution quality fps audio hardware queue delivery'],
  ['storage', 'Assets and Storage', Database, 'disk cache source exports project directory fonts templates'],
  ['privacy', 'Privacy and Security', Shield, 'permissions credentials offline network sandbox'],
  ['notifications', 'Notifications', Bell, 'render completion failure notifications'],
  ['shortcuts', 'Keyboard Shortcuts', Keyboard, 'search navigation fullscreen playback'],
  ['diagnostics', 'Diagnostics and Performance', Activity, 'doctor troubleshooting cpu gpu vram memory read readiness'],
  ['about', 'About', Info, 'version github documentation license'],
  ['integrations', 'Open-Source Integrations', Box, 'open source license attribution dependency provenance'],
] as const;
export type SettingsSection = typeof settingSections[number][0];

export function settingsFromHash(hash: string): SettingsSection {
  if (hash === '#engine-manager') return 'engines';
  const id = hash.split('/')[1];
  return settingSections.find(([key]) => key === id)?.[0] || 'appearance';
}

export type Page = (typeof groups)[number]['tools'][number][0];
export const allPages = groups.flatMap(group => Array.from<readonly [Page, typeof Activity]>(group.tools));
export const pageId = (page: Page) => page.toLowerCase().replaceAll(' ', '-');
export const primaryPage = (hash = window.location.hash): Page => {
  const id = hash.slice(1).split('/')[0];
  if (id === 'engine-manager') return 'Settings';
  return allPages.find(([page]) => pageId(page) === id)?.[0] || 'Overview';
};
export const creativePages = groups[1].tools.map(([page]) => page);
export const toolNames: Partial<Record<Page, string>> = {
  'Logo Studio': 'Logo and Graphic Design',
  Storyboards: 'Storyboard Studio',
  'AI Workflows': 'AI Workflow Studio',
};
const searchTerms: Partial<Record<Page, string>> = {
  'Logo Studio': 'graphic design canvas',
  Storyboards: 'storyboard reference video analyzer cuts shots',
  'AI Workflows': 'workflow studio automation ollama',
  'Auto Video Editor': 'auto edit rough cut silence pause retake mistake captions subtitles transcript whisper talking head',
  'Production Planner': 'auto creative studio reference analyzer autonomous writing engines requirements',
  'Animated Short Film': 'animate animation camera shot prop continuity references',
  'Finishing Studio': 'chroma key green screen transparent alpha audio loudness camera',
  'Story Audit': 'analytics comparison retention transcript script revisions video performance',
  'Preview Gallery': 'comparison synchronized playback variants final approval',
  Settings: 'engine manager local ai models appearance color themes shortcuts creative engines',
  'Help and Documentation': 'user guide doctor troubleshooting',
  'Production History': 'completed cancelled failed log',
};
export function matchesTool(page: Page, query: string) {
  const content = [page, toolNames[page], searchTerms[page]].filter(Boolean).join(' ').toLowerCase();
  return query.toLowerCase().trim().split(/\s+/).every(part => content.includes(part));
}
