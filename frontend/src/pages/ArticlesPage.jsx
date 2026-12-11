import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import ArticleCard from '../components/ArticleCard';
import ArticleTable from '../components/ArticleTable';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { CardSkeleton, Spinner } from '../components/Loader';
import PageHeader from '../components/PageHeader';
import Pagination from '../components/Pagination';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { debounce, onArticlesChanged } from '../utils/events';
import { useDebounce } from '../hooks/useDebounce';
import { articleService } from '../services/articleService';
import { categoryService } from '../services/categoryService';
import { STATUS_META } from '../utils/format';
import { ARTICLE_STATUSES, permissions } from '../utils/permissions';

const SORT_OPTIONS = [
  { value: 'updated_at:desc', label: 'Recently updated' },
  { value: 'updated_at:asc', label: 'Least recently updated' },
  { value: 'created_at:desc', label: 'Newest first' },
  { value: 'created_at:asc', label: 'Oldest first' },
  { value: 'title:asc', label: 'Title A → Z' },
  { value: 'title:desc', label: 'Title Z → A' },
];

const VIEW_KEY = 'miniwiki.articles.view';

export default function ArticlesPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [view, setView] = useState(() => localStorage.getItem(VIEW_KEY) || 'grid');
  const [searchInput, setSearchInput] = useState(params.get('q') || '');
  const debouncedSearch = useDebounce(searchInput, 400);

  const page = Number(params.get('page')) || 1;
  const size = Number(params.get('size')) || 12;
  const categoryId = params.get('category_id') || '';
  const status = params.get('status') || '';
  const sortBy = params.get('sort_by') || 'updated_at';
  const sortOrder = params.get('sort_order') || 'desc';
  const q = params.get('q') || '';
  const authorId = params.get('author_id') || '';
  const canFilterStatus = permissions.seeAllStatuses(user.role);

  const { data: categories } = useAsync(() => categoryService.list(), []);
  const { data, loading, error, reload } = useAsync(
    () =>
      articleService.list({
        page,
        size,
        category_id: categoryId,
        status: canFilterStatus ? status : '',
        sort_by: sortBy,
        sort_order: sortOrder,
        q,
        author_id: authorId,
      }),
    [page, size, categoryId, status, sortBy, sortOrder, q, authorId],
  );
  // Live: someone created, edited or deleted an article - re-read this page of results.
  useEffect(() => {
    const refresh = debounce(reload, 400);
    const off = onArticlesChanged(refresh);
    return () => {
      refresh.cancel();
      off();
    };
  }, [reload]);

  const setParam = (updates, resetPage = true) => {
    const next = new URLSearchParams(params);
    Object.entries(updates).forEach(([k, v]) => (v ? next.set(k, String(v)) : next.delete(k)));
    if (resetPage) next.delete('page');
    setParams(next, { replace: true });
  };

  useEffect(() => {
    if (debouncedSearch.trim() !== q) setParam({ q: debouncedSearch.trim() });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedSearch]);

  useEffect(() => localStorage.setItem(VIEW_KEY, view), [view]);

  const activeFilters = [
    categoryId && {
      key: 'category_id',
      label: categories?.find((c) => String(c.id) === categoryId)?.name || `Category #${categoryId}`,
    },
    canFilterStatus && status && { key: 'status', label: STATUS_META[status]?.label },
    q && { key: 'q', label: `“${q}”` },
    authorId && { key: 'author_id', label: String(user.id) === authorId ? 'Created by me' : `Author #${authorId}` },
  ].filter(Boolean);

  const clearAll = () => {
    setSearchInput('');
    setParams(new URLSearchParams(), { replace: true });
  };

  return (
    <div className="page">
      <PageHeader
        eyebrow="Knowledge base"
        title="Articles"
        subtitle={data ? `${data.total} article${data.total === 1 ? '' : 's'} found` : 'Browse all knowledge articles'}
        actions={
          permissions.createArticle(user.role) && (
            <Link to="/articles/new" className="btn btn-primary">
              <Icon name="plus" size={16} /> New article
            </Link>
          )
        }
      />

      <div className="card toolbar">
        <div className="toolbar-search">
          <Icon name="search" size={17} />
          <input
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Filter by keyword, tag or category…"
            aria-label="Filter articles"
          />
          {loading && data && <Spinner size={14} />}
        </div>
        <div className="toolbar-filters">
          <select className="select" value={categoryId} onChange={(e) => setParam({ category_id: e.target.value })} aria-label="Category">
            <option value="">All categories</option>
            {categories?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.article_count})
              </option>
            ))}
          </select>
          {canFilterStatus && (
            <select className="select" value={status} onChange={(e) => setParam({ status: e.target.value })} aria-label="Status">
              <option value="">All statuses</option>
              {ARTICLE_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {STATUS_META[s].label}
                </option>
              ))}
            </select>
          )}
          <select
            className="select"
            value={`${sortBy}:${sortOrder}`}
            onChange={(e) => {
              const [by, order] = e.target.value.split(':');
              setParam({ sort_by: by, sort_order: order });
            }}
            aria-label="Sort"
          >
            {SORT_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
            {!SORT_OPTIONS.some((o) => o.value === `${sortBy}:${sortOrder}`) && (
              <option value={`${sortBy}:${sortOrder}`}>
                {sortBy} ({sortOrder})
              </option>
            )}
          </select>
          <div className="view-toggle" role="group" aria-label="View mode">
            <button className={view === 'grid' ? 'active' : ''} onClick={() => setView('grid')} title="Grid view">
              <Icon name="grid" size={16} />
            </button>
            <button className={view === 'table' ? 'active' : ''} onClick={() => setView('table')} title="Table view">
              <Icon name="list" size={16} />
            </button>
          </div>
        </div>
      </div>

      {activeFilters.length > 0 && (
        <div className="active-filters">
          <Icon name="filter" size={14} />
          {activeFilters.map((f) => (
            <span className="chip" key={f.key}>
              {f.label}
              <button
                onClick={() => {
                  if (f.key === 'q') setSearchInput('');
                  setParam({ [f.key]: '' });
                }}
                aria-label="Remove filter"
              >
                <Icon name="x" size={12} />
              </button>
            </span>
          ))}
          <button className="link-btn" onClick={clearAll}>
            Clear all
          </button>
        </div>
      )}

      {error && (
        <EmptyState
          icon="alert"
          title="Couldn't load articles"
          description={getErrorMessage(error)}
          action={
            <button className="btn btn-primary" onClick={reload}>
              Retry
            </button>
          }
        />
      )}

      {!error && loading && !data && (
        <div className="article-grid">
          <CardSkeleton count={6} />
        </div>
      )}

      {!error && data && data.items.length === 0 && (
        <EmptyState
          icon="search"
          title="No articles match your filters"
          description="Try adjusting the filters or search with different keywords."
          action={
            activeFilters.length > 0 && (
              <button className="btn btn-secondary" onClick={clearAll}>
                Clear filters
              </button>
            )
          }
        />
      )}

      {!error && data && data.items.length > 0 && (
        <div className={loading ? 'is-refreshing' : ''}>
          {view === 'grid' ? (
            <div className="article-grid">
              {data.items.map((a, i) => (
                <ArticleCard key={a.id} article={a} term={q} index={i} />
              ))}
            </div>
          ) : (
            <ArticleTable
              articles={data.items}
              sortBy={sortBy}
              sortOrder={sortOrder}
              onSort={(by, order) => setParam({ sort_by: by, sort_order: order })}
            />
          )}
          <Pagination
            page={data.page}
            pages={data.pages}
            total={data.total}
            size={data.size}
            onPageChange={(p) => setParam({ page: p }, false)}
            onSizeChange={(s) => setParam({ size: s })}
          />
        </div>
      )}
    </div>
  );
}
