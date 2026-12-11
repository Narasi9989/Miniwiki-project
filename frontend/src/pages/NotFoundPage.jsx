import { Link } from 'react-router-dom';
import EmptyState from '../components/EmptyState';

export default function NotFoundPage() {
  return (
    <div className="page">
      <EmptyState
        icon="search"
        title="Page not found"
        description="The page you are looking for doesn't exist or has been moved."
        action={
          <Link to="/dashboard" className="btn btn-primary">
            Go to dashboard
          </Link>
        }
      />
    </div>
  );
}
