import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { getErrorMessage, getFieldErrors } from '../api/axiosClient';
import Avatar from '../components/Avatar';
import ConfirmDialog from '../components/ConfirmDialog';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { Skeleton, Spinner } from '../components/Loader';
import Modal from '../components/Modal';
import PageHeader from '../components/PageHeader';
import Pagination from '../components/Pagination';
import RoleBadge from '../components/RoleBadge';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { useDebounce } from '../hooks/useDebounce';
import { useToast } from '../hooks/useToast';
import { userService } from '../services/userService';
import { formatDate, formatDateTime } from '../utils/format';
import { ROLES } from '../utils/permissions';

const EMPTY_FORM = { name: '', email: '', password: '', role: ROLES.VIEWER };

const ROLE_DESCRIPTIONS = {
  ADMIN: 'Manage users & categories, archive and delete articles',
  EDITOR: 'Create, edit and publish articles, view versions',
  VIEWER: 'Read, search and browse published articles',
};

export default function UsersPage() {
  const { user: me } = useAuth();
  const toast = useToast();
  const [search, setSearch] = useState('');
  const [role, setRole] = useState('');
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const debounced = useDebounce(search, 350);
  const { data, loading, error, reload, setData } = useAsync(
    () => userService.list({ page, size, search: debounced, role }),
    [page, size, debounced, role],
  );
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [errors, setErrors] = useState({});
  // "Invite people…" in the sidebar links here with ?new=1: open the Add user form.
  const [params, setParams] = useSearchParams();
  useEffect(() => {
    if (params.get('new') !== '1') return;
    setForm(EMPTY_FORM);
    setErrors({});
    setCreating(true);
    setParams(
      (p) => {
        p.delete('new');
        return p;
      },
      { replace: true },
    );
  }, [params, setParams]);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [updatingId, setUpdatingId] = useState(null);

  const changeRole = async (target, newRole) => {
    setUpdatingId(target.id);
    try {
      const updated = await userService.update(target.id, { role: newRole });
      setData((d) => ({ ...d, items: d.items.map((u) => (u.id === updated.id ? updated : u)) }));
      toast.success(`${updated.name} is now ${updated.role}`);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setUpdatingId(null);
    }
  };

  const createUser = async (e) => {
    e.preventDefault();
    const next = {};
    if (form.name.trim().length < 2) next.name = 'Name is required';
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email)) next.email = 'Enter a valid email';
    if (form.password.length < 8) next.password = 'At least 8 characters';
    else if (!/[A-Za-z]/.test(form.password) || !/\d/.test(form.password)) next.password = 'Include a letter and a number';
    setErrors(next);
    if (Object.keys(next).length) return;

    setSaving(true);
    try {
      const created = await userService.create({ ...form, name: form.name.trim(), email: form.email.trim() });
      toast.success(`User ${created.name} created`);
      setCreating(false);
      setForm(EMPTY_FORM);
      reload();
    } catch (err) {
      const fieldErrors = getFieldErrors(err);
      setErrors(Object.keys(fieldErrors).length ? fieldErrors : { email: getErrorMessage(err) });
    } finally {
      setSaving(false);
    }
  };

  const confirmDelete = async () => {
    setDeleteBusy(true);
    try {
      await userService.remove(deleting.id);
      toast.success('User deleted');
      reload();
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
        eyebrow="Administration"
        title="User management"
        subtitle={data ? `${data.total} user${data.total === 1 ? '' : 's'} with access to the portal` : 'Manage portal access'}
        actions={
          <button
            className="btn btn-primary"
            onClick={() => {
              setForm(EMPTY_FORM);
              setErrors({});
              setCreating(true);
            }}
          >
            <Icon name="plus" size={16} /> Add user
          </button>
        }
      />

      <div className="role-cards">
        {Object.entries(ROLE_DESCRIPTIONS).map(([r, desc]) => (
          <button key={r} className={`card role-card ${role === r ? 'active' : ''}`} onClick={() => { setRole(role === r ? '' : r); setPage(1); }}>
            <RoleBadge role={r} />
            <p>{desc}</p>
          </button>
        ))}
      </div>

      <div className="card toolbar">
        <div className="toolbar-search">
          <Icon name="search" size={17} />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by name or email…"
          />
        </div>
        <div className="toolbar-filters">
          <select className="select" value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }} aria-label="Role">
            <option value="">All roles</option>
            {Object.values(ROLES).map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && <EmptyState icon="alert" title="Couldn't load users" description={getErrorMessage(error)} />}

      {!error && (
        <div className="card table-card">
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Role</th>
                  <th>Registered</th>
                  <th>Last login</th>
                  <th className="text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {loading && !data &&
                  Array.from({ length: 4 }).map((_, i) => (
                    <tr key={i}>
                      <td colSpan={5}>
                        <Skeleton height={28} />
                      </td>
                    </tr>
                  ))}
                {data?.items.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <div className="user-cell">
                        <Avatar name={u.name} size={36} />
                        <div>
                          <div className="table-title">
                            {u.name} {u.id === me.id && <span className="chip chip-sm">You</span>}
                          </div>
                          <div className="muted-text">{u.email}</div>
                        </div>
                      </div>
                    </td>
                    <td>
                      <div className="role-select-wrap">
                        <RoleBadge role={u.role} />
                        <select
                          className="select select-sm"
                          value={u.role}
                          disabled={u.id === me.id || updatingId === u.id}
                          onChange={(e) => changeRole(u, e.target.value)}
                          aria-label={`Role for ${u.name}`}
                        >
                          {Object.values(ROLES).map((r) => (
                            <option key={r} value={r}>
                              {r}
                            </option>
                          ))}
                        </select>
                        {updatingId === u.id && <Spinner size={14} />}
                      </div>
                    </td>
                    <td className="nowrap">{formatDate(u.created_at)}</td>
                    <td className="nowrap">{u.last_login_at ? formatDateTime(u.last_login_at) : 'Never'}</td>
                    <td className="text-right">
                      <button
                        className="icon-btn icon-btn-sm danger"
                        disabled={u.id === me.id}
                        onClick={() => setDeleting(u)}
                        title={u.id === me.id ? 'You cannot delete yourself' : 'Delete user'}
                        aria-label={`Delete ${u.name}`}
                      >
                        <Icon name="trash" size={15} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data?.items.length === 0 && <EmptyState icon="users" title="No users found" description="Try another search." />}
        </div>
      )}

      {data && (
        <Pagination
          page={data.page}
          pages={data.pages}
          total={data.total}
          size={data.size}
          sizes={[10, 20, 50]}
          onPageChange={setPage}
          onSizeChange={(s) => {
            setSize(s);
            setPage(1);
          }}
        />
      )}

      <Modal
        open={creating}
        title="Add user"
        subtitle="Create an account and assign a role."
        onClose={() => !saving && setCreating(false)}
        footer={
          <>
            <button className="btn btn-ghost" onClick={() => setCreating(false)} disabled={saving}>
              Cancel
            </button>
            <button className="btn btn-primary" type="submit" form="user-form" disabled={saving}>
              {saving && <Spinner size={14} />} Create user
            </button>
          </>
        }
      >
        <form id="user-form" className="stack" onSubmit={createUser} noValidate>
          {[
            { key: 'name', label: 'Full name', type: 'text', placeholder: 'Jane Doe' },
            { key: 'email', label: 'Email', type: 'email', placeholder: 'jane@company.com' },
            { key: 'password', label: 'Temporary password', type: 'password', placeholder: 'At least 8 characters' },
          ].map((f) => (
            <label key={f.key}>
              <span className="field-label">{f.label}</span>
              <input
                className={`input ${errors[f.key] ? 'has-error' : ''}`}
                type={f.type}
                value={form[f.key]}
                placeholder={f.placeholder}
                onChange={(e) => {
                  setForm({ ...form, [f.key]: e.target.value });
                  setErrors({ ...errors, [f.key]: undefined });
                }}
              />
              {errors[f.key] && <div className="field-error">{errors[f.key]}</div>}
            </label>
          ))}
          <div>
            <span className="field-label">Role</span>
            <div className="role-options">
              {Object.values(ROLES).map((r) => (
                <button
                  type="button"
                  key={r}
                  className={`role-option ${form.role === r ? 'active' : ''}`}
                  onClick={() => setForm({ ...form, role: r })}
                >
                  <strong>{r}</strong>
                  <small>{ROLE_DESCRIPTIONS[r]}</small>
                </button>
              ))}
            </div>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleting)}
        title={`Delete ${deleting?.name}?`}
        message="Users who authored articles or revisions cannot be deleted — change their role to VIEWER instead."
        confirmLabel="Delete user"
        loading={deleteBusy}
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
}
