import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import Avatar from '../components/Avatar';
import ActionMenu from '../components/ActionMenu';
import ConfirmDialog from '../components/ConfirmDialog';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { FullPageLoader, Spinner } from '../components/Loader';
import MarkdownRenderer from '../components/MarkdownRenderer';
import RoleBadge from '../components/RoleBadge';
import StatusBadge from '../components/StatusBadge';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import ActivityFeed from '../components/ActivityFeed';
import CommentsPanel from '../components/CommentsPanel';
import Modal from '../components/Modal';
import ReviewPanel, { RequestReviewModal } from '../components/ReviewPanel';
import { BookmarkButton } from '../contexts/BookmarksContext';
import LivePresence from '../live/LivePresence';
import { useLiveArticle } from '../live/useLiveArticle';
import { useAIStatus } from '../hooks/useAIStatus';
import { articleService } from '../services/articleService';
import { activityService, adminService, assistantService, bookmarkService, searchService } from '../services/workspaceServices';
import { formatDateTime, readingTime, timeAgo } from '../utils/format';
import { renderMarkdown } from '../utils/markdown';
import { permissions } from '../utils/permissions';

export default function ArticleDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const { data: article, loading, error, setData } = useAsync(() => articleService.get(id), [id]);
  const [confirm, setConfirm] = useState(null);
  const [busy, setBusy] = useState(false);
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = searchParams.get('tab') || 'comments';
  const setTab = (t) => setSearchParams({ tab: t }, { replace: true });
  const aiEnabled = useAIStatus();
  const [workspace, setWorkspace] = useState(null);
  const [requestOpen, setRequestOpen] = useState(false);
  const [outdatedOpen, setOutdatedOpen] = useState(false);
  const [commentCount, setCommentCount] = useState(null);
  const { data: related } = useAsync(() => searchService.related(id, 5).catch(() => []), [id]);
  const { data: timeline, reload: reloadTimeline } = useAsync(
    () => (tab === 'activity' ? activityService.forArticle(id, { size: 30 }) : Promise.resolve(null)),
    [id, tab],
  );

  useEffect(() => {
    adminService.workspace().then(setWorkspace).catch(() => {});
  }, []);

  const refreshArticle = useCallback(() => {
    articleService
      .get(id, { track: false })
      .then(setData)
      .catch(() => {});
    reloadTimeline();
  }, [id, setData, reloadTimeline]);

  const headings = useMemo(
    () => (article ? renderMarkdown(article.content).headings.filter((h) => h.level <= 3) : []),
    [article],
  );
  const activeHeading = useActiveHeading(headings);

  // Live updates: someone else saving, deleting or unpublishing this page while it is open.
  const [liveNotice, setLiveNotice] = useState(null);
  useEffect(() => setLiveNotice(null), [id]);
  const { status: liveStatus, presence } = useLiveArticle(id, 'viewing', (msg) => {
    const loaded = article?.version_count ?? 0;
    if (msg.type === 'watching' && article && msg.version_count > loaded) {
      setLiveNotice({ kind: 'updated', by: null }); // changed while we were disconnected
    } else if (msg.type === 'article.updated' && msg.version_count > loaded) {
      if (msg.by?.id === user.id) refreshArticle(); // our own save (this or another tab)
      else setLiveNotice({ kind: 'updated', by: msg.by, textChanged: msg.changed?.some((c) => c === 'title' || c === 'content') });
    } else if (msg.type === 'article.deleted') {
      setLiveNotice({ kind: 'deleted', by: msg.by });
    } else if (msg.type === 'article.unavailable' || (msg.type === 'error' && msg.code === 'not_found' && article)) {
      setLiveNotice({ kind: 'unavailable' });
    }
  });
  const showLatest = () => {
    setLiveNotice(null);
    refreshArticle();
  };

  if (loading && !article) return <FullPageLoader label="Loading article…" />;
  if (error || !article) {
    return (
      <div className="page">
        <EmptyState
          icon="file"
          title="Article not found"
          description={getErrorMessage(error, 'This article does not exist or you do not have access to it.')}
          action={
            <Link to="/articles" className="btn btn-primary">
              Back to articles
            </Link>
          }
        />
      </div>
    );
  }

  const role = user.role;
  const canEdit = permissions.editArticle(role, article);
  const isContributor = permissions.seeAllStatuses(role);
  const reviewRequired = workspace?.require_review_to_publish && !permissions.manageUsers(role);

  const changeStatus = async (status, message) => {
    setBusy(true);
    try {
      const updated = await articleService.update(article.id, {
        status,
        change_summary: `Status changed to ${status}`,
      });
      setData(updated);
      toast.success(message);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  };

  const deleteArticle = async () => {
    setBusy(true);
    try {
      await articleService.remove(article.id);
      toast.success('Article deleted');
      navigate('/articles', { replace: true });
    } catch (err) {
      toast.error(getErrorMessage(err));
      setBusy(false);
      setConfirm(null);
    }
  };

  const copyLink = async () => {
    const url = window.location.href.split('#')[0].split('?')[0];
    try {
      await navigator.clipboard.writeText(url);
      toast.success('Link copied');
    } catch {
      // The Clipboard API needs a secure context or permission: fall back to a hidden text area.
      const area = document.createElement('textarea');
      area.value = url;
      area.setAttribute('readonly', '');
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand('copy');
      area.remove();
      if (ok) toast.success('Link copied');
      else toast.error(`Could not copy automatically. Link: ${url}`);
    }
  };

  const confirmConfig = {
    archive: {
      title: 'Archive this article?',
      message: 'Archived articles are hidden from viewers and can only be edited by administrators.',
      confirmLabel: 'Archive',
      tone: 'warning',
      onConfirm: () => changeStatus('ARCHIVED', 'Article archived'),
    },
    delete: {
      title: 'Delete this article?',
      message: `“${article.title}” will be removed from the knowledge base. This is a soft delete and can be recovered from the database.`,
      confirmLabel: 'Delete article',
      tone: 'danger',
      onConfirm: deleteArticle,
    },
  }[confirm];

  const menuItems = [
    ...(permissions.viewVersions(role)
      ? [{ label: `Version history (${article.version_count})`, icon: 'history', onSelect: () => navigate(`/articles/${article.id}/versions`) }]
      : []),
    { label: 'Copy link', icon: 'link', onSelect: copyLink },
    'divider',
    ...(permissions.publishArticle(role) && article.status === 'DRAFT' && !reviewRequired
      ? [{ label: 'Publish now', icon: 'send', onSelect: () => changeStatus('PUBLISHED', 'Article published') }]
      : []),
    ...(isContributor && ['DRAFT', 'NEEDS_UPDATE'].includes(article.status)
      ? [{ label: 'Request review…', icon: 'inbox', onSelect: () => setRequestOpen(true) }]
      : []),
    ...(isContributor && article.status === 'PUBLISHED'
      ? [{ label: 'Mark needs update', icon: 'flag', onSelect: () => changeStatus('NEEDS_UPDATE', 'Flagged as needing an update') }]
      : []),
    ...(isContributor && article.status === 'NEEDS_UPDATE' && !reviewRequired
      ? [{ label: 'Mark up to date', icon: 'check', onSelect: () => changeStatus('PUBLISHED', 'Marked as up to date') }]
      : []),
    ...(permissions.archiveArticle(role) && article.status === 'ARCHIVED'
      ? [{ label: 'Unarchive & publish', icon: 'restore', onSelect: () => changeStatus('PUBLISHED', 'Article restored and published') }]
      : []),
    ...(permissions.archiveArticle(role) && article.status !== 'ARCHIVED'
      ? [{ label: 'Archive…', icon: 'archive', onSelect: () => setConfirm('archive') }]
      : []),
    { label: 'Report outdated…', icon: 'flag', onSelect: () => setOutdatedOpen(true) },
    ...(permissions.deleteArticle(role) ? ['divider', { label: 'Delete…', icon: 'trash', danger: true, onSelect: () => setConfirm('delete') }] : []),
  ].filter((item, i, arr) => item !== 'divider' || (i > 0 && arr[i - 1] !== 'divider' && i < arr.length - 1));

  const byYou = (person) => (person?.id === user.id ? 'You' : person?.name);
  const editor = article.last_editor || article.author;
  const edited = article.version_count > 0;

  return (
    <div className="page doc-page">
      {liveNotice && <LiveNotice notice={liveNotice} onShowLatest={showLatest} onDismiss={() => setLiveNotice(null)} />}

      <header className="doc-bar">
        <nav className="doc-crumbs" aria-label="Breadcrumb">
          <Link to="/articles">
            <Icon name="book" size={15} /> Articles
          </Link>
          <Icon name="chevronRight" size={13} />
          {article.category ? (
            <Link to={`/articles?category_id=${article.category.id}`}>{article.category.name}</Link>
          ) : (
            <span>Uncategorized</span>
          )}
        </nav>
        <div className="doc-bar-actions">
          <LivePresence status={liveStatus} presence={presence} currentUserId={user.id} />
          {busy && <Spinner size={14} />}
          <button type="button" className="btn btn-secondary btn-sm" onClick={copyLink} title="Copy a link to this page">
            Share
          </button>
          <BookmarkButton articleId={article.id} compact />
          {canEdit && (
            <Link to={`/articles/${article.id}/edit`} className="btn btn-primary btn-sm">
              <Icon name="edit" size={14} /> Edit
            </Link>
          )}
          <ActionMenu label="Document actions" items={menuItems} />
        </div>
      </header>

      <div className="doc-layout">
        <article className="doc-main">
          <h1 className="doc-title">{article.title}</h1>
          <div className="doc-meta">
            <Avatar name={edited ? editor.name : article.author.name} size={22} />
            <span>
              {edited
                ? `${byYou(editor)} updated ${timeAgo(article.updated_at)}`
                : `${byYou(article.author)} created ${timeAgo(article.created_at)}`}
            </span>
            {article.category && (
              <>
                <span aria-hidden="true">·</span>
                <Link to={`/articles?category_id=${article.category.id}`}>{article.category.name}</Link>
              </>
            )}
            <span aria-hidden="true">·</span>
            <span>{readingTime(article.content)} min read</span>
            {article.status !== 'PUBLISHED' && <StatusBadge status={article.status} />}
          </div>

          {article.status === 'ARCHIVED' && (
            <div className="alert alert-muted">
              <Icon name="archive" size={16} /> This article is archived and may contain outdated information.
            </div>
          )}
          {article.status === 'DRAFT' && (
            <div className="alert alert-warning">
              <Icon name="edit" size={16} /> This is a draft. It is not visible to viewers until it is published.
            </div>
          )}

          <MarkdownRenderer content={article.content} className="article-body doc-body" />

          {article.tags.length > 0 && (
            <div className="article-tags">
              <Icon name="tag" size={15} />
              {article.tags.map((tag) => (
                <Link key={tag} to={`/search?tag=${encodeURIComponent(tag)}`} className="chip">
                  #{tag}
                </Link>
              ))}
            </div>
          )}

          <section className="doc-discussion">
            <div className="home-tabs" role="tablist" aria-label="Discussion">
              <button
                type="button"
                role="tab"
                aria-selected={tab === 'comments'}
                className={`home-tab ${tab === 'comments' ? 'active' : ''}`}
                onClick={() => setTab('comments')}
              >
                Comments <span className="count-pill">{commentCount ?? article.comment_count}</span>
              </button>
              {isContributor && (
                <button
                  type="button"
                  role="tab"
                  aria-selected={tab === 'reviews'}
                  className={`home-tab ${tab === 'reviews' ? 'active' : ''}`}
                  onClick={() => setTab('reviews')}
                >
                  Reviews
                </button>
              )}
              <button
                type="button"
                role="tab"
                aria-selected={tab === 'activity'}
                className={`home-tab ${tab === 'activity' ? 'active' : ''}`}
                onClick={() => setTab('activity')}
              >
                Activity
              </button>
            </div>
            {tab === 'comments' && <CommentsPanel articleId={article.id} onCountChange={setCommentCount} />}
            {tab === 'reviews' && isContributor && <ReviewPanel article={article} onChanged={refreshArticle} />}
            {tab === 'activity' && <ActivityFeed items={timeline?.items} showArticle={false} />}
          </section>
        </article>

        <aside className="doc-rail" aria-label="Article details">
          {headings.length > 1 && (
            <nav className="doc-rail-block toc" aria-label="Contents">
              <h4 className="doc-rail-title">Contents</h4>
              <ul>
                {headings.map((h) => (
                  <li key={h.id} className={`toc-level-${h.level}`}>
                    <a
                      href={`#${h.id}`}
                      className={activeHeading === h.id ? 'active' : ''}
                      aria-current={activeHeading === h.id ? 'location' : undefined}
                      onClick={(e) => {
                        e.preventDefault();
                        document.getElementById(h.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                        window.history.replaceState(null, '', `#${h.id}`);
                      }}
                    >
                      {h.text}
                    </a>
                  </li>
                ))}
              </ul>
            </nav>
          )}

          {aiEnabled && <AISummaryCard articleId={article.id} />}

          {related?.length > 0 && (
            <div className="doc-rail-block">
              <h4 className="doc-rail-title">Related</h4>
              <ul className="doc-related">
                {related.map((r) => (
                  <li key={r.article.id}>
                    <Icon name="doc" size={15} />
                    <div className="min-w-0">
                      <Link to={`/articles/${r.article.id}`}>{r.article.title}</Link>
                      <div className="doc-related-reason">{r.reason}</div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="doc-rail-block">
            <h4 className="doc-rail-title">Details</h4>
            <dl className="doc-details">
              <div>
                <dt>Author</dt>
                <dd>{article.author.name}</dd>
              </div>
              <div>
                <dt>Status</dt>
                <dd>
                  <StatusBadge status={article.status} />
                </dd>
              </div>
              <div>
                <dt>Created</dt>
                <dd>{formatDateTime(article.created_at)}</dd>
              </div>
              <div>
                <dt>Updated</dt>
                <dd>{formatDateTime(article.updated_at)}</dd>
              </div>
              {article.last_editor && (
                <div>
                  <dt>Last edited by</dt>
                  <dd>{article.last_editor.name}</dd>
                </div>
              )}
              <div>
                <dt>Revisions</dt>
                <dd>{article.version_count}</dd>
              </div>
              <div>
                <dt>Views</dt>
                <dd>{article.view_count}</dd>
              </div>
            </dl>
          </div>
        </aside>
      </div>

      <RequestReviewModal
        open={requestOpen}
        article={article}
        onClose={() => setRequestOpen(false)}
        onDone={() => {
          refreshArticle();
          setTab('reviews');
        }}
      />
      <OutdatedModal open={outdatedOpen} article={article} onClose={() => setOutdatedOpen(false)} />

      {confirmConfig && (
        <ConfirmDialog
          open
          title={confirmConfig.title}
          message={confirmConfig.message}
          confirmLabel={confirmConfig.confirmLabel}
          tone={confirmConfig.tone}
          loading={busy}
          onConfirm={confirmConfig.onConfirm}
          onCancel={() => setConfirm(null)}
        />
      )}
    </div>
  );
}

function AISummaryCard({ articleId }) {
  const toast = useToast();
  const [summary, setSummary] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      setSummary(await assistantService.summarize(articleId));
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not summarize this article.'));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="doc-rail-block">
      <h4 className="doc-rail-title">
        <Icon name="sparkles" size={13} /> AI summary
      </h4>
      {!summary && (
        <button className="btn btn-secondary btn-block" onClick={run} disabled={busy}>
          {busy ? <Spinner size={14} /> : <Icon name="wand" size={15} />} {busy ? 'Summarizing…' : 'Summarize article'}
        </button>
      )}
      {summary && (
        <div className="text-sm">
          <p className="mt-0">{summary.summary}</p>
          {summary.key_points.length > 0 && (
            <ul className="mb-0 pl-4 text-[var(--text-2)]">
              {summary.key_points.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          )}
          <p className="field-hint mb-0">Generated by AI from this article only.</p>
        </div>
      )}
    </div>
  );
}

function OutdatedModal({ open, article, onClose }) {
  const toast = useToast();
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try {
      const res = await bookmarkService.reportOutdated(article.id, reason.trim());
      toast.success(res.message);
      setReason('');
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
      title="Report outdated content"
      subtitle="The author and administrators will be notified."
      footer={
        <>
          <button className="btn btn-ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button className="btn btn-warning" onClick={submit} disabled={busy || reason.trim().length < 3}>
            {busy ? <Spinner size={14} /> : <Icon name="flag" size={14} />} Send report
          </button>
        </>
      }
    >
      <label>
        <span className="field-label">What is outdated?</span>
        <textarea
          className="input textarea-sm"
          rows={4}
          autoFocus
          maxLength={1000}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder="e.g. The VPN portal moved to a new address."
        />
      </label>
    </Modal>
  );
}

/** Id of the heading currently at the top of the reading area (for the "On this page" outline). */
function useActiveHeading(headings) {
  const [active, setActive] = useState(null);
  useEffect(() => {
    if (!headings.length) return undefined;
    const elements = headings.map((h) => document.getElementById(h.id)).filter(Boolean);
    if (!elements.length) return undefined;
    const visible = new Map();
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => visible.set(e.target.id, e.isIntersecting));
        const firstVisible = elements.find((el) => visible.get(el.id));
        if (firstVisible) setActive(firstVisible.id);
      },
      { rootMargin: '-80px 0px -65% 0px' },
    );
    elements.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [headings]);
  return active;
}

function LiveNotice({ notice, onShowLatest, onDismiss }) {
  if (notice.kind === 'deleted' || notice.kind === 'unavailable') {
    return (
      <div className="live-banner live-banner-danger" role="alert">
        <Icon name={notice.kind === 'deleted' ? 'trash' : 'lock'} size={16} />
        <span>
          {notice.kind === 'deleted'
            ? `${notice.by?.name || 'Someone'} deleted this page. You're looking at the last saved copy.`
            : 'This page is no longer published, so you can no longer see its updates.'}
        </span>
        <Link to="/articles" className="btn btn-secondary btn-sm">
          Back to articles
        </Link>
      </div>
    );
  }
  return (
    <div className="live-banner" role="status">
      <Icon name="refresh" size={16} />
      <span>
        {notice.by ? <strong>{notice.by.name}</strong> : 'Someone'}{' '}
        {notice.textChanged === false ? 'changed the details of this page.' : 'saved a newer version of this page.'}
      </span>
      <button type="button" className="btn btn-primary btn-sm" onClick={onShowLatest}>
        Show latest
      </button>
      <button type="button" className="icon-btn icon-btn-sm" onClick={onDismiss} aria-label="Dismiss">
        <Icon name="x" size={14} />
      </button>
    </div>
  );
}
