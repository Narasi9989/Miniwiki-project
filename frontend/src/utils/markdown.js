/**
 * Tiny, dependency free and XSS-safe Markdown renderer.
 * All input is HTML-escaped first; only a whitelisted set of tags is produced.
 */

const escapeHtml = (value) =>
  value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

export const slugify = (text) =>
  text
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, '')
    .trim()
    .replace(/\s+/g, '-');

const safeUrl = (url) => (/^(https?:|mailto:|\/|#)/i.test(url.trim()) ? url.trim() : '#');

function renderInline(text) {
  let out = escapeHtml(text);
  const codeSpans = [];
  out = out.replace(/`([^`]+)`/g, (_, code) => {
    codeSpans.push(code);
    return `\u0000${codeSpans.length - 1}\u0000`;
  });
  out = out.replace(
    /\[([^\]]+)\]\(([^)\s]+)\)/g,
    (_, label, url) => `<a href="${safeUrl(url)}" target="_blank" rel="noopener noreferrer">${label}</a>`,
  );
  out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  out = out.replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?!\w)/g, '$1<em>$2</em>');
  out = out.replace(/(^|[^\w])_([^_\s][^_]*?)_(?!\w)/g, '$1<em>$2</em>');
  out = out.replace(/~~([^~]+)~~/g, '<del>$1</del>');
  out = out.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codeSpans[Number(i)]}</code>`);
  return out;
}

const RE = {
  fence: /^```/,
  heading: /^(#{1,6})\s+(.*)$/,
  hr: /^\s*(-{3,}|\*{3,}|_{3,})\s*$/,
  quote: /^>\s?/,
  ul: /^\s*[-*+]\s+/,
  ol: /^\s*\d+[.)]\s+/,
};

const isBlockStart = (line) =>
  RE.fence.test(line) || RE.heading.test(line) || RE.hr.test(line) || RE.quote.test(line) || RE.ul.test(line) || RE.ol.test(line);

export function renderMarkdown(source = '') {
  const lines = source.replace(/\r\n?/g, '\n').split('\n');
  const html = [];
  const headings = [];
  const usedIds = {};
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (RE.fence.test(line)) {
      const lang = line.slice(3).trim();
      const buffer = [];
      i += 1;
      while (i < lines.length && !RE.fence.test(lines[i])) {
        buffer.push(lines[i]);
        i += 1;
      }
      i += 1;
      const langAttr = lang ? ` data-lang="${escapeHtml(lang)}"` : '';
      html.push(`<pre class="md-pre"><code${langAttr}>${escapeHtml(buffer.join('\n'))}</code></pre>`);
      continue;
    }

    const heading = RE.heading.exec(line);
    if (heading) {
      const level = heading[1].length;
      const text = heading[2].replace(/#+\s*$/, '').trim();
      let id = slugify(text) || 'section';
      usedIds[id] = (usedIds[id] || 0) + 1;
      if (usedIds[id] > 1) id = `${id}-${usedIds[id]}`;
      headings.push({ id, text, level });
      html.push(`<h${level} id="${id}">${renderInline(text)}</h${level}>`);
      i += 1;
      continue;
    }

    if (RE.hr.test(line)) {
      html.push('<hr />');
      i += 1;
      continue;
    }

    if (RE.quote.test(line)) {
      const buffer = [];
      while (i < lines.length && RE.quote.test(lines[i])) {
        buffer.push(lines[i].replace(RE.quote, ''));
        i += 1;
      }
      html.push(`<blockquote>${renderInline(buffer.join(' '))}</blockquote>`);
      continue;
    }

    if (RE.ul.test(line) || RE.ol.test(line)) {
      const ordered = RE.ol.test(line);
      const pattern = ordered ? RE.ol : RE.ul;
      const items = [];
      while (i < lines.length && pattern.test(lines[i])) {
        items.push(`<li>${renderInline(lines[i].replace(pattern, ''))}</li>`);
        i += 1;
      }
      const tag = ordered ? 'ol' : 'ul';
      html.push(`<${tag}>${items.join('')}</${tag}>`);
      continue;
    }

    if (!line.trim()) {
      i += 1;
      continue;
    }

    const paragraph = [];
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i])) {
      paragraph.push(lines[i].trim());
      i += 1;
    }
    html.push(`<p>${renderInline(paragraph.join(' '))}</p>`);
  }

  return { html: html.join('\n'), headings };
}

/** Escape text and wrap occurrences of `term` in <mark>. */
export function highlight(text = '', term = '') {
  const safe = escapeHtml(text);
  const query = term.trim();
  if (!query) return safe;
  const pattern = new RegExp(`(${escapeHtml(query).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi');
  return safe.replace(pattern, '<mark>$1</mark>');
}

/** Escape text and wrap every occurrence of any of `terms` (word prefixes) in <mark>. */
export function highlightTerms(text = '', terms = []) {
  const safe = escapeHtml(text);
  const words = [...new Set(terms.map((t) => t.trim()).filter((t) => t.length > 1))];
  if (!words.length) return safe;
  const alt = words
    .sort((a, b) => b.length - a.length)
    .map((w) => escapeHtml(w).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    .join('|');
  return safe.replace(new RegExp(`\\b(${alt})`, 'gi'), '<mark>$1</mark>');
}
