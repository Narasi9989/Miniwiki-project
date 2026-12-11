export function formatDate(iso) {
  if (!iso) return '—';
  return new Date(iso).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

export function formatDateTime(iso) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

const UNITS = [
  ['year', 31536000],
  ['month', 2592000],
  ['week', 604800],
  ['day', 86400],
  ['hour', 3600],
  ['minute', 60],
];

export function timeAgo(iso) {
  if (!iso) return '';
  const seconds = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 45) return 'just now';
  const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' });
  for (const [unit, size] of UNITS) {
    if (Math.abs(seconds) >= size) return rtf.format(-Math.round(seconds / size), unit);
  }
  return rtf.format(-Math.round(seconds / 60), 'minute');
}

export function initials(name = '') {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0].toUpperCase())
      .join('') || '?'
  );
}

export function readingTime(text = '') {
  const words = text.trim().split(/\s+/).filter(Boolean).length;
  return Math.max(1, Math.round(words / 200));
}

export function pluralize(count, word, plural = `${word}s`) {
  return `${count} ${count === 1 ? word : plural}`;
}

export const STATUS_META = {
  DRAFT: { label: 'Draft', tone: 'warning', icon: 'edit' },
  IN_REVIEW: { label: 'In Review', tone: 'info', icon: 'clock' },
  PUBLISHED: { label: 'Published', tone: 'success', icon: 'check' },
  NEEDS_UPDATE: { label: 'Needs Update', tone: 'danger', icon: 'alert' },
  ARCHIVED: { label: 'Archived', tone: 'muted', icon: 'archive' },
};

export const ROLE_META = {
  ADMIN: { label: 'Administrator', tone: 'danger' },
  EDITOR: { label: 'Editor', tone: 'primary' },
  VIEWER: { label: 'Viewer', tone: 'info' },
};

const AVATAR_COLORS = ['#6366f1', '#0ea5e9', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899', '#14b8a6'];

export function colorFor(seed = '') {
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  return AVATAR_COLORS[hash % AVATAR_COLORS.length];
}

// Lifecycle states map to the app's status tones (always shown with a label, never color alone).
export const STATUS_COLOR = {
  PUBLISHED: 'var(--success)',
  IN_REVIEW: 'var(--info)',
  DRAFT: 'var(--warning)',
  NEEDS_UPDATE: 'var(--danger)',
  ARCHIVED: 'var(--muted)',
};

export const COLLECTION_KINDS = {
  PLAYBOOK: { label: 'Playbook', icon: 'code', color: '#6366f1' },
  ONBOARDING: { label: 'Onboarding', icon: 'users', color: '#10b981' },
  POLICY: { label: 'Policy', icon: 'shield', color: '#d97706' },
  RUNBOOK: { label: 'Runbook', icon: 'activity', color: '#ef4444' },
  CUSTOM: { label: 'Custom', icon: 'folder', color: '#64748b' },
};

export const NOTIFICATION_META = {
  REVIEW_REQUESTED: { icon: 'inbox', tone: 'info', label: 'Review requested' },
  REVIEW_APPROVED: { icon: 'check', tone: 'success', label: 'Approved' },
  REVIEW_CHANGES_REQUESTED: { icon: 'edit', tone: 'warning', label: 'Changes requested' },
  ARTICLE_UPDATED: { icon: 'refresh', tone: 'primary', label: 'Article updated' },
  MENTION: { icon: 'at', tone: 'primary', label: 'Mention' },
  COMMENT: { icon: 'message', tone: 'muted', label: 'Comment' },
  HEALTH_ALERT: { icon: 'heartPulse', tone: 'danger', label: 'Health alert' },
  OUTDATED_REPORT: { icon: 'flag', tone: 'warning', label: 'Outdated report' },
};

export const ACTIVITY_META = {
  'article.created': { icon: 'plus', tone: 'success' },
  'article.updated': { icon: 'edit', tone: 'primary' },
  'article.status_changed': { icon: 'refresh', tone: 'info' },
  'article.published': { icon: 'send', tone: 'success' },
  'article.deleted': { icon: 'trash', tone: 'danger' },
  'article.reported_outdated': { icon: 'flag', tone: 'warning' },
  'review.submitted': { icon: 'inbox', tone: 'info' },
  'review.requested': { icon: 'inbox', tone: 'info' },
  'review.approved': { icon: 'check', tone: 'success' },
  'review.changes_requested': { icon: 'edit', tone: 'warning' },
  'review.returned': { icon: 'arrowLeft', tone: 'warning' },
  'review.cancelled': { icon: 'x', tone: 'muted' },
  'comment.created': { icon: 'message', tone: 'muted' },
  'collection.created': { icon: 'layers', tone: 'primary' },
  'collection.article_added': { icon: 'layers', tone: 'primary' },
  'collection.updated': { icon: 'edit', tone: 'muted' },
  'health.scan': { icon: 'heartPulse', tone: 'info' },
  'settings.updated': { icon: 'settings', tone: 'muted' },
};
