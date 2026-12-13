import { Fragment, useState, type RefObject } from 'react';
import { ArrowRight, ChevronDown, Clock3, Plus, Search, Star } from 'lucide-react';
import { preferences, useStudio } from './data';
import { allPages, groups, hubOf, hubs, matchesTool, pageId, toolNames, type Hub, type Page } from './navigation';
import { Button, Modal } from './ui';

export function StudioNavigation({ page, navigate, collapsed, searchRef, openPalette, activeCount }: {
  page: Page; navigate: (page: Page) => void; collapsed: boolean;
  searchRef: RefObject<HTMLInputElement | null>; openPalette: () => void; activeCount: number;
}) {
  const [query, setQuery] = useState('');
  const { favorite_tools, recent_tools, hidden_groups } = useStudio(state => state.prefs);
  const filter = collapsed ? '' : query.trim();
  const matches = (tool: Page) => matchesTool(tool, filter);
  const favorite = allPages.filter(([tool]) => favorite_tools.includes(pageId(tool)));
  const recent = recent_tools.flatMap(id => allPages.filter(([tool]) => pageId(tool) === id));
  const quickLinks = (title: string, tools: typeof allPages, Icon: typeof Star) =>
    tools.length > 0 && <details className="quick-nav"><summary><Icon size={14} aria-hidden />{title}</summary>
      {tools.map(([tool, ToolIcon]) => <button key={tool} type="button" className="nav-item" onClick={() => navigate(tool)}>
        <ToolIcon size={16} aria-hidden /><span>{toolNames[tool] || tool}</span></button>)}
    </details>;
  function toggleGroup(id: string) {
    preferences({ hidden_groups: hidden_groups.includes(id) ? hidden_groups.filter(group => group !== id) : [...hidden_groups, id] });
  }
  return <>
    <div className="sidebar-search">
      <label className="search-box"><Search size={16} aria-hidden />
        <input ref={searchRef} type="search" aria-label="Find a tool" placeholder="Find a tool" value={query} onChange={event => setQuery(event.target.value)}
          onKeyDown={event => {
            if (event.key === 'Escape') setQuery('');
            if (event.key === 'Enter') {
              const first = allPages.find(([tool]) => matches(tool));
              if (first) { navigate(first[0]); setQuery(''); }
            }
          }} /><kbd aria-hidden>/</kbd>
      </label>
      <Button className="rail-search" variant="ghost" aria-label="Find a tool" onClick={openPalette}><Search size={18} aria-hidden /></Button>
    </div>
    <div className="sidebar-scroll">
      {!filter && <div className="quick-navigation">{quickLinks('Favorites', favorite, Star)}{quickLinks('Recent tools', recent, Clock3)}</div>}
      <nav aria-label="Studio navigation">{groups.map(group => {
        const nested = (tool: Page) => tool in hubs ? hubs[tool as Hub].filter(([item]) => !filter || matches(item)) : [];
        const tools = group.tools.filter(([tool]) => matches(tool) || (filter && nested(tool).length));
        const open = Boolean(filter || collapsed || !hidden_groups.includes(group.id));
        if (!tools.length) return null;
        return <div className="nav-group" key={group.id}>
          <button type="button" className="nav-label" aria-controls={'nav-' + group.id} aria-expanded={open} onClick={() => toggleGroup(group.id)}>
            <span>{group.label}</span><ChevronDown size={13} aria-hidden />
          </button>
          <div id={'nav-' + group.id} hidden={!open}>
            {tools.map(([item, Icon]) => <Fragment key={item}>
              <button type="button" className={'nav-item' + (item === page ? ' active' : '')}
                onClick={() => { navigate(item); setQuery(''); }} title={toolNames[item] || item} aria-label={toolNames[item] || item}
                aria-current={item === page ? 'page' : undefined}><Icon size={17} aria-hidden /><span>{toolNames[item] || item}</span>
                  {item === 'Render Queue' && activeCount > 0 && <b aria-hidden="true">{activeCount}</b>}
              </button>
              {!collapsed && (filter || (hubOf(page) === item && page !== item)) && nested(item).map(([tool, ToolIcon]) =>
                <button key={tool} type="button" className={'nav-item nested' + (tool === page ? ' active' : '')}
                  onClick={() => { navigate(tool); setQuery(''); }} title={toolNames[tool] || tool} aria-label={toolNames[tool] || tool}
                  aria-current={tool === page ? 'page' : undefined}><ToolIcon size={15} aria-hidden /><span>{toolNames[tool] || tool}</span></button>)}
            </Fragment>)}
          </div>
        </div>;
      })}</nav>
      {filter && !allPages.some(([item]) => matches(item)) && <p className="muted nav-empty">No matching tools</p>}
    </div>
  </>;
}

export function CommandPalette({ open, change, navigate, create }: {
  open: boolean; change: (value: boolean) => void; navigate: (page: Page) => void; create: () => void;
}) {
  const [query, setQuery] = useState('');
  const [selected, select] = useState(0);
  const showCreate = 'new project create'.includes(query.toLowerCase().trim());
  const exact = (page: Page) => [page, toolNames[page]].some(name => name?.toLowerCase() === query.toLowerCase().trim());
  const rows = allPages.filter(([page]) => matchesTool(page, query)).sort(([a], [b]) => Number(exact(b)) - Number(exact(a))).map(([page, Icon]) => ({
    title: toolNames[page] || page, Icon, action: () => navigate(page),
  }));
  if (showCreate) rows.unshift({ title: 'New project', Icon: Plus, action: create });
  const index = Math.min(selected, rows.length - 1);
  return <Modal open={open} onOpenChange={change} title="Command palette" description="Find a Studio tool or create a project.">
    <label className="search-box command-search"><Search size={17} aria-hidden />
      <input type="search" aria-label="Search commands" autoFocus placeholder="Search tools and actions" value={query} onChange={event => { setQuery(event.target.value); select(0); }}
        onKeyDown={event => {
          if (event.key === 'Enter' && rows[index]) { event.preventDefault(); rows[index].action(); }
          if ((event.key === 'ArrowDown' || event.key === 'ArrowUp') && rows.length) {
            event.preventDefault();
            const next = (index + (event.key === 'ArrowDown' ? 1 : -1) + rows.length) % rows.length;
            select(next);
            document.getElementById('command-result-' + next)?.scrollIntoView({ block: 'nearest' });
          }
        }} />
    </label>
    <div className="command-list">{rows.map(({ title, Icon, action }, i) =>
      <Button id={'command-result-' + i} className={i === index ? 'command-active' : ''} key={title} variant="ghost" onClick={action}>
        <Icon size={16} aria-hidden />{title}<ArrowRight size={14} aria-hidden />
      </Button>)}
      {!rows.length && <p className="muted">No matching commands</p>}
    </div>
  </Modal>;
}
