import Icon from './Icon';

const PREFIX = { added: '+', removed: '−', unchanged: ' ' };

export default function DiffViewer({ diff }) {
  if (!diff) return null;
  const { from_version: from, to_version: to } = diff;

  return (
    <div className="diff">
      <div className="diff-summary">
        <div className="diff-sides">
          <span className="diff-side removed">{from.label}</span>
          <Icon name="arrowRight" size={16} />
          <span className="diff-side added">{to.label}</span>
        </div>
        <div className="diff-stats">
          <span className="diff-stat added">+{diff.added}</span>
          <span className="diff-stat removed">−{diff.removed}</span>
          <span className="diff-stat">{diff.similarity}% similar</span>
        </div>
      </div>
      {diff.title_changed && (
        <div className="diff-title-change">
          <div>
            <span className="diff-label">Title</span>
          </div>
          <div className="diff-line removed">
            <span className="diff-prefix">−</span>
            {from.title}
          </div>
          <div className="diff-line added">
            <span className="diff-prefix">+</span>
            {to.title}
          </div>
        </div>
      )}
      <div className="diff-body">
        {diff.lines.length === 0 && <div className="diff-empty">Both versions have empty content.</div>}
        {diff.added === 0 && diff.removed === 0 && diff.lines.length > 0 && (
          <div className="diff-empty">Content is identical between these versions.</div>
        )}
        {diff.lines.map((line, i) => (
          <div key={i} className={`diff-line ${line.type}`}>
            <span className="diff-num">{line.old_line ?? ''}</span>
            <span className="diff-num">{line.new_line ?? ''}</span>
            <span className="diff-prefix">{PREFIX[line.type]}</span>
            <span className="diff-text">{line.text || ' '}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
