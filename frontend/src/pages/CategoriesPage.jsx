import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { getErrorMessage, getFieldErrors } from '../api/axiosClient';
import ConfirmDialog from '../components/ConfirmDialog';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { Skeleton, Spinner } from '../components/Loader';
import Modal from '../components/Modal';
import PageHeader from '../components/PageHeader';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { categoryService } from '../services/categoryService';
import { colorFor, timeAgo } from '../utils/format';
import { permissions } from '../utils/permissions';

const EMPTY_FORM = { name: '', description: '' };

export default function CategoriesPage() {
  const { user } = useAuth();
  const toast = useToast();
  const canManage = permissions.manageCategories(user.role);
  const { data: categories, loading, error, reload } = useAsync(() => categoryService.list(), []);
  const [filter, setFilter] = useState('');
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [errors, setErrors] = useState({});
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(null);
  const [deleteBusy, setDeleteBusy] = useState(false);

  const visible = useMemo(
    () =>
      (categories || []).filter(
        (c) =>
          c.name.toLowerCase().includes(filter.toLowerCase()) ||
          (c.description || '').toLowerCase().includes(filter.toLowerCase()),
      ),
    [categories, filter],
  );

  const totalArticles = (categories || []).reduce((sum, c) => sum + c.article_count, 0);

  const openCreate = () => {
    setEditing('new');
    setForm(EMPTY_FORM);
    setErrors({});
  };

  const openEdit = (category) => {
    setEditing(category);
    setForm({ name: category.name, description: category.description || '' });
    setErrors({});
  };

  const save = async (e) => {
    e.preventDefault();
    const name = form.name.trim();
    if (name.length < 2) {
      setErrors({ name: 'Name must be at least 2 characters' });
      return;
    }
    setSaving(true);
    try {
      const payload = { name, description: form.description.trim() || null };
      if (editing === 'new') {
        await categoryService.create(payload);
        toast.success(`Category “${name}” created`);
      } else {
        await categoryService.update(editing.id, payload);
        toast.success('Category updated');
      }
      setEditing(null);
      reload();
    } catch (err) {
      const fieldErrors = getFieldErrors(err);
      setErrors(Object.keys(fieldErrors).length ? fieldErrors : { name: getErrorMessage(err) });
    } finally {
      setSaving(false);
    }
  };

  const confirmDelete = async () => {
    setDeleteBusy(true);
    try {
      await categoryService.remove(deleting.id);
      toast.success(`Category “${deleting.name}” deleted`);
      setDeleting(null);
      reload();
    } catch (err) {
      toast.error(getErrorMessage(err));
      setDeleting(null);
    } finally {
      setDeleteBusy(false);
    }
  };

  return (
    <div className="page">
      <PageHeader
        eyebrow={canManage ? 'Administration' : 'Browse'}
        title="Categories"
        subtitle={
          categories
            ? `${categories.length} categories · ${totalArticles} articles organised`
            : 'Organise knowledge into categories'
        }
        actions={
          canManage && (
            <button className="btn btn-primary" onClick={openCreate}>
              <Icon name="plus" size={16} /> New category
            </button>
          )
        }
      />

      <div className="card toolbar">
        <div className="toolbar-search">
          <Icon name="search" size={17} />
          <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter categories…" />
        </div>
      </div>

      {error && (
        <EmptyState
          icon="alert"
          title="Couldn't load categories"
          description={getErrorMessage(error)}
          action={
            <button className="btn btn-primary" onClick={reload}>
              Retry
            </button>
          }
        />
      )}

      <div className="category-grid">
        {loading &&
          !categories &&
          Array.from({ length: 6 }).map((_, i) => (
            <div className="card category-card" key={i}>
              <Skeleton width={44} height={44} radius={12} />
              <Skeleton width="60%" height={18} style={{ marginTop: 16 }} />
              <Skeleton height={12} style={{ marginTop: 12 }} />
            </div>
          ))}

        {visible.map((c, i) => (
          <div className="card category-card" key={c.id} style={{ animationDelay: `${i * 40}ms` }}>
            <div className="category-card-top">
              <span className="category-icon" style={{ background: `${colorFor(c.name)}1f`, color: colorFor(c.name) }}>
                <Icon name="folder" size={22} />
              </span>
              {canManage && (
                <div className="row-actions">
                  <button className="icon-btn icon-btn-sm" onClick={() => openEdit(c)} title="Edit" aria-label={`Edit ${c.name}`}>
                    <Icon name="edit" size={15} />
                  </button>
                  <button
                    className="icon-btn icon-btn-sm danger"
                    onClick={() => setDeleting(c)}
                    title="Delete"
                    aria-label={`Delete ${c.name}`}
                  >
                    <Icon name="trash" size={15} />
                  </button>
                </div>
              )}
            </div>
            <h3>{c.name}</h3>
            <p>{c.description || <span className="muted-text">No description</span>}</p>
            <div className="category-card-footer">
              <Link to={`/articles?category_id=${c.id}`} className="link-btn">
                {c.article_count} article{c.article_count === 1 ? '' : 's'} <Icon name="arrowRight" size={14} />
              </Link>
              <span className="muted-text">Updated {timeAgo(c.updated_at)}</span>
            </div>
          </div>
        ))}
      </div>

      {categories && visible.length === 0 && (
        <EmptyState
          icon="folder"
          title={filter ? 'No matching categories' : 'No categories yet'}
          description={filter ? 'Try a different filter.' : 'Create your first category to organise articles.'}
          action={
            canManage &&
            !filter && (
              <button className="btn btn-primary" onClick={openCreate}>
                <Icon name="plus" size={16} /> New category
              </button>
            )
          }
        />
      )}

      <Modal
        open={Boolean(editing)}
        title={editing === 'new' ? 'New category' : 'Edit category'}
        subtitle="Categories group related articles together."
        onClose={() => !saving && setEditing(null)}
        footer={
          <>
            <button className="btn btn-ghost" onClick={() => setEditing(null)} disabled={saving}>
              Cancel
            </button>
            <button className="btn btn-primary" form="category-form" type="submit" disabled={saving}>
              {saving && <Spinner size={14} />}
              {editing === 'new' ? 'Create category' : 'Save changes'}
            </button>
          </>
        }
      >
        <form id="category-form" onSubmit={save} noValidate className="stack">
          <label>
            <span className="field-label">Name</span>
            <input
              className={`input ${errors.name ? 'has-error' : ''}`}
              value={form.name}
              maxLength={100}
              autoFocus
              onChange={(e) => {
                setForm({ ...form, name: e.target.value });
                setErrors({});
              }}
              placeholder="e.g. Engineering"
            />
            {errors.name && <div className="field-error">{errors.name}</div>}
          </label>
          <label>
            <span className="field-label">Description</span>
            <textarea
              className="input"
              rows={4}
              maxLength={500}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="What kind of articles belong here?"
            />
            <div className="field-hint">{form.description.length}/500</div>
          </label>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleting)}
        title={`Delete “${deleting?.name}”?`}
        message={
          deleting?.article_count
            ? `This category still contains ${deleting.article_count} article(s). Move them to another category first.`
            : 'This category will be permanently removed.'
        }
        confirmLabel="Delete category"
        loading={deleteBusy}
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
}
