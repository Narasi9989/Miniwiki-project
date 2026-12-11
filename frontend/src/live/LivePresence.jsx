import Avatar from '../components/Avatar';

const STATUS_TEXT = {
  live: 'Live',
  connecting: 'Connecting…',
  reconnecting: 'Reconnecting…',
  offline: 'Offline: live updates paused',
  'signed-out': 'Live updates paused',
  idle: '',
};

/** Connection state plus avatars of the other people on this page (and whether they're editing). */
export default function LivePresence({ status, presence, currentUserId }) {
  const others = presence.filter((p) => p.id !== currentUserId);
  const editing = others.filter((p) => p.mode === 'editing');
  const label = STATUS_TEXT[status] ?? '';
  const summary = others.length
    ? `${others.map((p) => `${p.name}${p.mode === 'editing' ? ' (editing)' : ''}`).join(', ')} ${
        others.length === 1 ? 'is' : 'are'
      } also here`
    : '';

  return (
    <div className="live-presence" aria-live="polite">
      {others.length > 0 && (
        <span className="live-avatars" title={summary} aria-label={summary}>
          {others.slice(0, 4).map((p) => (
            <span key={p.id} className={`live-avatar ${p.mode === 'editing' ? 'is-editing' : ''}`}>
              <Avatar name={p.name} size={24} />
            </span>
          ))}
          {others.length > 4 && <span className="live-more">+{others.length - 4}</span>}
        </span>
      )}
      {editing.length > 0 && (
        <span className="live-editing">
          {editing.length === 1 ? `${editing[0].name} is editing` : `${editing.length} people editing`}
        </span>
      )}
      {label && (
        <span className={`live-status live-status-${status}`}>
          <span className="live-dot" aria-hidden="true" />
          {label}
        </span>
      )}
    </div>
  );
}
