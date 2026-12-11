import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { getErrorMessage, getFieldErrors } from '../api/axiosClient';
import ArticleForm from '../components/ArticleForm';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { FullPageLoader, Spinner } from '../components/Loader';
import Modal from '../components/Modal';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import LivePresence from '../live/LivePresence';
import { useLiveArticle } from '../live/useLiveArticle';
import { articleService } from '../services/articleService';
import { formatDateTime } from '../utils/format';
import { permissions } from '../utils/permissions';

export default function ArticleEditPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const { data: article, loading, error } = useAsync(() => articleService.get(id), [id]);

  // Optimistic locking: the version this editor started from. Saves send it as base_version_count
  // and the server refuses (409) when someone else saved in between.
  const baseVersion = useRef(null);
  useEffect(() => {
    if (article && baseVersion.current === null) baseVersion.current = article.version_count;
  }, [article]);
  useEffect(() => {
    baseVersion.current = null;
  }, [id]);

  const lastPayload = useRef(null);
  const [remoteChange, setRemoteChange] = useState(null); // someone else saved / deleted while editing
  const [conflict, setConflict] = useState(null); // details from a refused save

  const { status: liveStatus, presence } = useLiveArticle(id, 'editing', (msg) => {
    const base = baseVersion.current;
    if (base === null) return;
    if ((msg.type === 'watching' || msg.type === 'article.updated') && msg.version_count > base) {
      setRemoteChange({ kind: 'updated', by: msg.by || null, at: msg.updated_at });
    } else if (msg.type === 'article.deleted') {
      setRemoteChange({ kind: 'deleted', by: msg.by });
    }
  });

  if (loading && !article) return <FullPageLoader label="Loading article…" />;
  if (error || !article) {
    return (
      <div className="page">
        <EmptyState
          icon="alert"
          title="Article unavailable"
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

  if (!permissions.editArticle(user.role, article)) {
    return (
      <div className="page">
        <EmptyState
          icon="lock"
          title="Editing not allowed"
          description="Archived articles can only be edited by administrators."
          action={
            <Link to={`/articles/${id}`} className="btn btn-primary">
              View article
            </Link>
          }
        />
      </div>
    );
  }

  const save = async (payload, base) => {
    setSubmitting(true);
    try {
      await articleService.update(id, { ...payload, base_version_count: base });
      toast.success('Changes saved. The previous version is kept in history.');
      navigate(`/articles/${id}`);
    } catch (err) {
      const details = err?.response?.data?.details;
      if (err?.response?.status === 409 && details?.reason === 'edit_conflict') {
        setConflict(details); // keep the form exactly as typed
      } else {
        setFieldErrors(getFieldErrors(err));
        toast.error(getErrorMessage(err));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = (payload) => {
    lastPayload.current = payload;
    save(payload, baseVersion.current ?? article.version_count);
  };

  const overwrite = () => {
    const latest = conflict.current_version_count;
    setConflict(null);
    baseVersion.current = latest;
    setRemoteChange(null);
    save(lastPayload.current, latest);
  };

  return (
    <div className="page">
      <div className="breadcrumb breadcrumb-live">
        <Link to="/articles">Articles</Link>
        <Icon name="chevronRight" size={14} />
        <Link to={`/articles/${id}`}>{article.title}</Link>
        <Icon name="chevronRight" size={14} />
        <span>Edit</span>
        <LivePresence status={liveStatus} presence={presence} currentUserId={user.id} />
      </div>

      {remoteChange?.kind === 'updated' && (
        <div className="live-banner live-banner-warning" role="alert">
          <Icon name="alert" size={16} />
          <span>
            {remoteChange.by ? <strong>{remoteChange.by.name}</strong> : 'Someone'} saved a newer version
            {remoteChange.at ? ` at ${formatDateTime(remoteChange.at)}` : ''} while you were editing. Your changes are
            safe: when you save, you'll choose whether to overwrite theirs.
          </span>
          <a className="btn btn-secondary btn-sm" href={`/articles/${id}`} target="_blank" rel="noreferrer">
            Open their version
          </a>
        </div>
      )}
      {remoteChange?.kind === 'deleted' && (
        <div className="live-banner live-banner-danger" role="alert">
          <Icon name="trash" size={16} />
          <span>
            {remoteChange.by?.name || 'Someone'} deleted this page. Saving will fail; copy anything you want to keep.
          </span>
        </div>
      )}

      <PageHeader
        title="Edit article"
        subtitle={`Currently at revision ${article.version_count + 1}`}
        actions={
          <>
            <StatusBadge status={article.status} />
            <Link to={`/articles/${id}/versions`} className="btn btn-secondary btn-sm">
              <Icon name="history" size={15} /> History
            </Link>
          </>
        }
      />
      <ArticleForm
        mode="edit"
        initial={{
          title: article.title,
          content: article.content,
          category_id: article.category?.id ? String(article.category.id) : '',
          tags: article.tags,
          status: article.status,
          change_summary: '',
        }}
        submitting={submitting}
        fieldErrors={fieldErrors}
        onSubmit={handleSubmit}
        onCancel={() => navigate(`/articles/${id}`)}
      />

      <Modal
        open={Boolean(conflict)}
        title="Someone else saved this page"
        subtitle="Your changes have not been saved yet."
        onClose={() => setConflict(null)}
        footer={
          <>
            <button type="button" className="btn btn-secondary" onClick={() => setConflict(null)}>
              Keep editing
            </button>
            <button type="button" className="btn btn-danger" onClick={overwrite} disabled={submitting}>
              {submitting ? <Spinner size={14} /> : <Icon name="save" size={15} />} Overwrite with my changes
            </button>
          </>
        }
      >
        {conflict && (
          <div className="conflict-body">
            <p>
              <strong>{conflict.last_editor?.name || 'Another user'}</strong> saved a newer version
              {conflict.updated_at ? ` at ${formatDateTime(conflict.updated_at)}` : ''}, after you started editing.
            </p>
            <p>
              If you overwrite, their version is still kept in the page history and can be restored, but readers will
              see yours. To combine both, open their version, copy what you need into your edit, then save.
            </p>
            <a href={`/articles/${id}`} target="_blank" rel="noreferrer" className="link-inline">
              <Icon name="arrowRight" size={14} /> Open their version in a new tab
            </a>
          </div>
        )}
      </Modal>
    </div>
  );
}
