import { STATUS_META } from '../utils/format';

export default function StatusBadge({ status }) {
  const meta = STATUS_META[status] || { label: status, tone: 'muted' };
  return (
    <span className={`badge badge-${meta.tone}`}>
      <span className="badge-dot" />
      {meta.label}
    </span>
  );
}
