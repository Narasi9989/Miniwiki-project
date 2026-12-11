import { useNavigate } from 'react-router-dom';
import { formatDate, timeAgo } from '../utils/format';
import Avatar from './Avatar';
import Icon from './Icon';
import StatusBadge from './StatusBadge';

const COLUMNS = [
  { key: 'title', label: 'Title', sortable: true },
  { key: 'category', label: 'Category' },
  { key: 'status', label: 'Status', sortable: true },
  { key: 'author', label: 'Author' },
  { key: 'created_at', label: 'Created', sortable: true },
  { key: 'updated_at', label: 'Updated', sortable: true },
];

export default function ArticleTable({ articles, sortBy, sortOrder, onSort }) {
  const navigate = useNavigate();

  const handleSort = (key) => {
    if (!onSort) return;
    if (sortBy === key) onSort(key, sortOrder === 'asc' ? 'desc' : 'asc');
    else onSort(key, key === 'title' ? 'asc' : 'desc');
  };

  return (
    <div className="card table-card">
      <div className="table-scroll">
        <table className="table">
          <thead>
            <tr>
              {COLUMNS.map((col) => (
                <th
                  key={col.key}
                  className={col.sortable ? 'sortable' : ''}
                  onClick={col.sortable ? () => handleSort(col.key) : undefined}
                >
                  <span className="th-inner">
                    {col.label}
                    {col.sortable && sortBy === col.key && (
                      <Icon name="chevronDown" size={14} className={sortOrder === 'asc' ? 'flip' : ''} />
                    )}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {articles.map((a) => (
              <tr key={a.id} className="clickable-row" onClick={() => navigate(`/articles/${a.id}`)}>
                <td>
                  <div className="table-title">{a.title}</div>
                  {a.tags?.length > 0 && (
                    <div className="table-tags">
                      {a.tags.slice(0, 3).map((t) => (
                        <span key={t}>#{t}</span>
                      ))}
                    </div>
                  )}
                </td>
                <td>{a.category?.name || <span className="muted-text">Uncategorized</span>}</td>
                <td>
                  <StatusBadge status={a.status} />
                </td>
                <td>
                  <span className="table-author">
                    <Avatar name={a.author?.name} size={24} />
                    {a.author?.name}
                  </span>
                </td>
                <td className="nowrap">{formatDate(a.created_at)}</td>
                <td className="nowrap" title={formatDate(a.updated_at)}>
                  {timeAgo(a.updated_at)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
