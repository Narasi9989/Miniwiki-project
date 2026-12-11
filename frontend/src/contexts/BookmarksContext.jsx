import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { getErrorMessage } from '../api/axiosClient';
import { useToast } from '../hooks/useToast';
import { bookmarkService } from '../services/workspaceServices';

const BookmarksContext = createContext(null);

/** Keeps the ids of saved articles / favourite collections so any card can show its bookmark state. */
export function BookmarksProvider({ children }) {
  const toast = useToast();
  const [articles, setArticles] = useState(() => new Set());
  const [collections, setCollections] = useState(() => new Set());
  // Bumped after every successful change so lists (e.g. the sidebar's Starred section) can refetch.
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    bookmarkService
      .ids()
      .then((ids) => {
        setArticles(new Set(ids.article_ids));
        setCollections(new Set(ids.collection_ids));
      })
      .catch(() => {});
  }, []);

  const toggle = useCallback(
    async (kind, id) => {
      const [set, setSet, add, remove, label] =
        kind === 'article'
          ? [articles, setArticles, bookmarkService.save, bookmarkService.unsave, 'Article']
          : [collections, setCollections, bookmarkService.favorite, bookmarkService.unfavorite, 'Collection'];
      const had = set.has(id);
      const next = new Set(set);
      if (had) next.delete(id);
      else next.add(id);
      setSet(next); // optimistic
      try {
        await (had ? remove(id) : add(id));
        setRevision((r) => r + 1);
        toast.success(had ? `${label} removed from saved` : `${label} saved`);
      } catch (err) {
        setSet(set);
        toast.error(getErrorMessage(err));
      }
    },
    [articles, collections, toast],
  );

  const value = useMemo(
    () => ({
      isSaved: (id) => articles.has(id),
      isFavorite: (id) => collections.has(id),
      toggleArticle: (id) => toggle('article', id),
      toggleCollection: (id) => toggle('collection', id),
      savedCount: articles.size,
      favoriteCount: collections.size,
      revision,
    }),
    [articles, collections, toggle, revision],
  );
  return <BookmarksContext.Provider value={value}>{children}</BookmarksContext.Provider>;
}

export function useBookmarks() {
  const ctx = useContext(BookmarksContext);
  if (!ctx) throw new Error('useBookmarks must be used within BookmarksProvider');
  return ctx;
}

export function BookmarkButton({ articleId, collectionId, compact = false }) {
  const bookmarks = useBookmarks();
  const isCollection = collectionId !== undefined;
  const active = isCollection ? bookmarks.isFavorite(collectionId) : bookmarks.isSaved(articleId);
  const onClick = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (isCollection) bookmarks.toggleCollection(collectionId);
    else bookmarks.toggleArticle(articleId);
  };
  const label = isCollection ? (active ? 'Unfavourite' : 'Favourite') : active ? 'Saved' : 'Save';
  const icon = isCollection ? 'star' : 'bookmark';
  if (compact) {
    return (
      <button
        type="button"
        className="icon-btn icon-btn-sm"
        onClick={onClick}
        aria-pressed={active}
        title={label}
        aria-label={label}
        style={active ? { color: 'var(--warning)' } : undefined}
      >
        <svg width="15" height="15" viewBox="0 0 24 24" fill={active ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          {icon === 'star' ? (
            <path d="m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z" />
          ) : (
            <path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z" />
          )}
        </svg>
      </button>
    );
  }
  return (
    <button type="button" className={`btn btn-block ${active ? 'btn-warning' : 'btn-secondary'}`} onClick={onClick} aria-pressed={active}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill={active ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z" />
      </svg>
      {label}
    </button>
  );
}
