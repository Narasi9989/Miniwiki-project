import { useState } from 'react';
import { Link } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import Avatar from '../components/Avatar';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { Skeleton } from '../components/Loader';
import PageHeader from '../components/PageHeader';
import { DecisionModal, REVIEW_META, ReviewBadge } from '../components/ReviewPanel';
import StatusBadge from '../components/StatusBadge';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { reviewService } from '../services/workspaceServices';
import { formatDateTime, timeAgo } from '../utils/format';
import { permissions } from '../utils/permissions';

const SCOPES = [
  { key: 'assigned', label: 'Assigned to me', icon: 'inbox' },
  { key: 'requested', label: 'Requested by me', icon: 'send' },
  { key: 'all', label: 'All reviews', icon: 'list' },
];
const STATUSES = ['PENDING', 'APPROVED', 'CHANGES_REQUESTED', 'CANCELLED'];

export default function ReviewQueuePage() {
  const { user } = useAuth();
  const toast = useToast();
  const [scope, setScope] = useState('assigned');
  const [status, setStatus] = useState('PENDING');
  const { data, loading, error, reload } = useAsync(() => reviewService.queue(scope, status || undefined), [scope, status]);
  const [decision, setDecision] = useState(null);
  const isAdmin = permissions.manageUsers(user.role);

  const cancel = async (review) => {
    try {
      await reviewService.cancel(review.id);
      toast.success('Review request cancelled');
      reload();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  return (
    <div className="page">
      <PageHeader
        eyebrow="Collaborate"
        title="Review Queue"
        subtitle="Approve knowledge before it is published, or send it back with feedback."
      />

      <div className="tabs" role="tablist">
        {SCOPES.map((s) => (
          <button key={s.key} className={`tab ${scope === s.key ? 'active' : ''}`} onClick={() => setScope(s.key)} role="tab">
            <Icon name={s.icon} size={15} /> {s.label}
            {scope === s.key && data && <span className="count-pill">{data.counts.PENDING} pending</span>}
          </button>
        ))}
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="segmented">
          <button className={status === '' ? 'active' : ''} onClick={() => setStatus('')}>
            All
          </button>
          {STATUSES.map((s) => (
            <button key={s} className={status === s ? 'active' : ''} onClick={() => setStatus(s)}>
              {REVIEW_META[s].label}
              {data && <span className="ml-1 text-[var(--text-3)]">{data.counts[s]}</span>}
            </button>
          ))}
        </div>
      </div>

      {error && <EmptyState icon="alert" title="Couldn't load reviews" description={getErrorMessage(error)} />}

      <div className="card">
        {loading && !data &&
          Array.from({ length: 3 }).map((_, i) => (
            <div className="queue-row" key={i}>
              <div>
                <Skeleton width="50%" height={16} />
                <Skeleton width="30%" height={11} style={{ marginTop: 8 }} />
              </div>
            </div>
          ))}
        {data?.items.length === 0 && (
          <EmptyState
            icon="check"
            title={status === 'PENDING' ? 'Nothing waiting for you' : 'No reviews here'}
            description={
              scope === 'assigned'
                ? 'Review requests assigned to you will appear here.'
                : 'Request a review from an article page to start the approval workflow.'
            }
          />
        )}
        {data?.items.map((r) => {
          const canDecide = r.status === 'PENDING' && (r.reviewer.id === user.id || isAdmin);
          return (
            <div className="queue-row" key={r.id}>
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Link to={`/articles/${r.article.id}?tab=reviews`} className="queue-title">
                    {r.article.title}
                  </Link>
                  <StatusBadge status={r.article.status} />
                  <ReviewBadge status={r.status} />
                </div>
                <div className="queue-meta">
                  <Avatar name={r.requester.name} size={18} />
                  <span>{r.requester.name}</span>
                  <Icon name="arrowRight" size={12} />
                  <Avatar name={r.reviewer.name} size={18} />
                  <span>{r.reviewer.name}</span>
                  <span title={formatDateTime(r.created_at)}>· requested {timeAgo(r.created_at)}</span>
                  {r.decided_at && <span>· decided {timeAgo(r.decided_at)}</span>}
                </div>
                {r.message && <div className="review-note">{r.message}</div>}
                {r.decision_note && (
                  <div className="review-note">
                    <strong>Decision:</strong> {r.decision_note}
                  </div>
                )}
              </div>
              <div className="flex flex-wrap justify-end gap-2">
                {canDecide && (
                  <>
                    <button className="btn btn-success btn-sm" onClick={() => setDecision({ review: r, mode: 'approve' })}>
                      <Icon name="check" size={14} /> Approve
                    </button>
                    <button className="btn btn-warning btn-sm" onClick={() => setDecision({ review: r, mode: 'changes' })}>
                      <Icon name="edit" size={14} /> Changes
                    </button>
                  </>
                )}
                {r.status === 'PENDING' && (r.requester.id === user.id || isAdmin) && (
                  <button className="btn btn-ghost btn-sm" onClick={() => cancel(r)}>
                    Cancel
                  </button>
                )}
                <Link to={`/articles/${r.article.id}`} className="btn btn-ghost btn-sm">
                  Open <Icon name="arrowRight" size={13} />
                </Link>
              </div>
            </div>
          );
        })}
      </div>

      <DecisionModal review={decision?.review} mode={decision?.mode} onClose={() => setDecision(null)} onDone={reload} />
    </div>
  );
}
