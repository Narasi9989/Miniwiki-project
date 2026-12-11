import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import { AreaChart, Gauge, HBarList } from '../components/charts/Charts';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { FullPageLoader, Spinner } from '../components/Loader';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../hooks/useToast';
import { healthService } from '../services/workspaceServices';
import { formatDateTime, timeAgo } from '../utils/format';

const ISSUE_TABS = [
  { key: 'stale', label: 'Stale', icon: 'clock', total: 'stale' },
  { key: 'needs_update', label: 'Needs update', icon: 'flag', total: 'needs_update' },
  { key: 'broken_links', label: 'Broken links', icon: 'unlink', total: 'broken_links' },
  { key: 'duplicates', label: 'Duplicates', icon: 'copy', total: 'duplicate_pairs' },
  { key: 'missing_tags', label: 'Missing tags', icon: 'tag', total: 'missing_tags' },
  { key: 'missing_category', label: 'No category', icon: 'folder', total: 'missing_category' },
  { key: 'stuck_reviews', label: 'Stuck in review', icon: 'inbox', total: 'stuck_reviews' },
];

const REASON = {
  missing: { label: 'Target does not exist', tone: 'danger' },
  deleted: { label: 'Target was deleted', tone: 'danger' },
  archived: { label: 'Target is archived', tone: 'warning' },
};

function ArticleIssue({ a, extra }) {
  return (
    <div className="issue-row">
      <div className="min-w-0">
        <Link to={`/articles/${a.id}`}>{a.title}</Link>
        <div className="text-xs text-[var(--text-3)]">
          {a.author_name} · {a.category_name || 'Uncategorized'} · updated {a.days_since_update} days ago
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {extra}
        <StatusBadge status={a.status} />
        <Link className="btn btn-ghost btn-xs" to={`/articles/${a.id}/edit`}>
          <Icon name="edit" size={12} /> Fix
        </Link>
      </div>
    </div>
  );
}

