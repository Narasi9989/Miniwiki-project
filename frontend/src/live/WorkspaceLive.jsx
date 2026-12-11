import { useEffect, useRef, useState } from 'react';
import { emitArticlesChanged, emitCollectionsChanged } from '../utils/events';
import { liveClient } from './liveClient';

const COPY = {
  connecting: null,
  reconnecting: 'Reconnecting to live updates…',
  offline: 'You’re offline. Changes from others will appear when you reconnect.',
  'signed-out': 'Live updates paused. Sign in again to resume.',
};

/**
 * App-wide live connection: turns "workspace.changed" messages into in-app refresh signals
 * (sidebar, home, collection, article lists and trash re-read their data), and shows the
 * connection state whenever it is not live. After a reconnect everything is refreshed once,
 * in case changes happened while disconnected.
 */
export default function WorkspaceLive() {
  const [status, setStatus] = useState(liveClient.status);
  const [backOnline, setBackOnline] = useState(false);
  const wasDown = useRef(false);

  useEffect(
    () =>
      liveClient.subscribeWorkspace((message) => {
        if (message.scope === 'collections') emitCollectionsChanged(message.id);
        else if (message.scope === 'articles') emitArticlesChanged(message.id);
      }),
    [],
  );

  useEffect(
    () =>
      liveClient.onStatus((next) => {
        setStatus(next);
        if (next === 'reconnecting' || next === 'offline') wasDown.current = true;
        if (next === 'live' && wasDown.current) {
          wasDown.current = false;
          emitCollectionsChanged();
          emitArticlesChanged();
          setBackOnline(true);
        }
      }),
    [],
  );

  useEffect(() => {
    if (!backOnline) return undefined;
    const t = setTimeout(() => setBackOnline(false), 2500);
    return () => clearTimeout(t);
  }, [backOnline]);

  const text = backOnline && status === 'live' ? 'Back online. Up to date.' : COPY[status];
  if (!text) return null;
  return (
    <div className={`ws-banner ws-banner-${backOnline && status === 'live' ? 'ok' : status}`} role="status" aria-live="polite">
      <span className="ws-banner-dot" aria-hidden="true" />
      {text}
    </div>
  );
}
