import { marked } from 'marked';

const escape = value => String(value).replace(/[&<>"']/g, char =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));

// Render generated Markdown while keeping raw HTML and executable URLs inert.
export function formatChatMessage(content) {
  const source = typeof content === 'string' ? content : '';
  const renderer = new marked.Renderer();
  renderer.html = html => escape(html);
  renderer.image = (href, title, alt) => escape(alt || '图片');
  renderer.link = (href, title, label) => {
    try {
      if (!/^https?:\/\//i.test(href)) return label;
      const url = new URL(href);
      if (!['https:', 'http:'].includes(url.protocol)) return label;
      return `<a href="${escape(url.href)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
    } catch (_) { return label; }
  };
  try {
    return marked.parse(source, { renderer, breaks: true, gfm: true, headerIds: false, mangle: false });
  } catch (_) { return escape(source).replace(/\n/g, '<br>'); }
}
