import {
  Activity, ArrowDownToLine, AudioLines, BookOpen, Box, ChartColumn, Clapperboard, Clock3, FileImage,
  Film, Folder, GalleryHorizontal, HelpCircle, Image, LayoutDashboard, ScanLine, Settings, Sparkles, Type,
  Bell, Cpu, Info, Keyboard, Monitor, Scissors, Shield, SlidersHorizontal, Workflow,
  MessageSquare, SquarePen, LayoutTemplate, Palette, Plug, Wrench, Share2, Gauge, HardDrive, Archive, Wallet,
} from 'lucide-react';

// The sidebar: Workspace, Create, Production and System. Specialised tools live under a Create hub (or Templates and
// Advanced Tools); every tool keeps its own page and address, and the command palette reaches all of them.
export const groups = [
  { id: 'workspace', label: 'Workspace', tools: [['New Creation', SquarePen], ['AI Creative Chat', MessageSquare], ['Projects', Folder],
    ['Asset Library', GalleryHorizontal], ['Templates', LayoutTemplate]] },
  { id: 'create', label: 'Create', tools: [['Images & Branding', Image], ['Video & Reels', Film], ['Animation & Film', Clapperboard],
    ['Audio & Voice', AudioLines], ['Writing & Intelligence', Type]] },
  { id: 'production', label: 'Production', tools: [['Brand Kits & Styles', Palette], ['Preview Gallery', Film], ['Render Queue', Activity],
    ['Exports', ArrowDownToLine]] },
  { id: 'system', label: 'System', tools: [['AI Providers & Engines', Plug], ['Settings', Settings], ['Advanced Tools', Wrench]] },
] as const;

export const hubs = {
  'Images & Branding': [['Image Studio', Image], ['Logo Studio', ScanLine], ['Data Visualization', ChartColumn]],
  'Video & Reels': [['Video Editor', Film], ['Auto Video Editor', Scissors], ['Motion Graphics', Clapperboard], ['Social Media Studio', Share2]],
  'Animation & Film': [['Animated Short Film', Clapperboard], ['Storyboards', BookOpen]],
  'Audio & Voice': [['Audio Studio', AudioLines]],
  'Writing & Intelligence': [['Writing Studio', Type], ['Story Audit', ChartColumn], ['Production Planner', Sparkles]],
  Templates: [['Styles and Templates', GalleryHorizontal], ['Prompt Library', Sparkles], ['Fonts and Icons', Type],
    ['Instructions and Guides', BookOpen]],
  'Advanced Tools': [['AI Workflows', Workflow], ['Finishing Studio', ScanLine], ['3D Studio', Box], ['Creative Workspace', FileImage],
    ['Overview', LayoutDashboard], ['Production History', Clock3], ['Help and Documentation', HelpCircle]],
} as const;
export type Hub = keyof typeof hubs;

type Grouped = (typeof groups)[number]['tools'][number][0];
type Nested = (typeof hubs)[Hub][number][0];
export type Page = Grouped | Nested;
export const allPages = [...groups.flatMap(group => Array.from<readonly [Page, typeof Activity]>(group.tools)),
  ...Object.values(hubs).flatMap(tools => Array.from<readonly [Page, typeof Activity]>(tools))];
export const hubOf = (page: Page): Hub | undefined =>
  (Object.keys(hubs) as Hub[]).find(hub => hub === page || hubs[hub].some(([tool]) => tool === page));

export const settingSections = [
  ['providers', 'AI Providers', Plug, 'api keys credentials connection claude chatgpt openai anthropic gemini openrouter groq hugging face replicate ollama cloud permission'],
  ['models', 'AI Models', Box, 'installed compatible models licensing hardware default model profiles'],
  ['engines', 'Generation Engines', Cpu, 'engine manager comfyui sdxl wan siglip ffmpeg whisper kokoro hyperframes paths readiness'],
  ['usage', 'Usage & Costs', Wallet, 'requests tokens cost budget spending billing history'],
  ['diagnostics', 'Hardware & Performance', Gauge, 'doctor troubleshooting cpu gpu vram memory read readiness scheduling'],
  ['storage', 'Storage', HardDrive, 'disk cache source exports project directory models cleanup'],
  ['workspace', 'Creative Preferences', SlidersHorizontal, 'autosave inspector width assets default formats styles narration quality'],
  ['privacy', 'Security & Privacy', Shield, 'permissions credentials offline network sandbox local only cloud retention'],
  ['appearance', 'Appearance', Monitor, 'theme color accent light dark system density sidebar reduce motion'],
  ['backup', 'Backup & Recovery', Archive, 'backup restore database settings recovery'],
  ['general', 'General', Folder, 'startup projects default workspace'],
  ['rendering', 'Rendering and Export', Activity, 'resolution quality fps audio hardware queue delivery'],
  ['notifications', 'Notifications', Bell, 'render completion failure notifications'],
  ['shortcuts', 'Keyboard Shortcuts', Keyboard, 'search navigation fullscreen playback'],
  ['integrations', 'Open-Source Integrations', Box, 'open source license attribution dependency provenance registry'],
  ['about', 'About', Info, 'version github documentation license'],
] as const;
export type SettingsSection = typeof settingSections[number][0];

export function settingsFromHash(hash: string): SettingsSection {
  if (hash === '#engine-manager') return 'engines';
  const id = hash.split('/')[1];
  return settingSections.find(([key]) => key === id)?.[0] || 'appearance';
}

export const pageId = (page: Page) => page.toLowerCase().replaceAll(' & ', '-').replaceAll(' ', '-');
export const primaryPage = (hash = window.location.hash): Page => {
  const id = hash.slice(1).split('/')[0];
  if (id === 'engine-manager') return 'Settings';
  return allPages.find(([page]) => pageId(page) === id)?.[0] || 'AI Creative Chat';
};
export const creativePages: Page[] = [...hubs['Images & Branding'], ...hubs['Video & Reels'], ...hubs['Animation & Film'], ...hubs['Audio & Voice'],
  ['Finishing Studio', ScanLine], ['3D Studio', Box], ['Data Visualization', ChartColumn]].map(([page]) => page as Page);
export const toolNames: Partial<Record<Page, string>> = {
  'Logo Studio': 'Logo and Graphic Design',
  Storyboards: 'Storyboard Studio',
  'AI Workflows': 'AI Workflow Studio',
  'Social Media Studio': 'Social Formats',
};
const searchTerms: Partial<Record<Page, string>> = {
  'New Creation': 'chat create generate start prompt new conversation',
  'AI Creative Chat': 'chat conversation generate image video reel logo narration claude chatgpt gemini ollama',
  'Images & Branding': 'image logo graphic chart poster thumbnail sdxl comfyui branding',
  'Video & Reels': 'video reel shorts tiktok edit auto editor motion social captions b-roll wan',
  'Animation & Film': 'animation film storyboard animate photo short',
  'Audio & Voice': 'audio narration voice kokoro mastering sound',
  'Writing & Intelligence': 'writing script story audit planner humanizer',
  'Brand Kits & Styles': 'brand kit colors fonts logo style memory preferences',
  'AI Providers & Engines': 'api key provider openai anthropic claude gemini openrouter groq hugging face replicate ollama model engine comfyui credentials',
  'Advanced Tools': 'workflow 3d blender finishing diagnostics developer',
  Templates: 'templates presets prompts fonts icons styles social formats',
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