export default function HealthPage() {
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') || 'stale';
  const { data: report, error, setData } = useAsync(() => healthService.report(), []);
  const { data: history, reload: reloadHistory } = useAsync(() => healthService.history(), []);
  const [scanning, setScanning] = useState(false);

  const scan = async () => {
    setScanning(true);
    try {
      setData(await healthService.scan());
      reloadHistory();
      toast.success('Health scan complete');
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setScanning(false);
    }
  };

  if (error) return <EmptyState icon="alert" title="Couldn't load the health report" description={getErrorMessage(error)} />;
  if (!report) return <FullPageLoader label="Checking knowledge health…" />;

  const t = report.totals;
  const list = report[tab] || [];

  return (
    <div className="page">
      <PageHeader
        eyebrow="Insights"
        title="Knowledge Health Center"
        subtitle="Find stale, broken, duplicated and under-tagged knowledge before your readers do."
        actions={
          <button className="btn btn-primary" onClick={scan} disabled={scanning}>
            {scanning ? <Spinner size={14} /> : <Icon name="refresh" size={15} />} Run health scan
          </button>
        }
      />

      <div className="grid-3">
        <section className="card panel flex items-center gap-5">
          <Gauge value={report.score} label={`Grade ${report.grade}`} />
          <div className="min-w-0">
            <h3 className="m-0 text-base">Health score</h3>
            <p className="muted-text m-0 mt-1 text-sm">
              {t.checked_articles} active articles checked
              <br />
              Last scan {timeAgo(report.generated_at)}
              {report.generated_by ? ` by ${report.generated_by.name}` : ''}
            </p>
            <p className="field-hint mb-0" title={formatDateTime(report.generated_at)}>
              Stale = not updated in {report.stale_after_days}+ days
            </p>
          </div>
        </section>
        <section className="card panel" style={{ gridColumn: 'span 2' }}>
          <div className="panel-header">
            <div>
              <h3>Score trend</h3>
              <p>One point per saved scan</p>
            </div>
          </div>
          {history?.length > 1 ? (
            <AreaChart
              data={history.map((h) => ({ ...h, label: h.generated_at }))}
              xKey="label"
              formatX={(iso) => new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
              series={[{ key: 'score', label: 'Score' }]}
              height={150}
            />
          ) : (
            <p className="muted-text text-sm">Run more scans to see a trend.</p>
          )}
        </section>
      </div>

      <section className="card panel mt-4">
        <div className="panel-header">
          <div>
            <h3>
              <Icon name="lightbulb" size={15} /> Recommendations
            </h3>
          </div>
        </div>
        <ul className="m-0 flex list-none flex-col gap-2 p-0 text-sm">
          {report.recommendations.map((r) => (
            <li key={r} className="flex gap-2">
              <Icon name="arrowRight" size={14} /> {r}
            </li>
          ))}
        </ul>
      </section>

      <div className="dashboard-grid mt-4">
        <section className="card panel">
          <div className="tabs" role="tablist">
            {ISSUE_TABS.map((it) => (
              <button
                key={it.key}
                role="tab"
                className={`tab ${tab === it.key ? 'active' : ''}`}
                onClick={() => setParams({ tab: it.key }, { replace: true })}
              >
                <Icon name={it.icon} size={14} /> {it.label}
                <span className="count-pill">{t[it.total]}</span>
              </button>
            ))}
          </div>

          {list.length === 0 && <EmptyState icon="check" title="No issues found" description="Nothing to fix in this category." />}

          {tab === 'broken_links' &&
            list.map((b, i) => (
              <div className="issue-row" key={`${b.article_id}-${i}`}>
                <div className="min-w-0">
                  <Link to={`/articles/${b.article_id}`}>{b.article_title}</Link>
                  <div className="text-xs text-[var(--text-3)]">
                    Link “{b.link_text}” → <code>{b.target}</code>
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <span className={`badge badge-${REASON[b.reason].tone}`}>
                    <Icon name="unlink" size={11} /> {REASON[b.reason].label}
                  </span>
                  <Link className="btn btn-ghost btn-xs" to={`/articles/${b.article_id}/edit`}>
                    <Icon name="edit" size={12} /> Fix
                  </Link>
                </div>
              </div>
            ))}

          {tab === 'duplicates' &&
            list.map((d) => (
              <div className="issue-row" key={`${d.first.id}-${d.second.id}`}>
                <div className="min-w-0">
                  <Link to={`/articles/${d.first.id}`}>{d.first.title}</Link>
                  <span className="mx-2 text-[var(--text-3)]">↔</span>
                  <Link to={`/articles/${d.second.id}`}>{d.second.title}</Link>
                  <div className="text-xs text-[var(--text-3)]">
                    {d.same_title ? 'Identical titles' : 'Near-identical content'} · {d.first.author_name} / {d.second.author_name}
                  </div>
                </div>
                <span className="badge badge-warning shrink-0">
                  <Icon name="copy" size={11} /> {Math.round(d.similarity * 100)}% similar
                </span>
              </div>
            ))}

          {!['broken_links', 'duplicates'].includes(tab) &&
            list.map((a) => (
              <ArticleIssue
                key={a.id}
                a={a}
                extra={
                  tab === 'stale' && (
                    <span className="badge badge-warning">
                      <Icon name="clock" size={11} /> {a.days_since_update}d
                    </span>
                  )
                }
              />
            ))}
        </section>

        <div className="dashboard-side">
          <section className="card panel">
            <div className="panel-header">
              <div>
                <h3>Health by category</h3>
                <p>Weakest first (score out of 100)</p>
              </div>
            </div>
            <HBarList
              items={report.categories.map((c) => ({
                key: c.category_id ?? 'none',
                label: c.name,
                value: c.score,
                hint: `· ${c.total} articles${c.stale ? `, ${c.stale} stale` : ''}`,
                color: c.score >= 80 ? 'var(--success)' : c.score >= 50 ? 'var(--warning)' : 'var(--danger)',
              }))}
            />
          </section>
          <section className="card panel">
            <div className="panel-header">
              <div>
                <h3>Issue summary</h3>
              </div>
            </div>
            <ul className="bar-list">
              {ISSUE_TABS.map((it) => (
                <li key={it.key}>
                  <button className="facet-option" onClick={() => setParams({ tab: it.key }, { replace: true })}>
                    <span>
                      <Icon name={it.icon} size={13} /> {it.label}
                    </span>
                    <strong>{t[it.total]}</strong>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
