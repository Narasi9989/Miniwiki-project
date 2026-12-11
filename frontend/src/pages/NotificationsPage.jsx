import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { Spinner } from '../components/Loader';
import { NotificationRow } from '../components/NotificationBell';
import PageHeader from '../components/PageHeader';
import Pagination from '../components/Pagination';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../hooks/useToast';
import { notificationService } from '../services/workspaceServices';
import { NOTIFICATION_META } from '../utils/format';

const GROUPS = {
  all: { label: 'All', types: null },
  reviews: { label: 'Reviews', types: ['REVIEW_REQUESTED', 'REVIEW_APPROVED', 'REVIEW_CHANGES_REQUESTED'] },
  mentions: { label: 'Mentions & comments', types: ['MENTION', 'COMMENT'] },
  updates: { label: 'Article updates', types: ['ARTICLE_UPDATED', 'OUTDATED_REPORT'] },
  health: { label: 'Health alerts', types: ['HEALTH_ALERT'] },
};

export default function NotificationsPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const [page, setPage] = useState(1);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [group, setGroup] = useState('all');
  const { data, loading, error, reload, setData } = useAsync(
    () => notificationService.list({ page, size: 50, unread_only: unreadOnly || undefined }),
    [page, unreadOnly],
  );

  const types = GROUPS[group].types;
  const items = (data?.items || []).filter((n) => !types || types.includes(n.type));

  const open = (n) => {
    if (!n.is_read) notificationService.markRead(n.id).catch(() => {});
    if (n.link) navigate(n.link);
  };
  const toggleRead = async (n) => {
    const updated = await (n.is_read ? notificationService.markUnread(n.id) : notificationService.markRead(n.id));
    setData((d) => ({
      ...d,
      unread_count: d.unread_count + (updated.is_read ? -1 : 1),
      items: d.items.map((x) => (x.id === n.id ? updated : x)),
    }));
  };
  const dismiss = async (n) => {
    await notificationService.remove(n.id);
    reload();
  };
  const markAll = async () => {
    try {
      await notificationService.markAllRead();
      toast.success('All notifications marked as read');
      reload();
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  return (
    <div className="page">
      <PageHeader
        eyebrow="Collaborate"
        title="Notifications"
        subtitle="Review requests, mentions, article updates and knowledge health alerts."
        actions={
          data?.unread_count > 0 && (
            <button className="btn btn-secondary" onClick={markAll}>
              <Icon name="check" size={15} /> Mark all as read ({data.unread_count})
            </button>
          )
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="segmented">
          {Object.entries(GROUPS).map(([key, g]) => (
            <button key={key} className={group === key ? 'active' : ''} onClick={() => setGroup(key)}>
              {g.label}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm text-[var(--text-2)]">
          <input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} /> Unread only
        </label>
        {loading && <Spinner size={16} />}
      </div>

      {error && <EmptyState icon="alert" title="Couldn't load notifications" description={getErrorMessage(error)} />}
      <div className="card overflow-hidden">
        {data && items.length === 0 && (
          <EmptyState icon="bell" title="You're all caught up" description="New notifications will appear here." />
        )}
        {items.map((n) => (
          <div key={n.id} className="flex items-stretch">
            <div className="min-w-0 flex-1">
              <NotificationRow n={n} onOpen={open} />
            </div>
            <div className="flex items-center gap-1 border-b border-[var(--border)] pr-3">
              <button
                className="icon-btn icon-btn-sm"
                title={n.is_read ? 'Mark as unread' : 'Mark as read'}
                aria-label={n.is_read ? 'Mark as unread' : 'Mark as read'}
                onClick={() => toggleRead(n)}
              >
                <Icon name={n.is_read ? 'mail' : 'check'} size={14} />
              </button>
              <button className="icon-btn icon-btn-sm" title="Dismiss" aria-label="Dismiss" onClick={() => dismiss(n)}>
                <Icon name="x" size={14} />
              </button>
            </div>
          </div>
        ))}
      </div>
      {data && data.pages > 1 && (
        <Pagination page={data.page} pages={data.pages} total={data.total} size={data.size} onPageChange={setPage} />
      )}
      <p className="field-hint mt-3">
        <Icon name="info" size={12} /> Types:{' '}
        {Object.values(NOTIFICATION_META)
          .map((m) => m.label)
          .join(' · ')}
      </p>
    </div>
  );
}
