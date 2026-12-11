import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { getErrorMessage, getFieldErrors } from '../api/axiosClient';
import Icon from '../components/Icon';
import { Spinner } from '../components/Loader';
import RoleBadge from '../components/RoleBadge';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import AuthLayout from '../layouts/AuthLayout';
import { ROLES } from '../utils/permissions';

const DEMO_ACCOUNTS = [
  {
    role: ROLES.ADMIN,
    name: 'Narasimha Choppa',
    email: 'narasimha.admin@miniwiki.com',
    password: 'Admin@123',
    note: 'Full Access',
  },
  {
    role: ROLES.EDITOR,
    name: 'Sonal Pandey',
    email: 'sonal.editor@miniwiki.com',
    password: 'Editor@123',
    note: 'Create, Edit & Publish',
  },
  {
    role: ROLES.VIEWER,
    name: 'Tharunteja Nakkala',
    email: 'tharun.viewer@miniwiki.com',
    password: 'Viewer@123',
    note: 'Read-Only Access',
  },
];

const ROLE_OPTIONS = [
  { role: ROLES.ADMIN, label: 'Admin', description: 'Full system access' },
  { role: ROLES.EDITOR, label: 'Editor', description: 'Create, edit and publish articles' },
  { role: ROLES.VIEWER, label: 'Viewer', description: 'Read-only access' },
];

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function Field({ icon, error, ...props }) {
  return (
    <div className="field">
      <div className={`input-icon ${error ? 'has-error' : ''}`}>
        <Icon name={icon} size={17} />
        <input className="input" {...props} />
      </div>
      {error && <div className="field-error">{error}</div>}
    </div>
  );
}

export default function LoginPage() {
  const [mode, setMode] = useState(() => (new URLSearchParams(window.location.search).get('mode') === 'register' ? 'register' : 'login'));
  const [form, setForm] = useState({
    name: '',
    email: '',
    employeeId: '',
    department: '',
    password: '',
    confirm: '',
    role: ROLES.VIEWER,
  });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const { login, register } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();

  const update = (key) => (e) => {
    setForm((f) => ({ ...f, [key]: e.target.value }));
    setErrors((er) => ({ ...er, [key]: undefined }));
    setFormError('');
  };

  const switchMode = (next) => {
    setMode(next);
    setErrors({});
    setFormError('');
  };

  const validate = () => {
    const next = {};
    if (mode === 'register' && form.name.trim().length < 2) next.name = 'Please enter your full name';
    if (!EMAIL_RE.test(form.email.trim())) next.email = 'Enter a valid email address';
    if (mode === 'login' && !form.password) next.password = 'Password is required';
    if (mode === 'register') {
      if (form.password.length < 8) next.password = 'Use at least 8 characters';
      else if (!/[A-Za-z]/.test(form.password) || !/\d/.test(form.password))
        next.password = 'Include at least one letter and one number';
      if (form.confirm !== form.password) next.confirm = 'Passwords do not match';
    }
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validate()) return;
    setSubmitting(true);
    try {
      const user =
        mode === 'login'
          ? await login(form.email.trim(), form.password)
          : await register({
              name: form.name.trim(),
              email: form.email.trim(),
              employee_id: form.employeeId.trim() || null,
              department: form.department.trim() || null,
              password: form.password,
              confirm_password: form.confirm,
              role: form.role,
            });
      toast.success(mode === 'login' ? `Welcome back, ${user.name.split(' ')[0]}!` : 'Account created. Welcome!');
      navigate(location.state?.from?.pathname || '/', { replace: true });
    } catch (err) {
      setErrors(getFieldErrors(err));
      setFormError(getErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const fillDemo = (account) => {
    setMode('login');
    setErrors({});
    setFormError('');
    setForm((f) => ({ ...f, email: account.email, password: account.password }));
  };

  return (
    <AuthLayout>
      <div className="auth-card">
        <h2>{mode === 'login' ? 'Sign in to your workspace' : 'Create your account'}</h2>
        <p className="auth-sub">
          {mode === 'login'
            ? 'Access articles, runbooks and team knowledge.'
            : 'Choose the role that matches how you will use the portal.'}
        </p>

        <div className="segmented auth-tabs">
          <button type="button" className={mode === 'login' ? 'active' : ''} onClick={() => switchMode('login')}>
            Sign in
          </button>
          <button type="button" className={mode === 'register' ? 'active' : ''} onClick={() => switchMode('register')}>
            Register
          </button>
        </div>

        {formError && (
          <div className="alert alert-danger">
            <Icon name="alert" size={16} /> {formError}
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate className="auth-form">
          {mode === 'register' && (
            <Field
              icon="user"
              placeholder="Full name"
              value={form.name}
              onChange={update('name')}
              error={errors.name}
              autoComplete="name"
            />
          )}
          <Field
            icon="mail"
            type="email"
            placeholder="Work email"
            value={form.email}
            onChange={update('email')}
            error={errors.email}
            autoComplete="email"
          />
          {mode === 'register' && (
            <div className="grid grid-cols-2 gap-3">
              <Field icon="shield" placeholder="Employee ID (optional)" value={form.employeeId} onChange={update('employeeId')} />
              <Field icon="folder" placeholder="Department (optional)" value={form.department} onChange={update('department')} />
            </div>
          )}
          <Field
            icon="lock"
            type="password"
            placeholder="Password"
            value={form.password}
            onChange={update('password')}
            error={errors.password}
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
          />
          {mode === 'login' && (
            <div style={{ textAlign: 'right', marginTop: -8 }}>
              <Link to="/forgot-password" className="field-hint">
                Forgot password?
              </Link>
            </div>
          )}
          {mode === 'register' && (
            <>
              <Field
                icon="lock"
                type="password"
                placeholder="Confirm password"
                value={form.confirm}
                onChange={update('confirm')}
                error={errors.confirm}
                autoComplete="new-password"
              />
              <div>
                <span className="field-label">Select your role</span>
                <div className="role-options">
                  {ROLE_OPTIONS.map((opt) => (
                    <button
                      type="button"
                      key={opt.role}
                      className={`role-option ${form.role === opt.role ? 'active' : ''}`}
                      onClick={() => setForm((f) => ({ ...f, role: opt.role }))}
                      aria-pressed={form.role === opt.role}
                    >
                      <RoleBadge role={opt.role} />
                      <small>{opt.description}</small>
                    </button>
                  ))}
                </div>
                <p className="field-hint">
                  <Icon name="info" size={12} /> Choose the access level you need. An administrator can change it later.
                </p>
              </div>
            </>
          )}
          <button type="submit" className="btn btn-primary btn-block btn-lg" disabled={submitting}>
            {submitting && <Spinner size={16} />}
            {mode === 'login' ? 'Sign in' : 'Create account'}
            {!submitting && <Icon name="arrowRight" size={16} />}
          </button>
        </form>

        <div className="demo-accounts">
          <div className="demo-title">
            <Icon name="sparkles" size={14} /> Demo accounts — click to fill
          </div>
          <div className="demo-grid">
            {DEMO_ACCOUNTS.map((a) => (
              <button type="button" key={a.role} className="demo-account" onClick={() => fillDemo(a)}>
                <RoleBadge role={a.role} />
                <span className="demo-name">{a.name}</span>
                <span className="demo-note">{a.note}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </AuthLayout>
  );
}
