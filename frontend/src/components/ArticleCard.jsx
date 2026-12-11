import { Link } from 'react-router-dom';
import { highlight } from '../utils/markdown';
import { timeAgo } from '../utils/format';
import Avatar from './Avatar';
import Icon from './Icon';
import RoleBadge from './RoleBadge';
import StatusBadge from './StatusBadge';

export default function ArticleCard({ article, term = '', index = 0 }) {
  return (
    <Link
      to={`/articles/${article.id}`}
      className="card article-card hoverable"
      style={{ animationDelay: `${Math.min(index, 12) * 40}ms` }}
    >
      <div className="article-card-top">
        <span className="article-card-category">
          <Icon name="folder" size={13} />
          {article.category?.name || 'Uncategorized'}
        </span>
        <StatusBadge status={article.status} />
      </div>
      <h3 className="article-card-title" dangerouslySetInnerHTML={{ __html: highlight(article.title, term) }} />
      <p className="article-card-excerpt" dangerouslySetInnerHTML={{ __html: highlight(article.excerpt, term) }} />
      {article.tags?.length > 0 && (
        <div className="tag-row">
          {article.tags.slice(0, 4).map((tag) => (
            <span className="chip chip-sm" key={tag}>
              #{tag}
            </span>
          ))}
          {article.tags.length > 4 && <span className="chip chip-sm chip-muted">+{article.tags.length - 4}</span>}
        </div>
      )}
      <div className="article-card-footer">
        <span className="article-card-author">
          <Avatar name={article.author?.name} size={24} />
          {article.author?.name}
          {article.author?.role && <RoleBadge role={article.author.role} />}
        </span>
        <span className="muted-text">
          <Icon name="clock" size={13} /> {timeAgo(article.updated_at)}
        </span>
      </div>
    </Link>
  );
}
