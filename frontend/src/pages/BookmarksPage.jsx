import { Link } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { Skeleton } from '../components/Loader';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import { BookmarkButton } from '../contexts/BookmarksContext';
import { useAsync } from '../hooks/useAsync';
import { bookmarkService } from '../services/workspaceServices';
import { COLLECTION_KINDS, timeAgo } from '../utils/format';

function ArticleRow({ article, meta }) {
  return (
    <Link to={`/articles/${article.id}`} className="recent-item">
      <span className="recent-icon">
        <Icon name="file" size={18} />
      </span>
      <div className="recent-body">
        <div className="recent-title">{article.title}</div>
        <div className="recent-meta">
          {article.category?.name || 'Uncategorized'} · {article.author.name} · {meta}
        </div>
      </div>
      <StatusBadge status={article.status} />
      <BookmarkButton articleId={article.id} compact />
    </Link>
  );
}

export default function BookmarksPage() {
  const { data, loading, error } = useAsync(() => bookmarkService.overview(), []);

  if (error) return <EmptyState icon="alert" title="Couldn't load your saved items" description={getErrorMessage(error)} />;

  return (
    <div className="page">
      <PageHeader eyebrow="Workspace" title="Saved" subtitle="Your bookmarked articles, favourite collections and recent reading." />

      <div className="dashboard-grid">
        <section className="card panel recent-panel">
          <div className="panel-header">
            <div>
              <h3>
                <Icon name="bookmark" size={16} /> Saved articles
              </h3>
              <p>You get a notification when a saved article changes.</p>
            </div>
          </div>
          <div className="recent-list">
            {loading && !data && <Skeleton height={40} />}
            {data?.articles.length === 0 && (
              <EmptyState icon="bookmark" title="Nothing saved yet" description="Use “Save” on any article to keep it here." />
            )}
            {data?.articles.map((s) => (
              <ArticleRow key={s.article.id} article={s.article} meta={`saved ${timeAgo(s.saved_at)}`} />
            ))}
          </div>
        </section>

        <div className="dashboard-side">
          <section className="card panel">
            <div className="panel-header">
              <div>
                <h3>
                  <Icon name="star" size={16} /> Favourite collections
                </h3>
              </div>
            </div>
            {data?.collections.length === 0 && <p className="muted-text text-sm">Star a collection to pin it here.</p>}
            <ul className="bar-list">
              {data?.collections.map((c) => {
                const kind = COLLECTION_KINDS[c.kind] || COLLECTION_KINDS.CUSTOM;
                return (
                  <li key={c.id}>
                    <Link to={`/collections/${c.id}`}>
                      <div className="bar-row">
                        <span>
                          <Icon name={c.icon || kind.icon} size={13} /> {c.name}
                        </span>
                        <strong>{c.article_count}</strong>
                      </div>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </section>

          <section className="card panel">
            <div className="panel-header">
              <div>
                <h3>
                  <Icon name="clock" size={16} /> Recently viewed
                </h3>
              </div>
            </div>
            {data?.recent.length === 0 && <p className="muted-text text-sm">Articles you open will show up here.</p>}
            <ul className="bar-list">
              {data?.recent.map((r) => (
                <li key={r.article.id}>
                  <Link to={`/articles/${r.article.id}`}>
                    <div className="bar-row">
                      <span className="truncate">{r.article.title}</span>
                      <span className="muted-text text-xs">{timeAgo(r.viewed_at)}</span>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
