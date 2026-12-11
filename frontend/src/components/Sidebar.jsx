import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import logo from '../assets/logo.svg';
import { useBookmarks } from '../contexts/BookmarksContext';
import { useAIStatus } from '../hooks/useAIStatus';
import { useAuth } from '../hooks/useAuth';
import { useTheme } from '../hooks/useTheme';
import { useToast } from '../hooks/useToast';
import { collectionService } from '../services/collectionService';
import { bookmarkService } from '../services/workspaceServices';
import { debounce, onArticlesChanged, onCollectionsChanged } from '../utils/events';
import { COLLECTION_KINDS } from '../utils/format';
import { IMPORT_ACCEPT, importMarkdownFiles } from '../utils/importDocs';
import { permissions } from '../utils/permissions';
import Avatar from './Avatar';
import CollectionGlyph from './CollectionGlyph';
import Icon from './Icon';
import NotificationBell from './NotificationBell';
import RoleBadge from './RoleBadge';

/** Workspace pages beyond the Outline-style core (Home, Search, Drafts, Collections). */
const WORKSPACE = [
  { to: '/articles', label: 'All articles', icon: 'book', end: true, excludeQuery: true },
  { to: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
  { to: '/bookmarks', label: 'Saved & recent', icon: 'bookmark' },
  { to: '/ask', label: 'AI Assistant', icon: 'sparkles', requiresAI: true },
  { to: '/categories', label: 'Categories', icon: 'folder' },
  { to: '/reviews', label: 'Review queue', icon: 'inbox', show: permissions.seeAllStatuses },
  { to: '/activity', label: 'Activity', icon: 'activity' },
  { to: '/analytics', label: 'Analytics', icon: 'barChart', show: permissions.seeAllStatuses },
  { to: '/health', label: 'Knowledge health', icon: 'heartPulse', show: permissions.seeAllStatuses },
];

const STORAGE_KEY = 'miniwiki.sidebar';
const loadPrefs = () => {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || {};
  } catch {
    return {};
  }
};

function NavItem({ to, label, icon, end, isActive, onNavigate }) {
  const location = useLocation();
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive: routeActive }) => `nav-link ${(isActive ? isActive(location) : routeActive) ? 'active' : ''}`}
      aria-current={isActive ? (isActive(location) ? 'page' : undefined) : undefined}
      onClick={onNavigate}
    >
      <Icon name={icon} size={17} />
      <span className="truncate">{label}</span>
    </NavLink>
  );
}

function SectionLabel({ title, open, onToggle, controls, action }) {
  return (
    <div className="nav-section-header">
      <button type="button" className="nav-section-title" onClick={onToggle} aria-expanded={open} aria-controls={controls}>
        {title}
        <Icon name="chevronRight" size={12} className={`nav-chevron ${open ? 'open' : ''}`} />
      </button>
      {action}
    </div>
  );
}

