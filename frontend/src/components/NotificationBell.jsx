import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { notificationService } from '../services/workspaceServices';
import { NOTIFICATION_META, timeAgo } from '../utils/format';
import Icon from './Icon';
import { Spinner } from './Loader';

const POLL_MS = 60000;

export function NotificationRow({ n, onOpen }) {
  const meta = NOTIFICATION_META[n.type] || { icon: 'bell', tone: 'muted' };
  return (
    <button type="button" className={`notif-item ${n.is_read ? '' : 'unread'}`} onClick={() => onOpen(n)}>
      <span className={`notif-icon tone-${meta.tone}`}>
        <Icon name={meta.icon} size={15} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="notif-title block">{n.title}</span>
        {n.message && <span className="notif-msg">{n.message}</span>}
        <span className="notif-time block">
          {meta.label} · {timeAgo(n.created_at)}
        </span>
      </span>
      {!n.is_read && <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-[var(--primary)]" aria-label="Unread" />}
    </button>
  );
}

export default function NotificationBell() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [items, setItems] = useState(null);
  const [loading, setLoading] = useState(false);
  const ref = useRef(null);

  const refreshCount = useCallback(() => {
    notificationService
      .unreadCount()
      .then((d) => setUnread(d.unread_count))
      .catch(() => {});
  }, []);

  useEffect(() => {
    refreshCount();
    const timer = setInterval(refreshCount, POLL_MS);
    const onFocus = () => refreshCount();
    window.addEventListener('focus', onFocus);
    return () => {
      clearInterval(timer);
      window.removeEventListener('focus', onFocus);
    };
  }, [refreshCount]);

  useEffect(() => {
    if (!open) return undefined;
    setLoading(true);
    notificationService
      .list({ size: 12 })
      .then((d) => {
        setItems(d.items);
        setUnread(d.unread_count);
      })
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
    const close = (e) => !ref.current?.contains(e.target) && setOpen(false);
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);

  const openNotification = async (n) => {
    setOpen(false);
    if (!n.is_read) {
      setUnread((u) => Math.max(0, u - 1));
      notificationService.markRead(n.id).catch(() => {});
    }
    if (n.link) navigate(n.link);
  };

  const markAll = async () => {
    await notificationService.markAllRead();
    setItems((list) => list?.map((n) => ({ ...n, is_read: true })));
    setUnread(0);
  };

  return (
    <div className="notif-wrap" ref={ref}>
      <button
        className="icon-btn"
        onClick={() => setOpen((o) => !o)}
        aria-label={`Notifications${unread ? ` (${unread} unread)` : ''}`}
        title="Notifications"
      >
        <Icon name="bell" />
        {unread > 0 && <span className="notif-dot">{unread > 99 ? '99+' : unread}</span>}
      </button>
      {open && (
        <div className="notif-panel" role="dialog" aria-label="Notifications">
          <div className="notif-head">
            <span>Notifications</span>
            {unread > 0 && (
              <button className="link-btn text-xs" onClick={markAll}>
                Mark all as read
              </button>
            )}
          </div>
          <div className="notif-list">
            {loading && !items && (
              <div className="flex justify-center p-6">
                <Spinner />
              </div>
            )}
            {items?.length === 0 && (
              <div className="p-6 text-center text-sm text-[var(--text-3)]">
                <Icon name="bell" size={22} />
                <p>You&apos;re all caught up.</p>
              </div>
            )}
            {items?.map((n) => (
              <NotificationRow key={n.id} n={n} onOpen={openNotification} />
            ))}
          </div>
          <div className="notif-foot">
            <Link to="/notifications" onClick={() => setOpen(false)}>
              View all notifications
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
