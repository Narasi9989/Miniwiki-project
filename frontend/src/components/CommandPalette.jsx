import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import { useAIStatus } from '../hooks/useAIStatus';
import { useAuth } from '../hooks/useAuth';
import { useDebounce } from '../hooks/useDebounce';
import { useTheme } from '../hooks/useTheme';
import { bookmarkService, searchService } from '../services/workspaceServices';
import { timeAgo } from '../utils/format';
import { highlightTerms } from '../utils/markdown';
import { permissions } from '../utils/permissions';
import Icon from './Icon';
import { Spinner } from './Loader';
import StatusBadge from './StatusBadge';

/** Pages the palette can jump to; filtered by the same role rules as the sidebar. */
const PAGES = [
  { label: 'Home', to: '/', icon: 'file' },
  { label: 'Dashboard', to: '/dashboard', icon: 'dashboard' },
  { label: 'All articles', to: '/articles', icon: 'book' },
  { label: 'Collections', to: '/collections', icon: 'layers' },
  { label: 'Saved & recent', to: '/bookmarks', icon: 'bookmark' },
  { label: 'AI Assistant', to: '/ask', icon: 'sparkles', ai: true },
  { label: 'Advanced search', to: '/search', icon: 'search' },
  { label: 'Categories', to: '/categories', icon: 'folder' },
  { label: 'Notifications', to: '/notifications', icon: 'bell' },
  { label: 'Activity Center', to: '/activity', icon: 'activity' },
  { label: 'Review Queue', to: '/reviews', icon: 'inbox', contributor: true },
  { label: 'Analytics', to: '/analytics', icon: 'barChart', contributor: true },
  { label: 'Knowledge Health', to: '/health', icon: 'heartPulse', contributor: true },
  { label: 'Admin Panel', to: '/admin', icon: 'settings', admin: true },
  { label: 'User Management', to: '/users', icon: 'users', admin: true },
  { label: 'My profile', to: '/profile', icon: 'user' },
];

