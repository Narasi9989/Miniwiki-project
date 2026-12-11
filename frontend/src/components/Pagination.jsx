import Icon from './Icon';

function pageNumbers(current, total) {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  const pages = new Set([1, total, current, current - 1, current + 1]);
  const sorted = [...pages].filter((p) => p >= 1 && p <= total).sort((a, b) => a - b);
  const result = [];
  sorted.forEach((p, idx) => {
    if (idx > 0 && p - sorted[idx - 1] > 1) result.push('…');
    result.push(p);
  });
  return result;
}

export default function Pagination({ page, pages, total, size, onPageChange, onSizeChange, sizes = [6, 12, 24, 48] }) {
  if (!total) return null;
  const start = (page - 1) * size + 1;
  const end = Math.min(page * size, total);

  return (
    <div className="pagination">
      <div className="pagination-info">
        Showing <strong>{start}</strong>–<strong>{end}</strong> of <strong>{total}</strong>
        {onSizeChange && (
          <select
            className="select select-sm"
            value={size}
            onChange={(e) => onSizeChange(Number(e.target.value))}
            aria-label="Items per page"
          >
            {sizes.map((s) => (
              <option key={s} value={s}>
                {s} / page
              </option>
            ))}
          </select>
        )}
      </div>
      <div className="pagination-pages">
        <button className="page-btn" disabled={page <= 1} onClick={() => onPageChange(page - 1)} aria-label="Previous">
          <Icon name="chevronLeft" size={16} />
        </button>
        {pageNumbers(page, pages).map((p, i) =>
          p === '…' ? (
            <span key={`gap-${i}`} className="page-gap">
              …
            </span>
          ) : (
            <button key={p} className={`page-btn ${p === page ? 'active' : ''}`} onClick={() => onPageChange(p)}>
              {p}
            </button>
          ),
        )}
        <button className="page-btn" disabled={page >= pages} onClick={() => onPageChange(page + 1)} aria-label="Next">
          <Icon name="chevronRight" size={16} />
        </button>
      </div>
    </div>
  );
}
