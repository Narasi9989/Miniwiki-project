import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { getErrorMessage } from '../api/axiosClient';
import Icon from '../components/Icon';
import { Spinner } from '../components/Loader';
import StatusBadge from '../components/StatusBadge';
import { BookmarkButton } from '../contexts/BookmarksContext';
import { useAuth } from '../hooks/useAuth';
import { articleService } from '../services/articleService';
import { bookmarkService } from '../services/workspaceServices';
import { debounce, onArticlesChanged } from '../utils/events';
import { timeAgo } from '../utils/format';
import { permissions } from '../utils/permissions';

const PAGE_SIZE = 20;

/**
 * Outline-style home: a quiet document list with three tabs, all backed by real API data.
 *   Recently viewed  -> GET /bookmarks/recent
 *   Recently updated -> GET /articles?sort_by=updated_at
 *   Created by me    -> GET /articles?author_id=<me>   (contributors only)
 */
export default function HomePage() {
  const { user } = useAuth();
  const canCreate = permissions.createArticle(user.role);
  const tabs = [
    { key: 'viewed', label: 'Recently viewed' },
    { key: 'updated', label: 'Recently updated' },
    ...(canCreate ? [{ key: 'mine', label: 'Created by me' }] : []),
  ];
  const [params, setParams] = useSearchParams();
  const tab = tabs.some((t) => t.key === params.get('tab')) ? params.get('tab') : 'viewed';
  const tabRefs = useRef({});

  const [state, setState] = useState({ items: [], page: 0, pages: 1, loading: true, error: null });

  const load = async (nextPage, replace, silent = false) => {
    setState((s) => ({ ...s, loading: !silent, error: null, ...(replace && !silent ? { items: [] } : {}) }));
    try {
      if (tab === 'viewed') {
        const recent = await bookmarkService.recent(30);
        setState({
          items: recent.map((r) => ({ article: r.article, at: r.viewed_at, verb: 'You viewed' })),
          page: 1,
          pages: 1,
          loading: false,
          error: null,
        });
        return;
      }
      const data = await articleService.list({
        page: nextPage,
        size: PAGE_SIZE,
        sort_by: 'updated_at',
        sort_order: 'desc',
        ...(tab === 'mine' ? { author_id: user.id } : {}),
      });
      const rows = data.items.map((a) => ({ article: a, at: a.updated_at, verb: 'Updated' }));
      setState((s) => ({
        items: replace ? rows : [...s.items, ...rows],
        page: data.page,
        pages: data.pages,
        loading: false,
        error: null,
      }));
    } catch (err) {
      setState((s) => ({ ...s, loading: false, error: getErrorMessage(err, 'Could not load documents.') }));
    }
  };

  useEffect(() => {
    load(1, true);
    // Live: refresh the list in place when articles change (here or in another session).
    const refresh = debounce(() => load(1, true, true), 400);
    const off = onArticlesChanged(refresh);
    return () => {
      refresh.cancel();
      off();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  const selectTab = (key) => setParams(key === 'viewed' ? {} : { tab: key }, { replace: true });
  const onTabKey = (e, index) => {
    const delta = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
    if (!delta) return;
    e.preventDefault();
    const next = tabs[(index + delta + tabs.length) % tabs.length];
    selectTab(next.key);
    tabRefs.current[next.key]?.focus();
  };

  return (
    <div className="page home-page">
      <header className="home-header">
        <h1>Home</h1>
        {canCreate && (
          <Link to="/articles/new" className="btn btn-primary btn-sm">
            <Icon name="plus" size={15} /> New doc
          </Link>
        )}
      </header>

      <div className="home-tabs" role="tablist" aria-label="Documents">
        {tabs.map((t, i) => (
          <button
            key={t.key}
            ref={(el) => (tabRefs.current[t.key] = el)}
            type="button"
            role="tab"
            id={`home-tab-${t.key}`}
            aria-selected={tab === t.key}
            aria-controls="home-panel"
            tabIndex={tab === t.key ? 0 : -1}
            className={`home-tab ${tab === t.key ? 'active' : ''}`}
            onClick={() => selectTab(t.key)}
            onKeyDown={(e) => onTabKey(e, i)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <section id="home-panel" role="tabpanel" aria-labelledby={`home-tab-${tab}`} aria-busy={state.loading}>
        {state.error && (
          <div className="alert alert-danger" role="alert">
            <Icon name="alert" size={16} /> {state.error}
            <button type="button" className="btn btn-secondary btn-sm ml-auto" onClick={() => load(1, true)}>
              Try again
            </button>
          </div>
        )}

        {state.loading && state.items.length === 0 && <DocSkeleton />}

        {!state.loading && !state.error && state.items.length === 0 && <HomeEmpty tab={tab} canCreate={canCreate} />}

        {state.items.length > 0 && (
          <ul className="doc-rows">
            {state.items.map(({ article, at, verb }) => (
              <li key={`${article.id}-${at}`} className="doc-row">
                <Icon name="doc" size={19} />
                <div className="doc-row-main">
                  <Link to={`/articles/${article.id}`} className="doc-row-title">
                    {article.title}
                  </Link>
                  <div className="doc-row-meta">
                    {verb === 'Updated' && article.author?.id === user.id ? 'You updated' : verb} {timeAgo(at)}
                    {article.category && <> · in {article.category.name}</>}
                    {verb !== 'You viewed' && article.author?.id !== user.id && <> · by {article.author.name}</>}
                  </div>
                </div>
                {article.status !== 'PUBLISHED' && <StatusBadge status={article.status} />}
                <span className="doc-row-actions">
                  <BookmarkButton articleId={article.id} compact />
                </span>
              </li>
            ))}
          </ul>
        )}

        {tab !== 'viewed' && state.page < state.pages && state.items.length > 0 && (
          <div className="home-more">
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => load(state.page + 1, false)} disabled={state.loading}>
              {state.loading ? <Spinner size={14} /> : null} Show more
            </button>
          </div>
        )}
      </section>
    </div>
  );
}

function DocSkeleton() {
  return (
    <ul className="doc-rows" aria-hidden="true">
      {Array.from({ length: 6 }, (_, i) => (
        <li key={i} className="doc-row">
          <span className="skeleton" style={{ width: 18, height: 18, borderRadius: 4 }} />
          <div className="doc-row-main">
            <span className="skeleton" style={{ width: `${40 + ((i * 13) % 35)}%`, height: 14 }} />
            <span className="skeleton" style={{ width: '28%', height: 11, marginTop: 8 }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function HomeEmpty({ tab, canCreate }) {
  const copy = {
    viewed: ['Nothing viewed yet', 'Pages you open will show up here, so you can get back to them quickly.'],
    updated: ['No documents yet', 'When pages are written or edited, the latest ones appear here.'],
    mine: ['You haven’t written anything yet', 'Pages you create appear here, including drafts.'],
  }[tab];
  return (
    <div className="home-empty">
      <Icon name="file" size={28} />
      <h2>{copy[0]}</h2>
      <p>{copy[1]}</p>
      {tab === 'viewed' ? (
        <Link to="/articles" className="btn btn-secondary btn-sm">
          Browse articles
        </Link>
      ) : (
        canCreate && (
          <Link to="/articles/new" className="btn btn-primary btn-sm">
            <Icon name="plus" size={15} /> New doc
          </Link>
        )
      )}
    </div>
  );
}
