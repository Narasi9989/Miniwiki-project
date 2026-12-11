import { Link, Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { FullPageLoader } from './Loader';
import EmptyState from './EmptyState';

export default function ProtectedRoute({ children, roles }) {
  const { user, initializing } = useAuth();
  const location = useLocation();

  if (initializing) return <FullPageLoader />;
  // Signed-out visitors to the bare address see the public welcome page; deep links go to sign-in.
  if (!user) {
    if (location.pathname === '/') return <Navigate to="/welcome" replace />;
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  if (roles && !roles.includes(user.role)) {
    return (
      <div className="page">
        <EmptyState
          icon="lock"
          title="Access restricted"
          description={`This area requires the ${roles.join(' or ')} role. You are signed in as ${user.role}.`}
          action={
            <Link to="/dashboard" className="btn btn-primary">
              Back to dashboard
            </Link>
          }
        />
      </div>
    );
  }

  return children;
}

export function PublicOnlyRoute({ children }) {
  const { user, initializing } = useAuth();
  const location = useLocation();
  if (initializing) return <FullPageLoader />;
  if (user) return <Navigate to={location.state?.from?.pathname || '/'} replace />;
  return children;
}
