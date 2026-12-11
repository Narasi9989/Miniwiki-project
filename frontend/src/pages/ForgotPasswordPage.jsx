import { useState } from 'react';
import { Link } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import Icon from '../components/Icon';
import { Spinner } from '../components/Loader';
import { authService } from '../services/authService';
import AuthLayout from '../layouts/AuthLayout';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!EMAIL_RE.test(email.trim())) {
      setError('Enter a valid email address');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      await authService.forgotPassword(email.trim());
      setSent(true);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout>
      <div className="auth-card">
        <h2>Forgot your password?</h2>
        <p className="auth-sub">
          Enter the email address on your account and we&apos;ll send you a link to reset your password.
        </p>

        {sent ? (
          <div className="alert alert-success" role="status">
            <Icon name="check" size={16} /> If that email exists, a reset link has been sent. Check the server logs
            in this demo environment (no SMTP is configured) or contact your administrator.
          </div>
        ) : (
          <form onSubmit={handleSubmit} noValidate className="auth-form">
            {error && (
              <div className="alert alert-danger">
                <Icon name="alert" size={16} /> {error}
              </div>
            )}
            <div className="field">
              <div className={`input-icon ${error ? 'has-error' : ''}`}>
                <Icon name="mail" size={17} />
                <input
                  className="input"
                  type="email"
                  placeholder="Work email"
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    setError('');
                  }}
                  autoFocus
                  autoComplete="email"
                />
              </div>
            </div>
            <button type="submit" className="btn btn-primary btn-block btn-lg" disabled={submitting}>
              {submitting && <Spinner size={16} />}
              Send reset link
              {!submitting && <Icon name="arrowRight" size={16} />}
            </button>
          </form>
        )}

        <p className="field-hint" style={{ marginTop: 20, textAlign: 'center' }}>
          <Link to="/login">Back to sign in</Link>
        </p>
      </div>
    </AuthLayout>
  );
}
