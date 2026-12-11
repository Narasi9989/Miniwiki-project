// Tiny in-app signal so views that cache collection data (the sidebar tree) refresh after a change
// made elsewhere (add/remove article, rename, create, delete). No new dependency needed.
const COLLECTIONS_CHANGED = 'miniwiki:collections-changed';

export function emitCollectionsChanged(collectionId) {
  window.dispatchEvent(new CustomEvent(COLLECTIONS_CHANGED, { detail: { collectionId } }));
}

export function onCollectionsChanged(handler) {
  const listener = (e) => handler(e.detail?.collectionId);
  window.addEventListener(COLLECTIONS_CHANGED, listener);
  return () => window.removeEventListener(COLLECTIONS_CHANGED, listener);
}

// Article changes (create/update/delete/restore), from this tab or - via the live connection - from
// other people. Lists that show articles re-read them from the API when this fires.
const ARTICLES_CHANGED = 'miniwiki:articles-changed';

export function emitArticlesChanged(articleId) {
  window.dispatchEvent(new CustomEvent(ARTICLES_CHANGED, { detail: { articleId } }));
}

export function onArticlesChanged(handler) {
  const listener = (e) => handler(e.detail?.articleId);
  window.addEventListener(ARTICLES_CHANGED, listener);
  return () => window.removeEventListener(ARTICLES_CHANGED, listener);
}

/** Run `fn` once after a burst of calls (several live events often arrive together). */
export function debounce(fn, ms = 300) {
  let timer;
  const run = (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
  run.cancel = () => clearTimeout(timer);
  return run;
}
