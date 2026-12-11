import { useState } from 'react';
import { getErrorMessage } from '../api/axiosClient';
import Avatar from '../components/Avatar';
import { AreaChart, Donut, HBarList, StackedBarChart, shortDate } from '../components/charts/Charts';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { FullPageLoader, Spinner } from '../components/Loader';
import PageHeader from '../components/PageHeader';
import RoleBadge from '../components/RoleBadge';
import { useAsync } from '../hooks/useAsync';
import { analyticsService } from '../services/workspaceServices';
import { STATUS_COLOR, STATUS_META } from '../utils/format';

const PERIODS = [7, 30, 90];

function Kpi({ label, value, icon, hint }) {
  return (
    <div className="card kpi">
      <div className="kpi-label">
        <Icon name={icon} size={13} /> {label}
      </div>
      <div className="kpi-value">{value?.toLocaleString() ?? '—'}</div>
      {hint && <div className="kpi-hint">{hint}</div>}
    </div>
  );
}

export default function AnalyticsPage() {
  const [days, setDays] = useState(30);
  const { data, loading, error } = useAsync(() => analyticsService.overview(days), [days]);

  if (error) return <EmptyState icon="alert" title="Couldn't load analytics" description={getErrorMessage(error)} />;
  if (!data) return <FullPageLoader label="Crunching the numbers…" />;

  const t = data.totals;
  const weekly = (() => {
    // Fold the daily series into weeks for long periods so bars stay readable.
    if (days <= 30) return data.daily;
    const weeks = [];
    data.daily.forEach((d, i) => {
      if (i % 7 === 0) weeks.push({ day: d.day, views: 0, edits: 0, searches: 0 });
      const w = weeks[weeks.length - 1];
      w.views += d.views;
      w.edits += d.edits;
      w.searches += d.searches;
    });
    return weeks;
  })();

  return (
    <div className="page">
      <PageHeader
        eyebrow="Insights"
        title="Analytics"
        subtitle="How your team finds, reads and grows its knowledge."
        actions={
          <div className="segmented">
            {PERIODS.map((p) => (
              <button key={p} className={days === p ? 'active' : ''} onClick={() => setDays(p)}>
                {p} days
              </button>
            ))}
            {loading && <Spinner size={14} />}
          </div>
        }
      />

      <div className="kpi-grid">
        <Kpi label="Article views" value={t.views} icon="eye" hint={`${t.unique_viewers} unique readers`} />
        <Kpi label="Searches" value={t.searches} icon="search" hint={`${t.zero_result_searches} with no results`} />
        <Kpi label="Articles created" value={t.articles_created} icon="plus" />
        <Kpi label="Edits" value={t.edits} icon="edit" />
        <Kpi label="Comments" value={t.comments} icon="message" />
        <Kpi label="Reviews completed" value={t.reviews_completed} icon="check" />
        <Kpi label="AI requests" value={t.ai_requests} icon="sparkles" />
      </div>

      <section className="card panel mt-4">
        <div className="panel-header">
          <div>
            <h3>Engagement over time</h3>
            <p>{days <= 30 ? 'Per day' : 'Per week'} · views, edits and searches</p>
          </div>
        </div>
        <AreaChart
          data={weekly}
          xKey="day"
          formatX={shortDate}
          area={false}
          series={[
            { key: 'views', label: 'Views' },
            { key: 'edits', label: 'Edits' },
            { key: 'searches', label: 'Searches' },
          ]}
        />
      </section>

      <div className="grid-2 mt-4">
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>Article growth</h3>
              <p>Total articles, last 12 weeks</p>
            </div>
          </div>
          <AreaChart data={data.growth} xKey="period_start" formatX={shortDate} series={[{ key: 'total', label: 'Total articles' }]} height={200} />
        </section>
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>New articles per week</h3>
              <p>Last 12 weeks</p>
            </div>
          </div>
          <StackedBarChart data={data.growth} xKey="period_start" formatX={shortDate} series={[{ key: 'created', label: 'Created' }]} height={200} />
        </section>
      </div>

      <div className="grid-2 mt-4">
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>
                <Icon name="eye" size={15} /> Most viewed articles
              </h3>
              <p>Views in the last {days} days</p>
            </div>
          </div>
          <HBarList
            items={data.most_viewed.map((a) => ({
              key: a.article_id,
              label: a.title,
              value: a.views,
              hint: `· ${a.unique_viewers} readers`,
              to: `/articles/${a.article_id}`,
            }))}
          />
        </section>
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>
                <Icon name="search" size={15} /> Most searched topics
              </h3>
              <p>Zero-result searches reveal missing knowledge</p>
            </div>
          </div>
          <HBarList
            color="var(--viz-2)"
            items={data.top_searches.map((s) => ({
              key: s.query,
              label: s.query,
              value: s.count,
              hint: s.zero_results ? `· ${s.zero_results} no results` : `· avg ${s.avg_results} results`,
              to: `/search?q=${encodeURIComponent(s.query)}`,
            }))}
          />
        </section>
      </div>

      <div className="grid-2 mt-4">
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>
                <Icon name="users" size={15} /> Most active contributors
              </h3>
              <p>Score = 5×created + 3×reviews + 2×edits + comments</p>
            </div>
          </div>
          {data.top_contributors.length === 0 ? (
            <p className="muted-text text-sm">No contributions in this period.</p>
          ) : (
            <div className="table-scroll">
              <table className="chart-table">
                <thead>
                  <tr>
                    <th>Contributor</th>
                    <th>Created</th>
                    <th>Edits</th>
                    <th>Reviews</th>
                    <th>Comments</th>
                    <th>Score</th>
                  </tr>
                </thead>
                <tbody>
                  {data.top_contributors.map((c) => (
                    <tr key={c.user.id}>
                      <td>
                        <span className="flex items-center gap-2">
                          <Avatar name={c.user.name} size={22} />
                          <span className="text-[var(--text)]">{c.user.name}</span>
                          <RoleBadge role={c.user.role} />
                        </span>
                      </td>
                      <td>{c.articles_created}</td>
                      <td>{c.edits}</td>
                      <td>{c.reviews}</td>
                      <td>{c.comments}</td>
                      <td>
                        <strong className="text-[var(--text)]">{c.score}</strong>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <section className="card panel">
          <div className="panel-header">
            <div>
              <h3>Lifecycle status</h3>
              <p>All active articles</p>
            </div>
          </div>
          <Donut
            centerLabel="articles"
            items={Object.entries(data.status_breakdown).map(([status, value]) => ({
              label: STATUS_META[status]?.label || status,
              value,
              color: STATUS_COLOR[status],
              icon: STATUS_META[status]?.icon,
              to: `/articles?status=${status}`,
            }))}
          />
        </section>
      </div>

      <section className="card panel mt-4">
        <div className="panel-header">
          <div>
            <h3>
              <Icon name="folder" size={15} /> Articles by category
            </h3>
            <p>Total articles; the hint shows how many are published</p>
          </div>
        </div>
        <HBarList
          items={data.categories.map((c) => ({
            key: c.category_id ?? 'none',
            label: c.name,
            value: c.total,
            hint: `· ${c.published} published`,
            to: c.category_id ? `/articles?category_id=${c.category_id}` : undefined,
          }))}
        />
      </section>
    </div>
  );
}