/** One collection: the row opens it, the chevron (shown on hover) lists its documents. */
function CollectionNode({ collection, expanded, onToggle, onNavigate, revision }) {
  const location = useLocation();
  const [articles, setArticles] = useState(null);
  const [failed, setFailed] = useState(false);
  const kind = COLLECTION_KINDS[collection.kind] || COLLECTION_KINDS.CUSTOM;

  useEffect(() => {
    if (!expanded) return undefined;
    let stale = false;
    setFailed(false);
    collectionService
      .get(collection.id)
      .then((c) => !stale && setArticles(c.articles))
      .catch(() => !stale && setFailed(true));
    return () => {
      stale = true;
    };
  }, [expanded, collection.id, revision]);

  const listId = `tree-${collection.id}`;
  return (
    <li>
      <div className="tree-row">
        <button
          type="button"
          className="tree-toggle"
          onClick={onToggle}
          aria-expanded={expanded}
          aria-controls={listId}
          aria-label={`${expanded ? 'Collapse' : 'Expand'} ${collection.name}`}
        >
          <Icon name="chevronRight" size={12} className={`nav-chevron ${expanded ? 'open' : ''}`} />
        </button>
        <NavLink
          to={`/collections/${collection.id}`}
          end
          className={({ isActive }) => `tree-link ${isActive ? 'active' : ''}`}
          onClick={onNavigate}
        >
          <CollectionGlyph color={collection.color || kind.color} />
          <span className="truncate">{collection.name}</span>
        </NavLink>
      </div>
      {expanded && (
        <ul className="tree-children" id={listId}>
          {failed && <li className="tree-note">Couldn’t load documents</li>}
          {!failed && articles === null && <li className="tree-note">Loading…</li>}
          {articles?.length === 0 && <li className="tree-note">No documents yet</li>}
          {articles?.slice(0, 10).map((a) => {
            const here = location.pathname === `/articles/${a.id}`;
            return (
              <li key={a.id}>
                <Link
                  to={`/articles/${a.id}`}
                  className={`tree-leaf ${here ? 'active' : ''}`}
                  aria-current={here ? 'page' : undefined}
                  onClick={onNavigate}
                >
                  <span className="truncate">{a.title}</span>
                </Link>
              </li>
            );
          })}
          {articles?.length > 10 && (
            <li>
              <Link to={`/collections/${collection.id}`} className="tree-leaf tree-more" onClick={onNavigate}>
                View all {articles.length}
              </Link>
            </li>
          )}
        </ul>
      )}
    </li>
  );
}

