import Icon from './Icon';

export default function StatCard({ label, value, icon, tone = 'primary', hint, onClick, delay = 0 }) {
  const Tag = onClick ? 'button' : 'div';
  return (
    <Tag
      className={`card stat-card stat-${tone} ${onClick ? 'clickable' : ''}`}
      onClick={onClick}
      style={{ animationDelay: `${delay}ms` }}
    >
      <div className="stat-top">
        <span className="stat-label">{label}</span>
        <span className="stat-icon">
          <Icon name={icon} size={18} />
        </span>
      </div>
      <div className="stat-value">{value ?? '—'}</div>
      {hint && <div className="stat-hint">{hint}</div>}
    </Tag>
  );
}
