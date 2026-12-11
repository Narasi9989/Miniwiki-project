import { getErrorMessage } from '../api/axiosClient';
import { articleService } from '../services/articleService';

export const IMPORT_ACCEPT = '.md,.markdown,.txt,text/markdown,text/plain';
const MAX_BYTES = 1024 * 1024;

/** Title from the first "# Heading" (else the file name); the rest is the body. */
export function parseMarkdownFile(name, text) {
  const lines = text.replace(/\r\n/g, '\n').split('\n');
  const headingIdx = lines.findIndex((l) => l.trim() !== '');
  const heading = headingIdx >= 0 ? lines[headingIdx].match(/^#\s+(.+)/) : null;
  const title = (heading ? heading[1] : name.replace(/\.(md|markdown|txt)$/i, '').replace(/[-_]+/g, ' ')).trim().slice(0, 200);
  const content = (heading ? lines.slice(headingIdx + 1) : lines).join('\n').trim();
  return { title, content };
}

/**
 * Create one DRAFT article per Markdown/text file (max 1 MB each).
 * `afterCreate(article)` runs for each created article (e.g. add it to a collection).
 * Returns { created: Article[], failed: string[] }.
 */
export async function importMarkdownFiles(fileList, afterCreate) {
  const created = [];
  const failed = [];
  for (const file of [...(fileList || [])]) {
    try {
      if (file.size > MAX_BYTES) throw new Error('larger than 1 MB');
      const { title, content } = parseMarkdownFile(file.name, await file.text());
      if (title.length < 3) throw new Error('needs a title of at least 3 characters');
      if (!content) throw new Error('is empty');
      const article = await articleService.create({ title, content, status: 'DRAFT', tags: [] });
      if (afterCreate) await afterCreate(article);
      created.push(article);
    } catch (err) {
      failed.push(`${file.name}: ${err.response ? getErrorMessage(err) : err.message}`);
    }
  }
  return { created, failed };
}
