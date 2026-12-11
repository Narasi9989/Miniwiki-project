import { useEffect, useRef, useState } from 'react';
import { liveClient } from './liveClient';

/**
 * Watch an article for live changes.
 * Returns { status, presence }; every non-presence event goes to `onEvent`
 * ("watching", "article.updated", "article.deleted", "article.unavailable", "error").
 */
export function useLiveArticle(articleId, mode, onEvent) {
  const [status, setStatus] = useState(liveClient.status);
  const [presence, setPresence] = useState([]);
  const handlerRef = useRef(onEvent);
  handlerRef.current = onEvent;

  useEffect(() => liveClient.onStatus(setStatus), []);

  useEffect(() => {
    if (!articleId) return undefined;
    setPresence([]);
    return liveClient.subscribe(articleId, mode, (message) => {
      if (message.type === 'presence') setPresence(message.users || []);
      else handlerRef.current?.(message);
    });
  }, [articleId, mode]);

  // Presence is stale while disconnected; hide it rather than show people who may have left.
  return { status, presence: status === 'live' ? presence : [] };
}
