import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import Icon from '../components/Icon';
import { Spinner } from '../components/Loader';
import { useToast } from '../hooks/useToast';
import { authService } from '../services/authService';
import AuthLayout from '../layouts/AuthLayout';

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';
  const navigate = useNavigate();
  const toast = useToast();
  const [form, setForm] = useState({ password: '', confirm: '' });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const validate = () => {
    const next = {};
    if (form.password.length < 8) next.password = 'Use at least 8 characters';
    else if (!/[A-Za-z]/.test(form.password) || !/\d/.test(form.password))
      next.password = 'Include at least one letter and one number';
    if (form.confirm !== form.password) next.confirm = 'Passwords do not match';
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!token) {
      setFormError('This reset link is missing its token. Request a new link.');
      return;
    }
    if (!validate()) return;
    setSubmitting(true);
    setFormError('');
    try {
      await authService.resetPassword(token, form.password);
      toast.success('Password updated. Please sign in.');
      navigate('/login', { replace: true });
    } catch (err) {
      setFormError(getErrorMessage(err, 'This reset link is invalid or has expired.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout>
      <div className="auth-card">
        <h2>Choose a new password</h2>
        <p className="auth-sub">Enter the token from your reset link along with a new password.</p>

        {formError && (
          <div className="alert alert-danger">
            <Icon name="alert" size={16} /> {formError}
          </div>
        )}
        {!token && (
          <div className="alert alert-muted">
            <Icon name="info" size={16} /> No reset token found in the URL. Open the link from your reset email, or
            paste the token manually below.
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate className="auth-form">
          {!token && (
            <div className="field">
              <input
                className="input"
                placeholder="Paste reset token"
                value={token}
                onChange={(e) => navigate(`/reset-password?token=${encodeURIComponent(e.target.value)}`, { replace: true })}
              />
            </div>
          )}
          <div className="field">
            <div className={`input-icon ${errors.password ? 'has-error' : ''}`}>
              <Icon name="lock" size={17} />
              <input
                className="input"
                type="password"
                placeholder="New password"
                value={form.password}
                onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
                autoFocus
                autoComplete="new-password"
              />
            </div>
            {errors.password && <div className="field-error">{errors.password}</div>}
          </div>
          <div className="field">
            <div className={`input-icon ${errors.confirm ? 'has-error' : ''}`}>
              <Icon name="lock" size={17} />
              <input
                className="input"
                type="password"
                placeholder="Confirm new password"
                value={form.confirm}
                onChange={(e) => setForm((f) => ({ ...f, confirm: e.target.value }))}
                autoComplete="new-password"
              />
            </div>
            {errors.confirm && <div className="field-error">{errors.confirm}</div>}
          </div>
          <button type="submit" className="btn btn-primary btn-block btn-lg" disabled={submitting}>
            {submitting && <Spinner size={16} />}
            Reset password
            {!submitting && <Icon name="arrowRight" size={16} />}
          </button>
        </form>

        <p className="field-hint" style={{ marginTop: 20, textAlign: 'center' }}>
          <Link to="/login">Back to sign in</Link>
        </p>
      </div>
    </AuthLayout>
  );
}
