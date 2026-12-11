import { useEffect, useState } from 'react';
import { getErrorMessage } from '../api/axiosClient';
import ActivityFeed from '../components/ActivityFeed';
import { AreaChart, shortDate } from '../components/charts/Charts';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { Spinner } from '../components/Loader';
import PageHeader from '../components/PageHeader';
import Pagination from '../components/Pagination';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { activityService, directoryService } from '../services/workspaceServices';
import { permissions } from '../utils/permissions';

const FILTERS = [
  { key: '', label: 'Everything', icon: 'activity' },
  { key: 'article.', label: 'Articles', icon: 'file' },
  { key: 'review.', label: 'Reviews', icon: 'inbox' },
  { key: 'comment.', label: 'Comments', icon: 'message' },
  { key: 'collection.', label: 'Collections', icon: 'layers' },
  { key: 'health.', label: 'Health', icon: 'heartPulse' },
];

export default function ActivityPage() {
  const { user } = useAuth();
  const [action, setAction] = useState('');
  const [actorId, setActorId] = useState('');
  const [days, setDays] = useState('');
  const [page, setPage] = useState(1);
  const [people, setPeople] = useState([]);
  const { data, loading, error } = useAsync(
    () => activityService.list({ action, actor_id: actorId, days, page, size: 20 }),
    [action, actorId, days, page],
  );
  // Daily volume for the last 14 days (fetched once, same visibility rules as the feed).
  const { data: recent } = useAsync(() => activityService.list({ days: 14, size: 100 }), []);

  useEffect(() => {
    directoryService.users().then(setPeople).catch(() => {});
  }, []);
  useEffect(() => setPage(1), [action, actorId, days]);

  const daily = (() => {
    const today = new Date();
    const buckets = Array.from({ length: 14 }, (_, i) => {
      const d = new Date(today);
      d.setDate(today.getDate() - (13 - i));
      return { day: d.toISOString().slice(0, 10), events: 0 };
    });
    for (const item of recent?.items || []) {
      const b = buckets.find((x) => x.day === item.created_at.slice(0, 10));
      if (b) b.events += 1;
    }
    return buckets;
  })();

  return (
    <div className="page">
      <PageHeader
        eyebrow="Collaborate"
        title="Activity Center"
        subtitle={
          permissions.seeAllStatuses(user.role)
            ? 'Everything happening across the knowledge base: edits, reviews, comments and more.'
            : 'Recent activity on published knowledge.'
        }
      />

      <section className="card panel">
        <div className="panel-header">
          <div>
            <h3>Activity, last 14 days</h3>
            <p>Events per day (most recent 100)</p>
          </div>
        </div>
        <AreaChart data={daily} xKey="day" series={[{ key: 'events', label: 'Events' }]} height={160} formatX={shortDate} />
      </section>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <div className="segmented">
          {FILTERS.map((f) => (
            <button key={f.key} className={action === f.key ? 'active' : ''} onClick={() => setAction(f.key)}>
              <Icon name={f.icon} size={13} /> {f.label}
            </button>
          ))}
        </div>
        <select className="select select-sm" value={actorId} onChange={(e) => setActorId(e.target.value)} aria-label="Person">
          <option value="">Anyone</option>
          {people.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <select className="select select-sm" value={days} onChange={(e) => setDays(e.target.value)} aria-label="Period">
          <option value="">All time</option>
          <option value="1">Last 24 hours</option>
          <option value="7">Last 7 days</option>
          <option value="30">Last 30 days</option>
        </select>
        {loading && <Spinner size={16} />}
      </div>

      {error && <EmptyState icon="alert" title="Couldn't load activity" description={getErrorMessage(error)} />}

      <section className="card panel mt-4">
        {data?.items.length === 0 ? (
          <EmptyState icon="activity" title="No activity" description="Try a different filter." />
        ) : (
          <ActivityFeed items={data?.items} />
        )}
        {data && data.pages > 1 && (
          <Pagination page={data.page} pages={data.pages} total={data.total} size={data.size} onPageChange={setPage} />
        )}
      </section>
    </div>
  );
}
