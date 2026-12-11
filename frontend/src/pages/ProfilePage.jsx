import { useState } from 'react';
import { getErrorMessage } from '../api/axiosClient';
import Avatar from '../components/Avatar';
import Icon from '../components/Icon';
import { Spinner } from '../components/Loader';
import PageHeader from '../components/PageHeader';
import RoleBadge from '../components/RoleBadge';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { authService } from '../services/authService';
import { formatDate, formatDateTime } from '../utils/format';

export default function ProfilePage() {
  const { user, updateProfile } = useAuth();
  const toast = useToast();

  const [profileForm, setProfileForm] = useState({ name: user.name, department: user.department || '' });
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileError, setProfileError] = useState('');

  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '', confirm: '' });
  const [pwErrors, setPwErrors] = useState({});
  const [pwSaving, setPwSaving] = useState(false);

  const saveProfile = async (e) => {
    e.preventDefault();
    if (profileForm.name.trim().length < 2) {
      setProfileError('Name must have at least 2 characters');
      return;
    }
    setProfileSaving(true);
    setProfileError('');
    try {
      await updateProfile({ name: profileForm.name.trim(), department: profileForm.department.trim() || null });
      toast.success('Profile updated');
    } catch (err) {
      setProfileError(getErrorMessage(err));
    } finally {
      setProfileSaving(false);
    }
  };

  const changePassword = async (e) => {
    e.preventDefault();
    const next = {};
    if (!pwForm.current_password) next.current_password = 'Required';
    if (pwForm.new_password.length < 8) next.new_password = 'Use at least 8 characters';
    else if (!/[A-Za-z]/.test(pwForm.new_password) || !/\d/.test(pwForm.new_password))
      next.new_password = 'Include a letter and a number';
    if (pwForm.confirm !== pwForm.new_password) next.confirm = 'Passwords do not match';
    setPwErrors(next);
    if (Object.keys(next).length) return;

    setPwSaving(true);
    try {
      await authService.changePassword(pwForm.current_password, pwForm.new_password);
      toast.success('Password changed');
      setPwForm({ current_password: '', new_password: '', confirm: '' });
    } catch (err) {
      setPwErrors({ current_password: getErrorMessage(err, 'Could not change password') });
    } finally {
      setPwSaving(false);
    }
  };

  return (
    <div className="page">
      <PageHeader eyebrow="Account" title="My profile" subtitle="Manage your personal details and security settings." />

      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        <div className="card panel flex flex-col items-center gap-3 p-6 text-center">
          <Avatar name={user.name} size={72} />
          <div>
            <div className="text-lg font-semibold text-[var(--text)]">{user.name}</div>
            <div className="muted-text">{user.email}</div>
          </div>
          <RoleBadge role={user.role} />
          <dl className="mt-2 w-full space-y-2 text-left text-sm">
            {user.employee_id && (
              <div className="flex justify-between">
                <dt className="muted-text">Employee ID</dt>
                <dd className="font-medium">{user.employee_id}</dd>
              </div>
            )}
            <div className="flex justify-between">
              <dt className="muted-text">Registered</dt>
              <dd className="font-medium">{formatDate(user.created_at)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="muted-text">Last login</dt>
              <dd className="font-medium">{user.last_login_at ? formatDateTime(user.last_login_at) : 'This session'}</dd>
            </div>
          </dl>
        </div>

        <div className="flex flex-col gap-6">
          <section className="card panel">
            <div className="panel-header">
              <div>
                <h3>Profile details</h3>
                <p>Your name and department are visible to other contributors.</p>
              </div>
            </div>
            {profileError && (
              <div className="alert alert-danger">
                <Icon name="alert" size={16} /> {profileError}
              </div>
            )}
            <form className="stack" onSubmit={saveProfile} noValidate>
              <label>
                <span className="field-label">Full name</span>
                <input
                  className="input"
                  value={profileForm.name}
                  onChange={(e) => setProfileForm((f) => ({ ...f, name: e.target.value }))}
                />
              </label>
              <label>
                <span className="field-label">Department</span>
                <input
                  className="input"
                  placeholder="e.g. Engineering"
                  value={profileForm.department}
                  onChange={(e) => setProfileForm((f) => ({ ...f, department: e.target.value }))}
                />
              </label>
              <button type="submit" className="btn btn-primary" style={{ alignSelf: 'flex-start' }} disabled={profileSaving}>
                {profileSaving && <Spinner size={14} />} Save changes
              </button>
            </form>
          </section>

          <section className="card panel">
            <div className="panel-header">
              <div>
                <h3>Change password</h3>
                <p>Use at least 8 characters, including a letter and a number.</p>
              </div>
            </div>
            <form className="stack" onSubmit={changePassword} noValidate>
              <label>
                <span className="field-label">Current password</span>
                <input
                  className={`input ${pwErrors.current_password ? 'has-error' : ''}`}
                  type="password"
                  value={pwForm.current_password}
                  onChange={(e) => setPwForm((f) => ({ ...f, current_password: e.target.value }))}
                  autoComplete="current-password"
                />
                {pwErrors.current_password && <div className="field-error">{pwErrors.current_password}</div>}
              </label>
              <label>
                <span className="field-label">New password</span>
                <input
                  className={`input ${pwErrors.new_password ? 'has-error' : ''}`}
                  type="password"
                  value={pwForm.new_password}
                  onChange={(e) => setPwForm((f) => ({ ...f, new_password: e.target.value }))}
                  autoComplete="new-password"
                />
                {pwErrors.new_password && <div className="field-error">{pwErrors.new_password}</div>}
              </label>
              <label>
                <span className="field-label">Confirm new password</span>
                <input
                  className={`input ${pwErrors.confirm ? 'has-error' : ''}`}
                  type="password"
                  value={pwForm.confirm}
                  onChange={(e) => setPwForm((f) => ({ ...f, confirm: e.target.value }))}
                  autoComplete="new-password"
                />
                {pwErrors.confirm && <div className="field-error">{pwErrors.confirm}</div>}
              </label>
              <button type="submit" className="btn btn-primary" style={{ alignSelf: 'flex-start' }} disabled={pwSaving}>
                {pwSaving && <Spinner size={14} />} Change password
              </button>
            </form>
          </section>
        </div>
      </div>
    </div>
  );
}
