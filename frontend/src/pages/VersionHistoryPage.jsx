import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import Avatar from '../components/Avatar';
import ConfirmDialog from '../components/ConfirmDialog';
import DiffViewer from '../components/DiffViewer';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { FullPageLoader, Spinner } from '../components/Loader';
import MarkdownRenderer from '../components/MarkdownRenderer';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { articleService } from '../services/articleService';
import { formatDateTime, timeAgo } from '../utils/format';
import { permissions } from '../utils/permissions';

const CURRENT = 'current';

export default function VersionHistoryPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const { data, loading, error, reload } = useAsync(
    () => Promise.all([articleService.get(id), articleService.versions(id)]),
    [id],
  );
  const [panel, setPanel] = useState({ mode: 'compare' });
  const [from, setFrom] = useState('');
  const [to, setTo] = useState(CURRENT);
  const [diff, setDiff] = useState(null);
  const [diffLoading, setDiffLoading] = useState(false);
  const [snapshot, setSnapshot] = useState(null);
  const [restoreTarget, setRestoreTarget] = useState(null);
  const [restoring, setRestoring] = useState(false);

  const [article, versions] = data || [null, []];

  useEffect(() => {
    if (versions.length && !from) setFrom(String(versions[0].version_no));
  }, [versions, from]);

  useEffect(() => {
    if (!from || panel.mode !== 'compare') return;
    if (to !== CURRENT && to === from) {
      setDiff(null);
      return;
    }
    let active = true;
    setDiffLoading(true);
    articleService
      .compare(id, Number(from), to === CURRENT ? undefined : Number(to))
      .then((res) => active && setDiff(res))
      .catch((err) => active && toast.error(getErrorMessage(err)))
      .finally(() => active && setDiffLoading(false));
    return () => {
      active = false;
    };
  }, [id, from, to, panel.mode, toast]);

  const viewVersion = async (version) => {
    setPanel({ mode: 'view', versionId: version.id });
    setSnapshot(null);
    try {
      setSnapshot(await articleService.version(id, version.id));
    } catch (err) {
      toast.error(getErrorMessage(err));
    }
  };

  const compareWithCurrent = (version) => {
    setFrom(String(version.version_no));
    setTo(CURRENT);
    setPanel({ mode: 'compare' });
  };

  const doRestore = async () => {
    setRestoring(true);
    try {
      await articleService.restore(id, restoreTarget.id);
      toast.success(`Restored content from version ${restoreTarget.version_no}`);
      setRestoreTarget(null);
      setFrom('');
      setTo(CURRENT);
      setPanel({ mode: 'compare' });
      reload();
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setRestoring(false);
    }
  };

  if (loading && !data) return <FullPageLoader label="Loading history…" />;
  if (error || !article) {
    return (
      <div className="page">
        <EmptyState
          icon="alert"
          title="History unavailable"
          description={getErrorMessage(error, 'Article not found')}
          action={
            <Link to="/articles" className="btn btn-primary">
              Back to articles
            </Link>
          }
        />
      </div>
    );
  }

  const canRestore = permissions.editArticle(user.role, article);

  return (
    <div className="page">
      <div className="breadcrumb">
        <Link to="/articles">Articles</Link>
        <Icon name="chevronRight" size={14} />
        <Link to={`/articles/${id}`} className="truncate">
          {article.title}
        </Link>
        <Icon name="chevronRight" size={14} />
        <span>Version history</span>
      </div>

      <PageHeader
        eyebrow="Version history"
        title={article.title}
        subtitle={`${versions.length} previous version${versions.length === 1 ? '' : 's'} · current revision updated ${timeAgo(article.updated_at)}`}
        actions={
          <>
            <StatusBadge status={article.status} />
            <Link to={`/articles/${id}`} className="btn btn-secondary btn-sm">
              <Icon name="eye" size={15} /> View article
            </Link>
          </>
        }
      />

      {versions.length === 0 ? (
        <EmptyState
          icon="history"
          title="No previous versions yet"
          description="Each time this article is edited, the previous content is saved here automatically."
          action={
            canRestore && (
              <Link to={`/articles/${id}/edit`} className="btn btn-primary">
                <Icon name="edit" size={16} /> Edit article
              </Link>
            )
          }
        />
      ) : (
        <>
          <div className="card table-card">
            <div className="table-scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th>Version</th>
                    <th>Updated by</th>
                    <th>Updated on</th>
                    <th>Change summary</th>
                    <th className="text-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  <tr className="current-row">
                    <td>
                      <span className="version-pill current">Current</span>
                    </td>
                    <td colSpan={2} className="muted-text">
                      Live content · {formatDateTime(article.updated_at)}
                    </td>
                    <td className="muted-text">{article.title}</td>
                    <td />
                  </tr>
                  {versions.map((v) => (
                    <tr key={v.id} className={panel.versionId === v.id ? 'selected-row' : ''}>
                      <td>
                        <span className="version-pill">v{v.version_no}</span>
                      </td>
                      <td>
                        <span className="table-author">
                          <Avatar name={v.updated_by.name} size={24} />
                          {v.updated_by.name}
                        </span>
                      </td>
                      <td className="nowrap" title={formatDateTime(v.updated_at)}>
                        {formatDateTime(v.updated_at)}
                      </td>
                      <td>{v.change_summary || <span className="muted-text">No summary</span>}</td>
                      <td className="text-right nowrap">
                        <div className="row-actions">
                          <button className="btn btn-ghost btn-xs" onClick={() => viewVersion(v)} title="View snapshot">
                            <Icon name="eye" size={14} /> View
                          </button>
                          <button className="btn btn-ghost btn-xs" onClick={() => compareWithCurrent(v)} title="Compare with current">
                            <Icon name="compare" size={14} /> Diff
                          </button>
                          {canRestore && (
                            <button className="btn btn-ghost btn-xs" onClick={() => setRestoreTarget(v)} title="Restore this version">
                              <Icon name="restore" size={14} /> Restore
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card panel version-panel">
            <div className="panel-header">
              <div className="segmented">
                <button className={panel.mode === 'compare' ? 'active' : ''} onClick={() => setPanel({ mode: 'compare' })}>
                  <Icon name="compare" size={14} /> Compare
                </button>
                <button
                  className={panel.mode === 'view' ? 'active' : ''}
                  onClick={() => versions[0] && viewVersion(versions.find((v) => v.id === panel.versionId) || versions[0])}
                >
                  <Icon name="eye" size={14} /> Snapshot
                </button>
              </div>
              {panel.mode === 'compare' && (
                <div className="compare-controls">
                  <select className="select select-sm" value={from} onChange={(e) => setFrom(e.target.value)} aria-label="From version">
                    {versions.map((v) => (
                      <option key={v.id} value={v.version_no}>
                        v{v.version_no}
                      </option>
                    ))}
                  </select>
                  <Icon name="arrowRight" size={16} />
                  <select className="select select-sm" value={to} onChange={(e) => setTo(e.target.value)} aria-label="To version">
                    <option value={CURRENT}>Current</option>
                    {versions.map((v) => (
                      <option key={v.id} value={v.version_no}>
                        v{v.version_no}
                      </option>
                    ))}
                  </select>
                  {diffLoading && <Spinner size={14} />}
                </div>
              )}
            </div>

            {panel.mode === 'compare' &&
              (to !== CURRENT && to === from ? (
                <div className="diff-empty">Select two different versions to compare.</div>
              ) : (
                <DiffViewer diff={diff} />
              ))}

            {panel.mode === 'view' &&
              (snapshot ? (
                <div className="snapshot">
                  <div className="snapshot-meta">
                    <span className="version-pill">v{snapshot.version_no}</span>
                    <span>
                      Saved by <strong>{snapshot.updated_by.name}</strong> on {formatDateTime(snapshot.updated_at)}
                    </span>
                    {snapshot.change_summary && <span className="muted-text">— {snapshot.change_summary}</span>}
                  </div>
                  <h2 className="snapshot-title">{snapshot.title_snapshot}</h2>
                  <MarkdownRenderer content={snapshot.content_snapshot} className="article-body" />
                </div>
              ) : (
                <div className="diff-empty">
                  <Spinner /> Loading snapshot…
                </div>
              ))}
          </div>
        </>
      )}

      <ConfirmDialog
        open={Boolean(restoreTarget)}
        title={`Restore version ${restoreTarget?.version_no}?`}
        message="The article title and content will be replaced with this version. The current content will be saved as a new version, so nothing is lost."
        confirmLabel="Restore version"
        tone="primary"
        loading={restoring}
        onConfirm={doRestore}
        onCancel={() => setRestoreTarget(null)}
      />
    </div>
  );
}
