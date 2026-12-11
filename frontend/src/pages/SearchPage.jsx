import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import Avatar from '../components/Avatar';
import EmptyState from '../components/EmptyState';
import Icon from '../components/Icon';
import { Skeleton, Spinner } from '../components/Loader';
import Pagination from '../components/Pagination';
import StatusBadge from '../components/StatusBadge';
import { BookmarkButton } from '../contexts/BookmarksContext';
import { useAsync } from '../hooks/useAsync';
import { useAuth } from '../hooks/useAuth';
import { categoryService } from '../services/categoryService';
import { searchService } from '../services/workspaceServices';
import { timeAgo } from '../utils/format';
import { highlightTerms } from '../utils/markdown';
import { permissions } from '../utils/permissions';

const MODES = [
  { key: 'fulltext', label: 'Full-text', icon: 'search', hint: 'Ranked keyword search (BM25) across titles, content, tags and categories.' },
  { key: 'semantic', label: 'Semantic', icon: 'sparkles', hint: 'Finds articles by meaning, even when the words differ.' },
  { key: 'hybrid', label: 'Hybrid', icon: 'layers', hint: 'Blends keyword relevance with meaning.' },
];
const SORTS = [
  { key: 'relevance', label: 'Most relevant' },
  { key: 'updated_at', label: 'Recently updated' },
  { key: 'created_at', label: 'Newest' },
  { key: 'title', label: 'Title A–Z' },
];
const RECENCY = [
  { key: '', label: 'Any time' },
  { key: '7', label: 'Past week' },
  { key: '30', label: 'Past month' },
  { key: '365', label: 'Past year' },
];

function readQuery(params) {
  return {
    // `keyword` is what the top bar and older links use; `q` is the canonical name.
    q: params.get('q') ?? params.get('keyword') ?? '',
    mode: params.get('mode') || 'fulltext',
    tags: params.getAll('tags').concat(params.get('tag') ? [params.get('tag')] : []),
    category_id: params.get('category_id') || '',
    status: params.get('status') || '',
    author_id: params.get('author_id') || '',
    updated_within_days: params.get('updated_within_days') || '',
    sort: params.get('sort') || 'relevance',
    page: Number(params.get('page')) || 1,
    size: Number(params.get('size')) || 10,
  };
}

function Facet({ title, items, active, onPick, multi }) {
  if (!items?.length) return null;
  return (
    <div className="facet">
      <h5>{title}</h5>
      {items.map((f) => {
        const on = multi ? active.includes(f.value) : active === f.value;
        return (
          <button key={f.value} className={`facet-option ${on ? 'active' : ''}`} onClick={() => onPick(f.value, on)} aria-pressed={on}>
            <span>
              {multi ? '#' : ''}
              {f.label}
            </span>
            <span className="count-pill">{f.count}</span>
          </button>
        );
      })}
    </div>
  );
}

