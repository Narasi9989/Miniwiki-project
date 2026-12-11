import { useMemo } from 'react';
import { renderMarkdown } from '../utils/markdown';

export default function MarkdownRenderer({ content, className = '' }) {
  const { html } = useMemo(() => renderMarkdown(content || ''), [content]);
  // Safe: renderMarkdown escapes all user supplied HTML before formatting.
  return <div className={`markdown ${className}`} dangerouslySetInnerHTML={{ __html: html }} />;
}
