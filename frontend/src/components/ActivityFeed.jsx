import { Link } from 'react-router-dom';
import { ACTIVITY_META, formatDateTime, timeAgo } from '../utils/format';
import Avatar from './Avatar';
import Icon from './Icon';

/** Timeline of activity log entries ("Sonal approved “API Design Standards”"). */
export default function ActivityFeed({ items, showArticle = true, compact = false }) {
  if (!items?.length) return <p className="muted-text text-sm">No activity yet.</p>;
  return (
    <ol className="timeline">
      {items.map((item) => {
        const meta = ACTIVITY_META[item.action] || { icon: 'activity', tone: 'muted' };
        return (
          <li key={item.id}>
            {item.actor ? (
              <Avatar name={item.actor.name} size={compact ? 26 : 30} />
            ) : (
              <span className={`notif-icon tone-${meta.tone}`}>
                <Icon name={meta.icon} size={14} />
              </span>
            )}
            <div className="timeline-body">
              <div>
                <strong>{item.actor?.name || 'System'}</strong> {item.message}
                {showArticle && item.article_id && item.article_title && !item.message.includes(item.article_title) && (
                  <>
                    {' '}
                    on <Link to={`/articles/${item.article_id}`}>{item.article_title}</Link>
                  </>
                )}
              </div>
              <div className="timeline-meta">
                <span className={`chip chip-sm tone-${meta.tone}`} style={{ color: 'var(--tone)' }}>
                  <Icon name={meta.icon} size={11} /> {item.action.split('.').pop().replace('_', ' ')}
                </span>
                {showArticle && item.article_id && item.message.includes(item.article_title || '\u0000') && (
                  <Link to={`/articles/${item.article_id}`} className="text-xs">
                    Open article
                  </Link>
                )}
                <span className="muted-text" title={formatDateTime(item.created_at)}>
                  · {timeAgo(item.created_at)}
                </span>
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
