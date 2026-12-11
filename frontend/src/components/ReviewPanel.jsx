import { useEffect, useState } from 'react';
import { getErrorMessage } from '../api/axiosClient';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { adminService, directoryService, reviewService } from '../services/workspaceServices';
import { formatDateTime, timeAgo } from '../utils/format';
import { permissions } from '../utils/permissions';
import Avatar from './Avatar';
import Icon from './Icon';
import { Spinner } from './Loader';
import Modal from './Modal';

export const REVIEW_META = {
  PENDING: { label: 'Pending', tone: 'info', icon: 'clock' },
  APPROVED: { label: 'Approved', tone: 'success', icon: 'check' },
  CHANGES_REQUESTED: { label: 'Changes requested', tone: 'warning', icon: 'edit' },
  CANCELLED: { label: 'Cancelled', tone: 'muted', icon: 'x' },
};

export function ReviewBadge({ status }) {
  const meta = REVIEW_META[status] || { label: status, tone: 'muted', icon: 'info' };
  return (
    <span className={`badge badge-${meta.tone}`}>
      <Icon name={meta.icon} size={11} /> {meta.label}
    </span>
  );
}

export function RequestReviewModal({ open, article, onClose, onDone }) {
  const { user } = useAuth();
  const toast = useToast();
  const [people, setPeople] = useState([]);
  const [selected, setSelected] = useState([]);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [settings, setSettings] = useState(null);

  useEffect(() => {
    if (!open) return;
    setSelected([]);
    setMessage('');
    directoryService.users().then(setPeople).catch(() => {});
    adminService.workspace().then(setSettings).catch(() => {});
  }, [open]);

  const reviewers = people.filter(
    (p) =>
      (p.role === 'ADMIN' || (p.role === 'EDITOR' && settings?.editors_can_approve !== false)) &&
      (p.id !== user.id || settings?.allow_self_review),
  );

  const submit = async () => {
    setBusy(true);
    try {
      await reviewService.request(article.id, selected, message.trim());
      toast.success('Review requested - reviewers have been notified');
      onDone();
      onClose();
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={() => !busy && onClose()}
      title="Request a review"
      subtitle={`“${article?.title}” moves to In Review until a reviewer decides.`}
      footer={
        <>
          <button className="btn btn-ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button className="btn btn-primary" onClick={submit} disabled={busy || selected.length === 0}>
            {busy ? <Spinner size={14} /> : <Icon name="send" size={14} />} Send request
          </button>
        </>
      }
    >
      <div className="stack">
        <div>
          <span className="field-label">Reviewers (up to 5)</span>
          <div className="mt-2 flex max-h-56 flex-col gap-1 overflow-y-auto">
            {reviewers.length === 0 && <p className="muted-text text-sm">No eligible reviewers.</p>}
            {reviewers.map((p) => {
              const checked = selected.includes(p.id);
              return (
                <label
                  key={p.id}
                  className={`flex cursor-pointer items-center gap-3 rounded-lg border p-2 ${checked ? 'border-[var(--primary)] bg-[var(--primary-soft)]' : 'border-[var(--border)]'}`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={!checked && selected.length >= 5}
                    onChange={() => setSelected((s) => (checked ? s.filter((i) => i !== p.id) : [...s, p.id]))}
                  />
                  <Avatar name={p.name} size={28} />
                  <span className="flex-1 text-sm">
                    <strong>{p.name}</strong>
                    <span className="block text-xs text-[var(--text-3)]">
                      {p.role === 'ADMIN' ? 'Administrator' : 'Editor'}
                      {p.department ? ` · ${p.department}` : ''}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
        </div>
        <label>
          <span className="field-label">Message (optional)</span>
          <textarea
            className="input textarea-sm"
            rows={3}
            maxLength={2000}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="What should reviewers focus on?"
          />
        </label>
      </div>
    </Modal>
  );
}

export function DecisionModal({ review, mode, onClose, onDone }) {
  const toast = useToast();
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => setNote(''), [review, mode]);
  if (!review) return null;
  const approve = mode === 'approve';
  const submit = async () => {
    setBusy(true);
    try {
      if (approve) await reviewService.approve(review.id, note.trim());
      else await reviewService.requestChanges(review.id, note.trim());
      toast.success(approve ? 'Approved' : 'Changes requested - the author has been notified');
      onDone();
      onClose();
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal
      open
      onClose={() => !busy && onClose()}
      title={approve ? 'Approve article' : 'Request changes'}
      subtitle={`“${review.article.title}”${approve ? ' - publishes once every pending reviewer approves.' : ' returns to draft.'}`}
      footer={
        <>
          <button className="btn btn-ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button
            className={`btn ${approve ? 'btn-success' : 'btn-warning'}`}
            onClick={submit}
            disabled={busy || (!approve && !note.trim())}
          >
            {busy ? <Spinner size={14} /> : <Icon name={approve ? 'check' : 'edit'} size={14} />}
            {approve ? 'Approve' : 'Request changes'}
          </button>
        </>
      }
    >
      {review.message && (
        <div className="review-note mb-3">
          <strong>{review.requester.name}:</strong> {review.message}
        </div>
      )}
      <label>
        <span className="field-label">{approve ? 'Note (optional)' : 'What needs to change? (required)'}</span>
        <textarea
          className="input textarea-sm"
          rows={4}
          autoFocus
          maxLength={2000}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </label>
    </Modal>
  );
}

/** Approval workflow for one article: actions for the current user + full approval history. */
export default function ReviewPanel({ article, onChanged }) {
  const { user } = useAuth();
  const toast = useToast();
  const { data: reviews, loading, reload } = useAsync(() => reviewService.history(article.id), [article.id, article.status]);
  const [requesting, setRequesting] = useState(false);
  const [decision, setDecision] = useState(null);
  const isAdmin = permissions.manageUsers(user.role);

  const refresh = () => {
    reload();
    onChanged?.();
  };

  const cancel = async (review) => {
    try {
      await reviewService.cancel(review.id);
      toast.success('Review request cancelled');
      refresh();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const pending = reviews?.filter((r) => r.status === 'PENDING') || [];
  const mine = pending.find((r) => r.reviewer.id === user.id);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm text-[var(--text-2)]">
          {pending.length > 0
            ? `${pending.length} review${pending.length === 1 ? '' : 's'} pending`
            : 'No review in progress.'}
        </div>
        <div className="flex flex-wrap gap-2">
          {mine && (
            <>
              <button className="btn btn-success btn-sm" onClick={() => setDecision({ review: mine, mode: 'approve' })}>
                <Icon name="check" size={14} /> Approve
              </button>
              <button className="btn btn-warning btn-sm" onClick={() => setDecision({ review: mine, mode: 'changes' })}>
                <Icon name="edit" size={14} /> Request changes
              </button>
            </>
          )}
          {article.status !== 'ARCHIVED' && (
            <button className="btn btn-secondary btn-sm" onClick={() => setRequesting(true)}>
              <Icon name="inbox" size={14} /> Request review
            </button>
          )}
        </div>
      </div>

      {loading && !reviews && <Spinner />}
      {reviews?.length === 0 && <p className="muted-text text-sm">This article has never been reviewed.</p>}
      {reviews?.map((r) => (
        <div className="review-item" key={r.id}>
          <Avatar name={r.reviewer.name} size={32} />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <strong>{r.reviewer.name}</strong>
              <ReviewBadge status={r.status} />
              <span className="text-xs text-[var(--text-3)]" title={formatDateTime(r.created_at)}>
                requested by {r.requester.name} · {timeAgo(r.created_at)}
              </span>
            </div>
            {r.message && <div className="review-note">{r.message}</div>}
            {r.decision_note && (
              <div className="review-note" style={{ borderLeft: '3px solid var(--border-strong)' }}>
                <strong>Decision:</strong> {r.decision_note}
                {r.decided_at && <span className="text-xs text-[var(--text-3)]"> · {timeAgo(r.decided_at)}</span>}
              </div>
            )}
            {r.status === 'PENDING' && (
              <div className="comment-actions">
                {isAdmin && r.reviewer.id !== user.id && (
                  <button className="link-btn text-xs" onClick={() => setDecision({ review: r, mode: 'approve' })}>
                    Approve on behalf
                  </button>
                )}
                {(r.requester.id === user.id || isAdmin) && (
                  <button className="link-btn text-xs" onClick={() => cancel(r)}>
                    Cancel request
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      ))}

      <RequestReviewModal open={requesting} article={article} onClose={() => setRequesting(false)} onDone={refresh} />
      <DecisionModal
        review={decision?.review}
        mode={decision?.mode}
        onClose={() => setDecision(null)}
        onDone={refresh}
      />
    </div>
  );
}