export default function CommandPalette({ open, onClose }) {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const aiEnabled = useAIStatus();
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const [results, setResults] = useState(null);
  const [recent, setRecent] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const inputRef = useRef(null);
  const listRef = useRef(null);
  const returnFocus = useRef(null);
  const term = useDebounce(query.trim(), 200);

  // Open: remember focus, reset, load recent views. Close: give focus back.
  useEffect(() => {
    if (!open) return undefined;
    returnFocus.current = document.activeElement;
    setQuery('');
    setResults(null);
    setActive(0);
    bookmarkService
      .recent(5)
      .then(setRecent)
      .catch(() => setRecent([]));
    document.body.style.overflow = 'hidden';
    requestAnimationFrame(() => inputRef.current?.focus());
    return () => {
      document.body.style.overflow = '';
      returnFocus.current?.focus?.();
    };
  }, [open]);

  // Live search against the same /search endpoint as the Search page.
  useEffect(() => {
    if (!open || term.length < 2) {
      setResults(null);
      setError(null);
      return undefined;
    }
    let stale = false;
    setLoading(true);
    searchService
      .search({ q: term, size: 6 })
      .then((data) => !stale && (setResults(data), setError(null)))
      .catch((err) => !stale && setError(getErrorMessage(err)))
      .finally(() => !stale && setLoading(false));
    return () => {
      stale = true;
    };
  }, [term, open]);

  const groups = useMemo(() => {
    const role = user?.role;
    const pages = PAGES.filter(
      (p) =>
        (!p.ai || aiEnabled) &&
        (!p.contributor || permissions.seeAllStatuses(role)) &&
        (!p.admin || permissions.manageUsers(role)),
    ).map((p) => ({ id: `page-${p.to}`, label: p.label, icon: p.icon, run: () => navigate(p.to) }));
    const actions = [
      ...(permissions.createArticle(role)
        ? [{ id: 'act-new', label: 'Create a new article', icon: 'plus', run: () => navigate('/articles/new') }]
        : []),
      {
        id: 'act-theme',
        label: theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode',
        icon: theme === 'dark' ? 'sun' : 'moon',
        run: toggleTheme,
      },
    ];
    const q = query.trim().toLowerCase();

    if (!q) {
      return [
        {
          title: 'Recently viewed',
          items: recent.map((r) => ({
            id: `recent-${r.article.id}`,
            label: r.article.title,
            icon: 'file',
            hint: timeAgo(r.viewed_at),
            run: () => navigate(`/articles/${r.article.id}`),
          })),
        },
        { title: 'Actions', items: actions },
        { title: 'Go to', items: pages },
      ].filter((g) => g.items.length);
    }

    const matchingPages = [...actions, ...pages].filter((p) => p.label.toLowerCase().includes(q));
    const articles = (results?.items || []).map(({ article, snippet }) => ({
      id: `article-${article.id}`,
      label: article.title,
      html: highlightTerms(article.title, q.split(/\s+/)),
      sub: snippet,
      icon: 'file',
      status: article.status,
      hint: article.category?.name,
      run: () => navigate(`/articles/${article.id}`),
    }));
    const more = [
      {
        id: 'search-all',
        label: `Search all results for “${query.trim()}”`,
        icon: 'search',
        hint: results ? `${results.total} found` : undefined,
        run: () => navigate(`/search?q=${encodeURIComponent(query.trim())}`),
      },
      ...(aiEnabled
        ? [{ id: 'ask-ai', label: `Ask the AI Assistant: “${query.trim()}”`, icon: 'sparkles', run: () => navigate(`/ask?q=${encodeURIComponent(query.trim())}`) }]
        : []),
    ];
    return [
      { title: 'Articles', items: articles },
      { title: 'Pages & actions', items: matchingPages },
      { title: 'More', items: more },
    ].filter((g) => g.items.length);
  }, [query, results, recent, user, aiEnabled, theme, navigate, toggleTheme]);

  const flat = groups.flatMap((g) => g.items);
  useEffect(() => setActive(0), [query, results]);
  useEffect(() => {
    listRef.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [active]);

  if (!open) return null;

  const choose = (item) => {
    if (!item) return;
    onClose();
    item.run();
  };

  const onKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => (flat.length ? (i + 1) % flat.length : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => (flat.length ? (i - 1 + flat.length) % flat.length : 0));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      choose(flat[active]);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    } else if (e.key === 'Tab') {
      e.preventDefault(); // keep focus inside the dialog
    }
  };

  let index = -1;
  return createPortal(
    <div className="palette-backdrop" onMouseDown={onClose}>
      <div
        className="palette"
        role="dialog"
        aria-modal="true"
        aria-label="Search and jump to"
        onMouseDown={(e) => e.stopPropagation()}
        onKeyDown={onKeyDown}
      >
        <div className="palette-input">
          <Icon name="search" size={18} />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search articles, pages and actions…"
            role="combobox"
            aria-expanded="true"
            aria-controls="palette-list"
            aria-activedescendant={flat[active] ? `palette-${flat[active].id}` : undefined}
            aria-autocomplete="list"
            maxLength={300}
          />
          {loading && <Spinner size={15} />}
          <kbd>Esc</kbd>
        </div>

        <div className="palette-list" id="palette-list" role="listbox" ref={listRef} aria-label="Results">
          {error && (
            <div className="palette-empty">
              <Icon name="alert" size={16} /> {error}
            </div>
          )}
          {!error && query.trim().length >= 2 && results && results.total === 0 && (
            <div className="palette-empty">
              No articles match “{query.trim()}”. Try other words{aiEnabled ? ' or ask the AI Assistant' : ''}.
            </div>
          )}
          {groups.map((g) => (
            <div key={g.title} role="group" aria-label={g.title}>
              <div className="palette-group">{g.title}</div>
              {g.items.map((item) => {
                index += 1;
                const i = index;
                return (
                  <div
                    key={item.id}
                    id={`palette-${item.id}`}
                    role="option"
                    aria-selected={i === active}
                    className={`palette-item ${i === active ? 'active' : ''}`}
                    onMouseMove={() => setActive(i)}
                    onClick={() => choose(item)}
                  >
                    <Icon name={item.icon} size={16} />
                    <span className="palette-item-body">
                      {item.html ? (
                        <span className="palette-item-label" dangerouslySetInnerHTML={{ __html: item.html }} />
                      ) : (
                        <span className="palette-item-label">{item.label}</span>
                      )}
                      {item.sub && <span className="palette-item-sub">{item.sub}</span>}
                    </span>
                    {item.status && item.status !== 'PUBLISHED' && <StatusBadge status={item.status} />}
                    {item.hint && <span className="palette-item-hint">{item.hint}</span>}
                    {i === active && <Icon name="arrowRight" size={14} />}
                  </div>
                );
              })}
            </div>
          ))}
        </div>

        <div className="palette-footer">
          <span>
            <kbd>↑</kbd> <kbd>↓</kbd> to move
          </span>
          <span>
            <kbd>Enter</kbd> to open
          </span>
          <span>
            <kbd>Ctrl</kbd> <kbd>K</kbd> or <kbd>/</kbd> to open anywhere
          </span>
        </div>
      </div>
    </div>,
    document.body,
  );
}
