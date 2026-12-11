import { ROLE_META } from '../utils/format';

export default function RoleBadge({ role }) {
  const meta = ROLE_META[role] || { label: role, tone: 'muted' };
  return <span className={`badge badge-${meta.tone} badge-soft`}>{role}</span>;
}
