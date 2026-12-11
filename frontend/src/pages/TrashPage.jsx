import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import Icon from '../components/Icon';
import { Spinner } from '../components/Loader';
import { useAsync } from '../hooks/useAsync';
import { useToast } from '../hooks/useToast';
import { articleService } from '../services/articleService';
import { debounce, onArticlesChanged } from '../utils/events';
import { timeAgo } from '../utils/format';

/** Deleted documents (GET /articles/trash) with Restore (POST /articles/{id}/restore). Admin only. */
export default function TrashPage() {
  const toast = useToast();
  const { data: items, loading, error, setData, reload } = useAsync(() => articleService.trash(), []);
  const [busyId, setBusyId] = useState(null);
  useEffect(() => {
    const refresh = debounce(reload, 350);
    const off = onArticlesChanged(refresh);
    return () => {
      refresh.cancel();
      off();
    };
  }, [reload]);

  const restore = async (article) => {
    setBusyId(article.id);
    try {
      await articleService.restoreDeleted(article.id);
      setData((list) => list.filter((a) => a.id !== article.id));
      toast.success(`Restored “${article.title}”`);
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not restore this document.'));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="page home-page">
      <header className="home-header">
        <h1>Trash</h1>
      </header>
      <p className="page-lede">Deleted documents stay here until they are restored. Only admins can see the trash.</p>

      <section aria-busy={loading}>
        {error && (
          <div className="alert alert-danger" role="alert">
            <Icon name="alert" size={16} /> {getErrorMessage(error, 'Could not load the trash.')}
            <button type="button" className="btn btn-secondary btn-sm ml-auto" onClick={reload}>
              Try again
            </button>
          </div>
        )}

        {loading && !items && (
          <div className="flex justify-center p-10">
            <Spinner />
          </div>
        )}

        {!loading && !error && items?.length === 0 && (
          <div className="home-empty">
            <Icon name="trash" size={28} />
            <h2>Trash is empty</h2>
            <p>Documents you delete will appear here, so they can be restored.</p>
          </div>
        )}

        {items?.length > 0 && (
          <ul className="doc-rows">
            {items.map((a) => (
              <li key={a.id} className="doc-row">
                <Icon name="doc" size={19} />
                <div className="doc-row-main">
                  <span className="doc-row-title static">{a.title}</span>
                  <div className="doc-row-meta">
                    Deleted {timeAgo(a.updated_at)}
                    {a.category && <> · in {a.category.name}</>} · by {a.author.name}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => restore(a)}
                  disabled={busyId === a.id}
                >
                  {busyId === a.id ? <Spinner size={14} /> : <Icon name="restore" size={15} />} Restore
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {items?.length > 0 && (
        <p className="text-sm text-[var(--text-3)]">
          Restored documents keep their status and history. <Link to="/articles">Browse all articles</Link>
        </p>
      )}
    </div>
  );
}