/** Account menu behind your name in the sidebar footer; opens upwards. */
function AccountMenu({ onNavigate }) {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const role = user?.role;

  useEffect(() => {
    if (!open) return undefined;
    const onClick = (e) => !ref.current?.contains(e.target) && setOpen(false);
    const onKey = (e) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', onClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const go = () => {
    setOpen(false);
    onNavigate?.();
  };

  return (
    <div className="account-menu" ref={ref}>
      <button
        type="button"
        className="account-trigger"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Account menu"
      >
        <Avatar name={user?.name} size={28} />
        <span className="account-name truncate">{user?.name}</span>
        <Icon name="more" size={16} />
      </button>
      {open && (
        <div className="dropdown account-dropdown" role="menu">
          <div className="dropdown-header">
            <Avatar name={user?.name} size={36} />
            <div className="min-w-0">
              <div className="dropdown-name truncate">{user?.name}</div>
              <div className="dropdown-email truncate">{user?.email}</div>
              <RoleBadge role={role} />
            </div>
          </div>
          <Link to="/profile" className="dropdown-item" role="menuitem" onClick={go}>
            <Icon name="user" size={16} /> Profile
          </Link>
          <Link to="/notifications" className="dropdown-item" role="menuitem" onClick={go}>
            <Icon name="bell" size={16} /> Notifications
          </Link>
          <button type="button" className="dropdown-item" role="menuitem" onClick={toggleTheme}>
            <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={16} />
            {theme === 'dark' ? 'Light mode' : 'Dark mode'}
          </button>
          {permissions.manageUsers(role) && (
            <>
              <Link to="/admin" className="dropdown-item" role="menuitem" onClick={go}>
                <Icon name="settings" size={16} /> Admin panel
              </Link>
              <Link to="/users" className="dropdown-item" role="menuitem" onClick={go}>
                <Icon name="users" size={16} /> Members
              </Link>
            </>
          )}
          <button type="button" className="dropdown-item danger" role="menuitem" onClick={logout}>
            <Icon name="logout" size={16} /> Sign out
          </button>
        </div>
      )}
    </div>
  );
}

export default function Sidebar({ open, onClose }) {
  const { user } = useAuth();
  const aiEnabled = useAIStatus();
  const bookmarks = useBookmarks();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const fileRef = useRef(null);
  const [importing, setImporting] = useState(false);
  const [prefs, setPrefs] = useState(loadPrefs);
  const [collections, setCollections] = useState(null);
  const [starred, setStarred] = useState({ articles: [], collections: [] });
  const role = user?.role;
  const canWrite = permissions.createArticle(role);
  const isAdmin = permissions.manageUsers(role);

  const updatePrefs = useCallback((patch) => {
    setPrefs((p) => {
      const next = { ...p, ...patch };
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      return next;
    });
  }, []);
  const sectionOpen = (key) => prefs.sections?.[key] ?? true;
  const toggleSection = (key) => updatePrefs({ sections: { ...prefs.sections, [key]: !sectionOpen(key) } });
  const expanded = new Set(prefs.expanded || []);
  const toggleCollection = (id) => {
    const next = new Set(expanded);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    updatePrefs({ expanded: [...next] });
  };
  // The collection you are looking at is always open, like Outline.
  const currentCollection = Number(location.pathname.match(/^\/collections\/(\d+)/)?.[1]) || null;

  // Reload collections on entering/leaving collection pages and whenever a page reports a change.
  const collectionsKey = location.pathname.startsWith('/collections') ? location.pathname : 'elsewhere';
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const bump = debounce(() => setRevision((r) => r + 1), 400);
    const offCollections = onCollectionsChanged(bump);
    const offArticles = onArticlesChanged(bump);
    return () => {
      bump.cancel();
      offCollections();
      offArticles();
    };
  }, []);
  useEffect(() => {
    collectionService
      .list()
      .then(setCollections)
      .catch(() => setCollections([]));
  }, [collectionsKey, revision]);

  useEffect(() => {
    bookmarkService
      .overview()
      .then((o) => setStarred({ articles: o.articles.map((s) => s.article), collections: o.collections }))
      .catch(() => {});
  }, [bookmarks.revision]);

  const close = () => onClose?.();
  const draftsSearch = `?status=DRAFT&author_id=${user?.id}`;
  const isDrafts = (loc) => loc.pathname === '/articles' && loc.search === draftsSearch;
  const isArchive = (loc) => loc.pathname === '/articles' && new URLSearchParams(loc.search).get('status') === 'ARCHIVED';
  const isAllArticles = (loc) => loc.pathname === '/articles' && !isDrafts(loc) && !isArchive(loc);
  const hasStarred = starred.articles.length + starred.collections.length > 0;

  const importDocs = async (files) => {
    if (!files?.length) return;
    setImporting(true);
    const { created, failed } = await importMarkdownFiles(files);
    setImporting(false);
    if (fileRef.current) fileRef.current.value = '';
    if (created.length === 1) {
      toast.success(`Imported “${created[0].title}” as a draft`);
      navigate(`/articles/${created[0].id}`);
    } else if (created.length > 1) {
      toast.success(`Imported ${created.length} documents as drafts`);
      navigate(`/articles${draftsSearch}`);
    }
    if (failed.length) toast.error(`Not imported: ${failed.join('; ')}`);
    if (created.length) close();
  };

  return (
    <>
      <div className={`sidebar-overlay ${open ? 'show' : ''}`} onClick={onClose} aria-hidden="true" />
      <aside className={`sidebar ${open ? 'open' : ''}`} aria-label="Main navigation">
        <Link to="/" className="sidebar-brand" onClick={close}>
          <img src={logo} alt="" width={26} height={26} />
          <span className="brand-name">Mini Wiki</span>
        </Link>

        <nav className="sidebar-nav">
          <div className="nav-section">
            <NavItem to="/" label="Home" icon="homeSolid" end onNavigate={close} />
            <NavItem to="/search" label="Search" icon="search" onNavigate={close} />
            {canWrite && <NavItem to={`/articles${draftsSearch}`} label="Drafts" icon="draftSolid" isActive={isDrafts} onNavigate={close} />}
          </div>

          {hasStarred && (
            <div className="nav-section">
              <SectionLabel title="Starred" open={sectionOpen('starred')} onToggle={() => toggleSection('starred')} controls="nav-starred" />
              {sectionOpen('starred') && (
                <ul className="tree" id="nav-starred">
                  {starred.collections.map((c) => (
                    <li key={`c-${c.id}`}>
                      <NavLink to={`/collections/${c.id}`} end className={({ isActive }) => `tree-link flat ${isActive ? 'active' : ''}`} onClick={close}>
                        <Icon name="star" size={15} />
                        <span className="truncate">{c.name}</span>
                      </NavLink>
                    </li>
                  ))}
                  {starred.articles.slice(0, 8).map((a) => (
                    <li key={`a-${a.id}`}>
                      <NavLink to={`/articles/${a.id}`} end className={({ isActive }) => `tree-link flat ${isActive ? 'active' : ''}`} onClick={close}>
                        <Icon name="file" size={15} />
                        <span className="truncate">{a.title}</span>
                      </NavLink>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <div className="nav-section">
            <SectionLabel
              title="Collections"
              open={sectionOpen('collections')}
              onToggle={() => toggleSection('collections')}
              controls="nav-collections"
              action={
                <Link to="/collections" className="nav-section-action" onClick={close} title="All collections" aria-label="All collections">
                  <Icon name="layers" size={14} />
                </Link>
              }
            />
            {sectionOpen('collections') && (
              <ul className="tree" id="nav-collections">
                {collections === null && <li className="tree-note">Loading…</li>}
                {collections?.length === 0 && <li className="tree-note">No collections yet.</li>}
                {collections?.map((c) => (
                  <CollectionNode
                    key={c.id}
                    collection={c}
                    expanded={expanded.has(c.id) || c.id === currentCollection}
                    onToggle={() => toggleCollection(c.id)}
                    onNavigate={close}
                    revision={revision}
                  />
                ))}
                {canWrite && (
                  <li>
                    <Link to="/collections?new=1" className="tree-link flat tree-new" onClick={close}>
                      <Icon name="plus" size={16} />
                      <span>New collection</span>
                    </Link>
                  </li>
                )}
              </ul>
            )}
          </div>

          {canWrite && (
            <div className="nav-section">
              <div className="nav-section-header">
                <span className="nav-section-title static">Personal</span>
              </div>
              <Link to="/articles/new" className="nav-link" onClick={close}>
                <Icon name="plus" size={17} />
                <span>New doc</span>
              </Link>
            </div>
          )}

          <div className="nav-section">
            <SectionLabel title="Workspace" open={sectionOpen('workspace')} onToggle={() => toggleSection('workspace')} controls="nav-workspace" />
            {sectionOpen('workspace') && (
              <div id="nav-workspace">
                {WORKSPACE.filter((i) => (!i.requiresAI || aiEnabled) && (!i.show || i.show(role))).map((item) => (
                  <NavItem
                    key={item.to}
                    to={item.to}
                    label={item.label}
                    icon={item.icon}
                    end={item.end}
                    isActive={item.excludeQuery ? isAllArticles : undefined}
                    onNavigate={close}
                  />
                ))}
              </div>
            )}
          </div>

          {permissions.seeAllStatuses(role) && (
            <div className="nav-section">
              <NavItem to="/articles?status=ARCHIVED" label="Archive" icon="archiveSolid" isActive={isArchive} onNavigate={close} />
            </div>
          )}
        </nav>

        <div className="sidebar-bottom">
          {isAdmin && <NavItem to="/trash" label="Trash" icon="trashSolid" onNavigate={close} />}
          {canWrite && (
            <>
              <button type="button" className="nav-link" onClick={() => fileRef.current?.click()} disabled={importing}>
                <Icon name="download" size={17} />
                <span>{importing ? 'Importing…' : 'Import docs'}</span>
              </button>
              <input
                ref={fileRef}
                type="file"
                accept={IMPORT_ACCEPT}
                multiple
                hidden
                onChange={(e) => importDocs(e.target.files)}
                aria-label="Import Markdown or text files"
              />
            </>
          )}
          {isAdmin && (
            <Link to="/users?new=1" className="nav-link" onClick={close}>
              <Icon name="plus" size={17} />
              <span>Invite people…</span>
            </Link>
          )}
        </div>

        <div className="sidebar-footer">
          <AccountMenu onNavigate={close} />
          <NotificationBell />
        </div>
      </aside>
    </>
  );
}
