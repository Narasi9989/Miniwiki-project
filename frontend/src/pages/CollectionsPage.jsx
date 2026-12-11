import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import ConfirmDialog from '../components/ConfirmDialog';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { Skeleton, Spinner } from '../components/Loader';
import Modal from '../components/Modal';
import PageHeader from '../components/PageHeader';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { collectionService } from '../services/collectionService';
import { emitCollectionsChanged } from '../utils/events';
import { BookmarkButton } from '../contexts/BookmarksContext';
import { COLLECTION_KINDS, formatDate } from '../utils/format';
import { permissions } from '../utils/permissions';

const EMPTY_FORM = { name: '', description: '', kind: 'CUSTOM' };

export default function CollectionsPage() {
  const { user } = useAuth();
  const toast = useToast();
  const { data: collections, loading, error, reload, setData } = useAsync(() => collectionService.list(), []);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [kindFilter, setKindFilter] = useState('');
  const visible = collections?.filter((c) => !kindFilter || c.kind === kindFilter);

  const canCreate = permissions.createArticle(user.role);
  // The sidebar's "New collection" link opens the create dialog with ?new=1.
  const [searchParams, setSearchParams] = useSearchParams();
  useEffect(() => {
    if (searchParams.get('new') !== '1') return;
    if (canCreate) setCreating(true);
    setSearchParams({}, { replace: true });
  }, [searchParams, setSearchParams, canCreate]);

  const canManage = (collection) => collection.owner.id === user.id || permissions.manageUsers(user.role);

  const createCollection = async (e) => {
    e.preventDefault();
    if (form.name.trim().length < 2) {
      setFormError('Name must have at least 2 characters');
      return;
    }
    setSaving(true);
    setFormError('');
    try {
      const created = await collectionService.create({
        name: form.name.trim(),
        description: form.description.trim() || null,
        kind: form.kind,
      });
      emitCollectionsChanged(created.id);
      toast.success(`Collection "${created.name}" created`);
      setCreating(false);
      setForm(EMPTY_FORM);
      reload();
    } catch (err) {
      setFormError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const confirmDelete = async () => {
    setDeleteBusy(true);
    try {
      await collectionService.remove(deleting.id);
      emitCollectionsChanged(deleting.id);
      toast.success('Collection deleted');
      setData((items) => items.filter((c) => c.id !== deleting.id));
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setDeleteBusy(false);
      setDeleting(null);
    }
  };

  return (
    <div className="page">
      <PageHeader
        eyebrow="Workspace"
        title="Collections"
        subtitle="Curated groupings of articles, like onboarding guides or runbooks."
        actions={
          canCreate && (
            <button
              className="btn btn-primary"
              onClick={() => {
                setForm(EMPTY_FORM);
                setFormError('');
                setCreating(true);
              }}
            >
              <Icon name="plus" size={16} /> Create collection
            </button>
          )
        }
      />

      {collections?.length > 0 && (
        <div className="segmented mb-4" role="radiogroup" aria-label="Filter by kind">
          <button role="radio" aria-checked={!kindFilter} className={!kindFilter ? 'active' : ''} onClick={() => setKindFilter('')}>
            All <span className="count-pill">{collections.length}</span>
          </button>
          {Object.entries(COLLECTION_KINDS).map(([key, k]) => {
            const n = collections.filter((c) => c.kind === key).length;
            if (!n) return null;
            return (
              <button key={key} role="radio" aria-checked={kindFilter === key} className={kindFilter === key ? 'active' : ''} onClick={() => setKindFilter(key)}>
                <Icon name={k.icon} size={13} /> {k.label} <span className="count-pill">{n}</span>
              </button>
            );
          })}
        </div>
      )}

      {error && <EmptyState icon="alert" title="Couldn't load collections" description={getErrorMessage(error)} />}

      {!error && loading && !collections && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <div className="card panel" key={i}>
              <Skeleton height={20} width="60%" />
              <Skeleton height={14} width="90%" style={{ marginTop: 10 }} />
            </div>
          ))}
        </div>
      )}

      {!error && collections?.length === 0 && (
        <EmptyState
          icon="folder"
          title="No collections yet"
          description="Group related articles together, e.g. Onboarding, Runbooks or Policies."
        />
      )}

      {!error && collections?.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {visible.map((c) => {
            const kind = COLLECTION_KINDS[c.kind] || COLLECTION_KINDS.CUSTOM;
            return (
            <div key={c.id} className="card panel relative flex flex-col gap-2">
              <Link to={`/collections/${c.id}`} className="flex items-center gap-3 pr-16 text-[var(--text)] no-underline">
                <span className="kind-icon" style={{ background: c.color || kind.color }}>
                  <Icon name={c.icon || kind.icon} size={18} />
                </span>
                <span className="min-w-0">
                  <span className="block text-base font-semibold">{c.name}</span>
                  <span className="block text-xs text-[var(--text-3)]">{kind.label}</span>
                </span>
              </Link>
              {c.description && <p className="muted-text line-clamp-2">{c.description}</p>}
              <div className="mt-auto flex items-center justify-between text-xs text-[var(--text-3)]">
                <span>{c.article_count} article{c.article_count === 1 ? '' : 's'}</span>
                <span>Updated {formatDate(c.updated_at)}</span>
              </div>
              <div className="absolute right-3 top-3 flex items-center gap-1">
              <BookmarkButton collectionId={c.id} compact />
              {canManage(c) && (
                <button
                  type="button"
                  className="icon-btn icon-btn-sm danger"
                  onClick={() => setDeleting(c)}
                  aria-label={`Delete ${c.name}`}
                  title="Delete collection"
                >
                  <Icon name="trash" size={14} />
                </button>
              )}
              </div>
            </div>
            );
          })}
        </div>
      )}

      <Modal
        open={creating}
        title="Create collection"
        subtitle="Give it a name authors will recognize."
        onClose={() => !saving && setCreating(false)}
        footer={
          <>
            <button className="btn btn-ghost" onClick={() => setCreating(false)} disabled={saving}>
              Cancel
            </button>
            <button className="btn btn-primary" type="submit" form="collection-form" disabled={saving}>
              {saving && <Spinner size={14} />} Create
            </button>
          </>
        }
      >
        {formError && (
          <div className="alert alert-danger">
            <Icon name="alert" size={16} /> {formError}
          </div>
        )}
        <form id="collection-form" className="stack" onSubmit={createCollection} noValidate>
          <label>
            <span className="field-label">Name</span>
            <input
              className="input"
              placeholder="e.g. Engineering Playbooks"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              autoFocus
            />
          </label>
          <div>
            <span className="field-label">Kind</span>
            <div className="flex flex-wrap gap-2">
              {Object.entries(COLLECTION_KINDS).map(([key, k]) => (
                <button
                  type="button"
                  key={key}
                  className={`chip ${form.kind === key ? 'chip-active' : ''}`}
                  onClick={() => setForm({ ...form, kind: key })}
                  aria-pressed={form.kind === key}
                >
                  <Icon name={k.icon} size={12} /> {k.label}
                </button>
              ))}
            </div>
          </div>
          <label>
            <span className="field-label">Description (optional)</span>
            <textarea
              className="input textarea-sm"
              rows={3}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
          </label>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleting)}
        title={`Delete ${deleting?.name}?`}
        message="Articles inside stay untouched; only the collection grouping is removed."
        confirmLabel="Delete collection"
        loading={deleteBusy}
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
}