export default function SearchPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const query = readQuery(params);
  const [text, setText] = useState(query.q);
  const canFilterStatus = permissions.seeAllStatuses(user.role);

  const { data: categories } = useAsync(() => categoryService.list(), []);
  const { data: suggestions } = useAsync(() => searchService.suggestions(''), []);
  const { data, loading, error } = useAsync(() => {
    const { q, tags, category_id, status, author_id, updated_within_days } = query;
    const browsing = q || tags.length || category_id || status || author_id || updated_within_days;
    if (!browsing) return Promise.resolve(null);
    return searchService.search({ ...query, tags: tags.length ? tags : undefined });
  }, [params.toString()]);

  useEffect(() => setText(query.q), [query.q]);

  const update = (patch, { resetPage = true } = {}) => {
    const next = { ...query, ...patch };
    if (resetPage && !('page' in patch)) next.page = 1;
    const sp = new URLSearchParams();
    if (next.q) sp.set('q', next.q);
    if (next.mode !== 'fulltext') sp.set('mode', next.mode);
    next.tags.forEach((t) => sp.append('tags', t));
    ['category_id', 'status', 'author_id', 'updated_within_days'].forEach((k) => next[k] && sp.set(k, next[k]));
    if (next.sort !== 'relevance') sp.set('sort', next.sort);
    if (next.page > 1) sp.set('page', String(next.page));
    if (next.size !== 10) sp.set('size', String(next.size));
    setParams(sp);
  };

  const onSubmit = (e) => {
    e.preventDefault();
    update({ q: text.trim() });
  };

  const toggleTag = (tag, on) => update({ tags: on ? query.tags.filter((t) => t !== tag) : [...query.tags, tag] });
  const pick = (key) => (value, on) => update({ [key]: on ? '' : value });
  const filtersActive = query.tags.length || query.category_id || query.status || query.author_id || query.updated_within_days;
  const terms = data?.items.flatMap((h) => h.matched_terms) ?? [];
  const highlightWith = [...new Set([...terms, ...query.q.split(/\s+/)])];
  const modeMeta = MODES.find((m) => m.key === query.mode) || MODES[0];

  return (
    <div className="page">
      <section className="search-hero card">
        <div className="eyebrow">Advanced search</div>
        <h1>What are you looking for?</h1>
        <p>{modeMeta.hint}</p>
        <form onSubmit={onSubmit} className="search-form">
          <div className="search-main">
            <Icon name="search" size={20} />
            <input
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="e.g. rotate database credentials, vpn, onboarding…"
              aria-label="Search the wiki"
              autoFocus
            />
            <button type="submit" className="btn btn-primary">
              Search
            </button>
          </div>
        </form>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <div className="segmented" role="radiogroup" aria-label="Search mode">
            {MODES.map((m) => (
              <button
                key={m.key}
                role="radio"
                aria-checked={query.mode === m.key}
                className={query.mode === m.key ? 'active' : ''}
                onClick={() => update({ mode: m.key })}
                title={m.hint}
              >
                <Icon name={m.icon} size={13} /> {m.label}
              </button>
            ))}
          </div>
          {suggestions?.length > 0 && (
            <div className="popular-tags m-0">
              <span>Popular:</span>
              {suggestions.slice(0, 6).map((s) => (
                <button key={s.query} className="chip" onClick={() => update({ q: s.query })}>
                  {s.query}
                </button>
              ))}
            </div>
          )}
        </div>
      </section>

      {!data && !loading && !error && (
        <div className="search-categories">
          <h3>Browse by category</h3>
          <div className="category-chips">
            {categories?.map((c) => (
              <button key={c.id} className="card category-chip hoverable" onClick={() => update({ category_id: String(c.id) })}>
                <span className="category-chip-icon">
                  <Icon name="folder" size={18} />
                </span>
                <span>
                  <strong>{c.name}</strong>
                  <small>{c.article_count} articles</small>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {(data || loading || error) && (
        <div className="search-layout mt-4">
          <aside className="card panel">
            <div className="panel-header">
              <div>
                <h3>
                  <Icon name="filter" size={14} /> Refine
                </h3>
              </div>
              {filtersActive ? (
                <button
                  className="link-btn"
                  onClick={() => update({ tags: [], category_id: '', status: '', author_id: '', updated_within_days: '' })}
                >
                  Clear
                </button>
              ) : null}
            </div>
            <div className="facet">
              <h5>Updated</h5>
              <select
                className="select select-sm w-full"
                value={query.updated_within_days}
                onChange={(e) => update({ updated_within_days: e.target.value })}
                aria-label="Updated within"
              >
                {RECENCY.map((r) => (
                  <option key={r.key} value={r.key}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>
            <Facet title="Category" items={data?.facets.categories} active={query.category_id} onPick={pick('category_id')} />
            <Facet title="Tags" items={data?.facets.tags} active={query.tags} onPick={toggleTag} multi />
            {canFilterStatus && <Facet title="Status" items={data?.facets.statuses} active={query.status} onPick={pick('status')} />}
            <Facet title="Author" items={data?.facets.authors} active={query.author_id} onPick={pick('author_id')} />
          </aside>

          <section>
            <div className="results-header">
              <div className="flex flex-wrap items-center gap-2">
                {data ? (
                  <>
                    <span>
                      <strong>{data.total}</strong> result{data.total === 1 ? '' : 's'}
                      {data.query && (
                        <>
                          {' '}
                          for “<strong>{data.query}</strong>”
                        </>
                      )}
                    </span>
                    <span className="muted-text text-xs">
                      {data.took_ms} ms · {data.mode_used.replace('-', ' ')}
                    </span>
                  </>
                ) : (
                  'Searching…'
                )}
                {loading && data && <Spinner size={14} />}
              </div>
              <div className="flex items-center gap-2">
                <select className="select select-sm" value={query.sort} onChange={(e) => update({ sort: e.target.value })} aria-label="Sort by">
                  {SORTS.map((s) => (
                    <option key={s.key} value={s.key}>
                      {s.label}
                    </option>
                  ))}
                </select>
                <button className="link-btn" onClick={() => setParams(new URLSearchParams())}>
                  Clear search
                </button>
              </div>
            </div>

            {data?.note && (
              <div className="alert alert-muted mb-3">
                <Icon name="info" size={15} /> {data.note}
              </div>
            )}
            {error && <EmptyState icon="alert" title="Search failed" description={getErrorMessage(error)} />}

            <div className="card overflow-hidden">
              {loading &&
                !data &&
                Array.from({ length: 4 }).map((_, i) => (
                  <div className="search-hit" key={i}>
                    <Skeleton width="50%" height={18} />
                    <Skeleton height={12} style={{ marginTop: 12 }} />
                  </div>
                ))}
              {data?.items.length === 0 && (
                <EmptyState
                  icon="search"
                  title="No results"
                  description={
                    query.mode === 'fulltext'
                      ? 'Try different words, remove filters, or switch to Semantic search.'
                      : 'Try different words or remove some filters.'
                  }
                  action={
                    <Link className="btn btn-secondary" to="/ask">
                      <Icon name="sparkles" size={15} /> Ask the AI Assistant
                    </Link>
                  }
                />
              )}
              {data?.items.map(({ article: a, snippet, score }) => (
                <div className="search-hit" key={a.id}>
                  <div className="result-top">
                    <span className="result-path">
                      <Icon name="folder" size={13} /> {a.category?.name || 'Uncategorized'}
                    </span>
                    <span className="flex items-center gap-2">
                      {query.sort === 'relevance' && data.query && (
                        <span className="score-bar" title={`Relevance ${Math.round(score * 100)}%`} aria-label={`Relevance ${Math.round(score * 100)}%`}>
                          <span style={{ width: `${Math.max(6, Math.min(100, score * 100))}%` }} />
                        </span>
                      )}
                      <StatusBadge status={a.status} />
                      <BookmarkButton articleId={a.id} compact />
                    </span>
                  </div>
                  <Link
                    to={`/articles/${a.id}`}
                    className="search-hit-title"
                    dangerouslySetInnerHTML={{ __html: highlightTerms(a.title, highlightWith) }}
                  />
                  <p className="search-hit-snippet" dangerouslySetInnerHTML={{ __html: highlightTerms(snippet || a.excerpt, highlightWith) }} />
                  <div className="result-meta">
                    <span className="table-author">
                      <Avatar name={a.author.name} size={20} /> {a.author.name}
                    </span>
                    <span className="muted-text">Updated {timeAgo(a.updated_at)}</span>
                    <span className="result-tags">
                      {a.tags.slice(0, 5).map((t) => (
                        <button
                          key={t}
                          className={`chip chip-sm ${query.tags.includes(t) ? 'chip-active' : ''}`}
                          onClick={() => toggleTag(t, query.tags.includes(t))}
                        >
                          #{t}
                        </button>
                      ))}
                    </span>
                  </div>
                </div>
              ))}
            </div>

            {data && data.pages > 1 && (
              <Pagination
                page={data.page}
                pages={data.pages}
                total={data.total}
                size={data.size}
                sizes={[10, 20, 50]}
                onPageChange={(p) => update({ page: p }, { resetPage: false })}
                onSizeChange={(s) => update({ size: s })}
              />
            )}
          </section>
        </div>
      )}
    </div>
  );
}
