import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { getErrorMessage, getFieldErrors } from '../api/axiosClient';
import ConfirmDialog from '../components/ConfirmDialog';
import ActionMenu from '../components/ActionMenu';
import CollectionGlyph from '../components/CollectionGlyph';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { FullPageLoader, Spinner } from '../components/Loader';
import MarkdownRenderer from '../components/MarkdownRenderer';
import Modal from '../components/Modal';
import StatusBadge from '../components/StatusBadge';
import { BookmarkButton, useBookmarks } from '../contexts/BookmarksContext';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { useDebounce } from '../hooks/useDebounce';
import { useToast } from '../hooks/useToast';
import { articleService } from '../services/articleService';
import { collectionService } from '../services/collectionService';
import { debounce, emitCollectionsChanged, onArticlesChanged, onCollectionsChanged } from '../utils/events';
import { IMPORT_ACCEPT, importMarkdownFiles } from '../utils/importDocs';
import { COLLECTION_KINDS, formatDate, timeAgo } from '../utils/format';
import { permissions } from '../utils/permissions';

/** Rename, describe and re-classify a collection (PATCH /collections/{id}). */
function EditCollectionModal({ open, collection, onClose, onSaved }) {
  const toast = useToast();
  const [form, setForm] = useState({ name: '', description: '', kind: 'CUSTOM' });
  const [errors, setErrors] = useState({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open) {
      setForm({ name: collection.name, description: collection.description || '', kind: collection.kind || 'CUSTOM' });
      setErrors({});
    }
  }, [open, collection]);

  const save = async (e) => {
    e.preventDefault();
    if (form.name.trim().length < 2) {
      setErrors({ name: 'Name must have at least 2 characters' });
      return;
    }
    setSaving(true);
    try {
      const updated = await collectionService.update(collection.id, {
        name: form.name.trim(),
        description: form.description.trim(),
        kind: form.kind,
      });
      onSaved(updated);
      toast.success('Collection updated');
      onClose();
    } catch (err) {
      const fields = getFieldErrors(err);
      setErrors(Object.keys(fields).length ? fields : { form: getErrorMessage(err) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      title="Edit collection"
      onClose={() => !saving && onClose()}
      footer={
        <>
          <button className="btn btn-ghost" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button className="btn btn-primary" type="submit" form="edit-collection-form" disabled={saving}>
            {saving && <Spinner size={14} />} Save
          </button>
        </>
      }
    >
      {errors.form && (
        <div className="alert alert-danger" role="alert">
          <Icon name="alert" size={16} /> {errors.form}
        </div>
      )}
      <form id="edit-collection-form" className="stack" onSubmit={save} noValidate>
        <label>
          <span className="field-label">Name</span>
          <input
            className={`input ${errors.name ? 'has-error' : ''}`}
            value={form.name}
            maxLength={150}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            aria-invalid={Boolean(errors.name)}
            autoFocus
          />
          {errors.name && <div className="field-error">{errors.name}</div>}
        </label>
        <div>
          <span className="field-label">Kind</span>
          <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Kind">
            {Object.entries(COLLECTION_KINDS).map(([key, k]) => (
              <button
                type="button"
                key={key}
                role="radio"
                aria-checked={form.kind === key}
                className={`chip ${form.kind === key ? 'chip-active' : ''}`}
                onClick={() => setForm({ ...form, kind: key })}
              >
                <Icon name={k.icon} size={12} /> {k.label}
              </button>
            ))}
          </div>
        </div>
        <label>
          <span className="field-label">Description</span>
          <textarea
            className="input textarea-sm"
            rows={3}
            maxLength={2000}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            placeholder="What belongs here, and who is it for?"
          />
        </label>
      </form>
    </Modal>
  );
}

const TABS = [
  { key: 'overview', label: 'Overview' },
  { key: 'documents', label: 'Documents' },
  { key: 'popular', label: 'Popular' },
  { key: 'updated', label: 'Recently updated' },
  { key: 'published', label: 'Recently published' },
  { key: 'stale', label: 'Least recently updated' },
  { key: 'az', label: 'A–Z' },
];

const byDate = (field, dir = -1) => (a, b) => dir * (new Date(a[field] || 0) - new Date(b[field] || 0));

/** The documents a tab shows, in that tab's order. Every order comes from real fields on the API response. */
function documentsFor(tab, articles) {
  const list = [...articles];
  switch (tab) {
    case 'popular':
      return list.sort((a, b) => (b.view_count || 0) - (a.view_count || 0) || byDate('updated_at')(a, b));
    case 'updated':
      return list.sort(byDate('updated_at'));
    case 'published':
      return list.filter((a) => a.published_at).sort(byDate('published_at'));
    case 'stale':
      return list.sort(byDate('updated_at', 1));
    case 'az':
      return list.sort((a, b) => a.title.localeCompare(b.title, undefined, { sensitivity: 'base' }));
    default:
      return list; // "Documents": the collection's own order
  }
}

function docMeta(tab, a, userId) {
  const who = (person) => (person?.id === userId ? 'You' : person?.name || 'Someone');
  switch (tab) {
    case 'popular':
      return `${a.view_count || 0} view${a.view_count === 1 ? '' : 's'} · updated ${timeAgo(a.updated_at)}`;
    case 'updated':
    case 'stale':
      return `Updated ${timeAgo(a.updated_at)}`;
    case 'published':
      return `Published ${timeAgo(a.published_at)}`;
    default:
      return `${who(a.author)} created ${timeAgo(a.created_at)}`;
  }
}


export default function CollectionDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const { isFavorite, toggleCollection } = useBookmarks();
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = TABS.some((t) => t.key === searchParams.get('tab')) ? searchParams.get('tab') : 'documents';
  const { data: collection, loading, error, setData, reload } = useAsync(() => collectionService.get(id), [id]);
  // Live: re-read when this collection or any article changes (here or in another session).
  useEffect(() => {
    const refresh = debounce(reload, 350);
    const offCollections = onCollectionsChanged((changedId) => (!changedId || Number(changedId) === Number(id)) && refresh());
    const offArticles = onArticlesChanged(refresh);
    return () => {
      refresh.cancel();
      offCollections();
      offArticles();
    };
  }, [id, reload]);
  const [filter, setFilter] = useState('');
  const filterRef = useRef(null);
  const fileRef = useRef(null);
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState(false);
  const [query, setQuery] = useState('');
  const debounced = useDebounce(query.trim(), 300);
  const { data: searchResults, loading: searching } = useAsync(
    () => (debounced.length >= 2 ? articleService.list({ q: debounced, size: 8 }) : Promise.resolve(null)),
    [debounced],
  );
  const [busyArticleId, setBusyArticleId] = useState(null);
  const [removing, setRemoving] = useState(null);
  const [deletingCollection, setDeletingCollection] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [working, setWorking] = useState(null); // 'export' | 'import' while a long action runs

  const filtered = useMemo(() => {
    const articles = collection?.articles || [];
    const q = filter.trim().toLowerCase();
    if (!q) return articles;
    return articles.filter((a) =>
      [a.title, a.excerpt, a.category?.name, a.author?.name, ...(a.tags || [])].some((v) => v && v.toLowerCase().includes(q)),
    );
  }, [collection, filter]);

  if (loading && !collection) return <FullPageLoader label="Loading collection…" />;
  if (error || !collection) {
    return (
      <div className="page">
        <EmptyState
          icon="folder"
          title="Collection not found"
          description={getErrorMessage(error, 'This collection does not exist.')}
          action={
            <div className="flex gap-2">
              <button className="btn btn-secondary" onClick={reload}>
                Retry
              </button>
              <Link to="/collections" className="btn btn-primary">
                Back to collections
              </Link>
            </div>
          }
        />
      </div>
    );
  }

  const kind = COLLECTION_KINDS[collection.kind] || COLLECTION_KINDS.CUSTOM;
  const canManage = collection.owner.id === user.id || permissions.manageUsers(user.role);
  const canWrite = permissions.createArticle(user.role);
  const canWriteHere = canManage && canWrite;
  const count = collection.articles.length;
  const starred = isFavorite(collection.id);
  const searching_ = filter.trim().length > 0;
  const activeTab = searching_ && tab === 'overview' ? 'documents' : tab;
  const docs = documentsFor(activeTab, filtered);

  const setTab = (key) => {
    const next = new URLSearchParams(searchParams);
    if (key === 'documents') next.delete('tab');
    else next.set('tab', key);
    setSearchParams(next, { replace: true });
  };

  const onTabKey = (e) => {
    const i = TABS.findIndex((t) => t.key === activeTab);
    const move = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (move === undefined) return;
    e.preventDefault();
    const next = TABS[(i + move + TABS.length) % TABS.length];
    setTab(next.key);
    document.getElementById(`ctab-${next.key}`)?.focus();
  };

  const share = async () => {
    const url = `${window.location.origin}/collections/${collection.id}`;
    let copied = false;
    try {
      await navigator.clipboard.writeText(url);
      copied = true;
    } catch {
      // navigator.clipboard is missing on plain-http addresses other than localhost; use the older copy command.
      const area = document.createElement('textarea');
      area.value = url;
      area.setAttribute('readonly', '');
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      try {
        copied = document.execCommand('copy');
      } catch {
        copied = false;
      }
      area.remove();
    }
    if (copied) toast.success('Link copied. People need a Mini Wiki account to open it.');
    else toast.error(`Could not copy automatically. The link is ${url}`);
  };

  const addArticle = async (article) => {
    setBusyArticleId(article.id);
    try {
      setData(await collectionService.addArticle(collection.id, article.id));
      emitCollectionsChanged(collection.id);
      toast.success(`Added “${article.title}”`);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setBusyArticleId(null);
    }
  };

  const removeArticle = async () => {
    setBusyArticleId(removing.id);
    try {
      setData(await collectionService.removeArticle(collection.id, removing.id));
      emitCollectionsChanged(collection.id);
      toast.success(`Removed “${removing.title}”`);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setBusyArticleId(null);
      setRemoving(null);
    }
  };

  const deleteCollection = async () => {
    setDeleteBusy(true);
    try {
      await collectionService.remove(collection.id);
      emitCollectionsChanged(collection.id);
      toast.success('Collection deleted');
      navigate('/collections', { replace: true });
    } catch (err) {
      toast.error(getErrorMessage(err));
      setDeleteBusy(false);
      setDeletingCollection(false);
    }
  };

  /** Download every document you can read in this collection as one Markdown file. */
  const exportCollection = async () => {
    if (count === 0) {
      toast.info('There is nothing to export yet.');
      return;
    }
    setWorking('export');
    try {
      const full = [];
      for (const a of collection.articles) full.push(await articleService.get(a.id, { track: false }));
      const parts = [`# ${collection.name}`, collection.description || '', ...full.map((a) => `\n---\n\n# ${a.title}\n\n${a.content}`)];
      const blob = new Blob([parts.filter(Boolean).join('\n\n') + '\n'], { type: 'text/markdown;charset=utf-8' });
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = `${collection.name.replace(/[^\w\- ]+/g, '').trim().replace(/\s+/g, '-') || 'collection'}.md`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      toast.success(`Exported ${full.length} document${full.length === 1 ? '' : 's'}`);
    } catch (err) {
      toast.error(getErrorMessage(err, 'Export failed'));
    } finally {
      setWorking(null);
    }
  };

  /** Create a draft article for each chosen Markdown/text file, then add it to this collection. */
  const importFiles = async (fileList) => {
    const files = [...(fileList || [])];
    if (!files.length) return;
    setWorking('import');
    const { created, failed } = await importMarkdownFiles(files, async (article) =>
      setData(await collectionService.addArticle(collection.id, article.id)),
    );
    const done = created.length;
    setWorking(null);
    if (fileRef.current) fileRef.current.value = '';
    if (done) {
      emitCollectionsChanged(collection.id);
      toast.success(`Imported ${done} document${done === 1 ? '' : 's'} as draft${done === 1 ? '' : 's'}. Publish them when ready.`);
    }
    if (failed.length) toast.error(`Not imported: ${failed.join('; ')}`);
  };

  const menuItems = [
    { label: starred ? 'Unstar' : 'Star', icon: 'star', onSelect: () => toggleCollection(collection.id) },
    'divider',
    ...(canWriteHere
      ? [
          { label: 'New document', icon: 'plus', onSelect: () => navigate(`/articles/new?collection=${collection.id}`) },
          { label: 'Import documents…', icon: 'upload', onSelect: () => fileRef.current?.click() },
        ]
      : []),
    ...(canManage
      ? [
          { label: 'Add existing documents…', icon: 'layers', onSelect: () => setAdding(true) },
          { label: 'Edit…', icon: 'edit', onSelect: () => setEditing(true) },
        ]
      : []),
    { label: 'Export…', icon: 'download', onSelect: exportCollection },
    { label: 'Search in collection', icon: 'search', onSelect: () => filterRef.current?.focus() },
    ...(canManage ? ['divider', { label: 'Delete…', icon: 'trash', danger: true, onSelect: () => setDeletingCollection(true) }] : []),
  ].filter((item, i, arr) => item !== 'divider' || (i > 0 && arr[i - 1] !== 'divider' && i < arr.length - 1));

  const existingIds = new Set(collection.articles.map((a) => a.id));
  const results = searchResults?.items || [];

  return (
    <div className="page collection-page">
      <div className="collection-toolbar">
        <label className="collection-search">
          <Icon name="search" size={16} />
          <input
            ref={filterRef}
            type="search"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            onKeyDown={(e) => e.key === 'Escape' && setFilter('')}
            placeholder="Search in collection…"
            aria-label={`Search in ${collection.name}`}
          />
        </label>
        <div className="collection-toolbar-actions">
          {working && (
            <span className="muted-text flex items-center gap-2" role="status">
              <Spinner size={14} /> {working === 'export' ? 'Exporting…' : 'Importing…'}
            </span>
          )}
          <button type="button" className="btn btn-secondary btn-sm" onClick={share}>
            Share
          </button>
          {canWriteHere && (
            <Link className="btn btn-primary btn-sm" to={`/articles/new?collection=${collection.id}`}>
              <Icon name="plus" size={15} /> New doc
            </Link>
          )}
          <ActionMenu label="Collection actions" items={menuItems} />
          <input
            ref={fileRef}
            type="file"
            accept={IMPORT_ACCEPT}
            multiple
            hidden
            onChange={(e) => importFiles(e.target.files)}
          />
        </div>
      </div>

      <div className="collection-body">
        <header className="collection-head">
          <h1 className="collection-title">
            <span className="collection-title-icon" style={{ color: collection.color || kind.color }} aria-hidden="true">
              <CollectionGlyph size={34} />
            </span>
            <span>{collection.name}</span>
            {starred && <Icon name="star" size={18} className="collection-star" aria-label="Starred" />}
          </h1>
          <div className="collection-sub">
            <Icon name={kind.icon} size={14} /> {kind.label}
            <span aria-hidden="true">•</span>
            {count} document{count === 1 ? '' : 's'}
          </div>
        </header>

        <div className="collection-tabs" role="tablist" aria-label="Collection views" onKeyDown={onTabKey}>
          {TABS.map((t) => (
            <button
              key={t.key}
              id={`ctab-${t.key}`}
              type="button"
              role="tab"
              aria-selected={activeTab === t.key}
              aria-controls="collection-panel"
              tabIndex={activeTab === t.key ? 0 : -1}
              className={`collection-tab ${activeTab === t.key ? 'active' : ''}`}
              onClick={() => setTab(t.key)}
            >
              {t.label}
            </button>
          ))}
        </div>

        <section id="collection-panel" role="tabpanel" aria-labelledby={`ctab-${activeTab}`} className="collection-panel">
          {activeTab === 'overview' ? (
            <div className="collection-overview">
              {collection.description ? (
                <MarkdownRenderer content={collection.description} />
              ) : (
                <p className="muted-text">This collection has no description yet.</p>
              )}
              <p className="collection-overview-meta">
                Created by {collection.owner.id === user.id ? 'you' : collection.owner.name} {timeAgo(collection.created_at)} · updated{' '}
                {timeAgo(collection.updated_at)}
              </p>
              {canManage && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setEditing(true)}>
                  <Icon name="edit" size={14} /> {collection.description ? 'Edit description' : 'Add a description'}
                </button>
              )}
            </div>
          ) : count === 0 ? (
            <EmptyState
              icon="layers"
              title="This collection is empty"
              description={canManage ? 'Write a new document here, import files, or add documents that already exist.' : 'Nothing has been added yet. Check back later.'}
              action={
                canManage && (
                  <div className="flex flex-wrap justify-center gap-2">
                    {canWriteHere && (
                      <Link className="btn btn-primary" to={`/articles/new?collection=${collection.id}`}>
                        <Icon name="plus" size={15} /> New doc
                      </Link>
                    )}
                    <button className="btn btn-secondary" onClick={() => setAdding(true)}>
                      <Icon name="layers" size={15} /> Add existing documents
                    </button>
                  </div>
                )
              }
            />
          ) : docs.length === 0 ? (
            <div className="collection-empty" role="status">
              {searching_ ? (
                <>
                  No documents match “{filter.trim()}”.{' '}
                  <button type="button" className="link-btn" onClick={() => setFilter('')}>
                    Clear search
                  </button>
                </>
              ) : activeTab === 'published' ? (
                'None of these documents have been published yet.'
              ) : (
                'Nothing to show here.'
              )}
            </div>
          ) : (
            <>
              {searching_ && (
                <p className="collection-result-count" role="status">
                  {docs.length} result{docs.length === 1 ? '' : 's'} for “{filter.trim()}”
                </p>
              )}
              <ul className="collection-docs" aria-label={`Documents in ${collection.name}`}>
                {docs.map((a) => (
                  <li key={a.id} className="collection-doc">
                    <Icon name="doc" size={19} className="collection-doc-icon" />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Link to={`/articles/${a.id}`} className="collection-doc-title">
                          {a.title}
                        </Link>
                        {a.status !== 'PUBLISHED' && <StatusBadge status={a.status} />}
                      </div>
                      <div className="collection-doc-meta" title={formatDate(a.updated_at)}>
                        {docMeta(activeTab, a, user.id)}
                      </div>
                    </div>
                    <div className="collection-doc-actions">
                      <BookmarkButton articleId={a.id} compact />
                      {canManage && (
                        <button
                          className="icon-btn icon-btn-sm danger"
                          onClick={() => setRemoving(a)}
                          disabled={busyArticleId === a.id}
                          title="Remove from collection"
                          aria-label={`Remove ${a.title} from this collection`}
                        >
                          {busyArticleId === a.id ? <Spinner size={14} /> : <Icon name="x" size={14} />}
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      </div>

      <Modal
        open={adding}
        onClose={() => {
          setAdding(false);
          setQuery('');
        }}
        title="Add existing documents"
        subtitle="Search by title, tag or category."
        width={560}
      >
        <div className="toolbar-search" style={{ marginBottom: 12 }}>
          <Icon name="search" size={17} />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search articles…" autoFocus aria-label="Search articles to add" />
          {searching && debounced.length >= 2 && <Spinner size={14} />}
        </div>
        <div className="stack" aria-live="polite">
          {debounced.length < 2 && <p className="muted-text">Type at least 2 characters to search.</p>}
          {debounced.length >= 2 && !searching && results.length === 0 && <p className="muted-text">No articles match “{debounced}”.</p>}
          {results.map((a) => {
            const already = existingIds.has(a.id);
            return (
              <div key={a.id} className="recent-item">
                <span className="recent-icon">
                  <Icon name="file" size={16} />
                </span>
                <div className="recent-body">
                  <div className="recent-title">{a.title}</div>
                  <div className="recent-meta">
                    {a.category?.name || 'Uncategorized'} · {a.author.name}
                  </div>
                </div>
                {already ? (
                  <span className="badge badge-success">
                    <Icon name="check" size={11} /> Added
                  </span>
                ) : (
                  <button className="btn btn-secondary btn-sm" onClick={() => addArticle(a)} disabled={busyArticleId === a.id}>
                    {busyArticleId === a.id ? <Spinner size={13} /> : <Icon name="plus" size={13} />} Add
                  </button>
                )}
              </div>
            );
          })}
        </div>
      </Modal>

      <EditCollectionModal
        open={editing}
        collection={collection}
        onClose={() => setEditing(false)}
        onSaved={(updated) => {
          setData((c) => ({ ...c, ...updated }));
          emitCollectionsChanged(collection.id);
        }}
      />

      <ConfirmDialog
        open={Boolean(removing)}
        title={`Remove “${removing?.title}”?`}
        message="This only removes the document from this collection; the document itself is unaffected."
        confirmLabel="Remove"
        loading={Boolean(removing) && busyArticleId === removing?.id}
        onConfirm={removeArticle}
        onCancel={() => setRemoving(null)}
      />

      <ConfirmDialog
        open={deletingCollection}
        title={`Delete “${collection.name}”?`}
        message="This deletes the collection grouping. Documents inside are unaffected."
        confirmLabel="Delete collection"
        tone="danger"
        loading={deleteBusy}
        onConfirm={deleteCollection}
        onCancel={() => setDeletingCollection(false)}
      />
    </div>
  );
}
