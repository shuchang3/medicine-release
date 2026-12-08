// Documentation-only renderer. Always writes editable Mermaid and SVG.
// Optional PNG export uses an already available sharp via --sharp-root PATH.
const fs = require('node:fs');
const path = require('node:path');
const diagrams = JSON.parse(fs.readFileSync(path.join(__dirname, 'diagrams.json'), 'utf8'));
const xml = value => String(value).replace(/[&<>"']/g, c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&apos;' }[c]));
const widthOf = (s, size) => [...s].reduce((n, c) => n + (c.charCodeAt(0) > 255 ? size : size * 0.57), 0);
function wrap(text, maxWidth, size = 17) {
  const lines = [];
  for (const original of text.split('\n')) {
    let line = '';
    for (const token of original.match(/[A-Za-z0-9_.]+|[^A-Za-z0-9_.]/gu) || []) {
      const pieces = widthOf(token, size) > maxWidth ? [...token] : [token];
      for (const piece of pieces) {
        if (line && widthOf(line + piece, size) > maxWidth) { lines.push(line.trimEnd()); line = ''; }
        line += line ? piece : piece.trimStart();
      }
    }
    lines.push(line);
  }
  return lines;
}
function text(x, y, lines, size = 17, anchor = 'middle', color = '#18354a') {
  return `<text x="${x}" y="${y}" font-size="${size}" text-anchor="${anchor}" fill="${color}">${lines.map((line, i) => `<tspan x="${x}" dy="${i ? size + 7 : 0}">${xml(line)}</tspan>`).join('')}</text>`;
}
function mermaid(d) {
  const lines = ['sequenceDiagram', '    autonumber'];
  for (const p of d.participants) lines.push(`    ${p.actor ? 'actor' : 'participant'} ${p.id} as ${p.name}`);
  for (const r of d.rows) {
    const label = (r.text || '').replace(/\n/g, '<br/>');
    if (r.kind === 'message') lines.push(`    ${r.from}${r.reply ? '-->>' : '->>'}${r.to}: ${label}`);
    else if (r.kind === 'note') lines.push(`    Note over ${d.participants[0].id},${d.participants.at(-1).id}: ${label}`);
    else lines.push(`    ${r.kind}${label ? ' ' + label : ''}`);
  }
  return lines.join('\n') + '\n';
}
function svg(d) {
  const xs = new Map(d.participants.map((p, i) => [p.id, 100 + i * 260]));
  const W = 100 + (d.participants.length - 1) * 260 + 250;
  let y = 155, number = 0;
  const layout = [], branches = [], stack = [];
  for (const r of d.rows) {
    if (r.kind === 'message') {
      if (!xs.has(r.from) || !xs.has(r.to)) throw new Error('Unknown participant');
      const span = Math.abs(xs.get(r.to) - xs.get(r.from));
      const labelWidth = span ? Math.min(450, Math.max(210, span - 28)) : 205;
      const lines = wrap(`${++number}. ${r.text}`, labelWidth);
      const height = Math.max(76, lines.length * 24 + 40);
      layout.push({ ...r, y, lines, labelWidth, height }); y += height;
    } else if (r.kind === 'note') {
      const lines = wrap(r.text, W - 145, 16);
      const height = lines.length * 23 + 30;
      layout.push({ ...r, y, lines, height }); y += height + 16;
    } else if (r.kind === 'alt' || r.kind === 'opt') {
      const group = { start: y, title: r.text, kind: r.kind, depth: stack.length };
      stack.push(group); y += 46;
    } else if (r.kind === 'else') {
      if (!stack.length) throw new Error('Unbalanced else');
      layout.push({ ...r, y }); y += 46;
    } else if (r.kind === 'end') {
      if (!stack.length) throw new Error('Unbalanced end');
      const group = stack.pop(); branches.push({ ...group, end: y }); y += 20;
    } else throw new Error('Unknown row type');
  }
  if (stack.length) throw new Error('Unclosed branch');
  const H = y + 85;
  const out = [`<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="title desc">`,
    `<title id="title">${xml(d.title)}</title><desc id="desc">${xml(d.description)}</desc>`,
    '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#24597b"/></marker></defs>',
    `<rect width="${W}" height="${H}" fill="#ffffff"/>`,
    '<g font-family="Microsoft YaHei, SimSun, Arial, sans-serif">',
    text(32, 38, [d.title], 25, 'start'), text(32, 69, wrap(d.description, W - 64, 15), 15, 'start', '#526b7b')];
  for (const g of branches) {
    out.push(`<rect x="24" y="${g.start}" width="${W - 48}" height="${g.end - g.start}" rx="5" fill="#f4f8fb" stroke="#92aec1"/>`,
      text(39, g.start + 28, [g.kind + ' / ' + g.title], 16, 'start'));
  }
  for (const p of d.participants) {
    const x = xs.get(p.id);
    out.push(`<line x1="${x}" y1="135" x2="${x}" y2="${H - 62}" stroke="#b5c6d1" stroke-dasharray="5 6"/>`,
      `<rect x="${x - 86}" y="94" width="172" height="42" rx="6" fill="#e7f1f9" stroke="#5d8aa8"/>`,
      text(x, 121, [p.name], 18));
  }
  for (const r of layout) {
    if (r.kind === 'message') {
      const a = xs.get(r.from), b = xs.get(r.to), self = a === b;
      const center = self ? a + 100 : (a + b) / 2;
      const ly = r.y + 20, ay = r.y + r.lines.length * 24 + 13;
      out.push(`<rect x="${center - r.labelWidth / 2 - 5}" y="${r.y}" width="${r.labelWidth + 10}" height="${r.lines.length * 24 + 4}" rx="4" fill="#ffffff"/>`, text(center, ly, r.lines));
      const dash = r.reply ? ' stroke-dasharray="7 5"' : '';
      out.push(self
        ? `<path d="M ${a} ${ay} h 145 v 16 h -145" fill="none" stroke="#24597b" stroke-width="1.8" marker-end="url(#arrow)"${dash}/>`
        : `<line x1="${a}" y1="${ay}" x2="${b}" y2="${ay}" stroke="#24597b" stroke-width="1.8" marker-end="url(#arrow)"${dash}/>`);
    } else if (r.kind === 'note') {
      out.push(`<rect x="50" y="${r.y}" width="${W - 100}" height="${r.height}" rx="6" fill="#fff7dc" stroke="#d4bc70"/>`,
        text(66, r.y + 25, r.lines, 16, 'start', '#665224'));
    } else if (r.kind === 'else') {
      out.push(`<line x1="24" y1="${r.y}" x2="${W - 24}" y2="${r.y}" stroke="#92aec1" stroke-dasharray="7 5"/>`,
        text(39, r.y + 28, ['else / ' + r.text], 16, 'start'));
    }
  }
  out.push(text(32, H - 24, ['实线：请求 / 操作   虚线：返回 / 通知   聊天后端合并事件入口、协议服务与模型适配层'], 14, 'start', '#526b7b'), '</g></svg>');
  return out.join('\n');
}
(async () => {
  let sharp;
  const position = process.argv.indexOf('--sharp-root');
  try { sharp = require(require.resolve('sharp', { paths: position >= 0 ? [process.argv[position + 1]] : [__dirname] })); }
  catch (_) { console.log('No existing sharp found: writing Mermaid and SVG only.'); }
  for (const d of diagrams) {
    fs.writeFileSync(path.join(__dirname, d.id + '.mmd'), mermaid(d));
    const source = svg(d);
    fs.writeFileSync(path.join(__dirname, d.id + '.svg'), source);
    if (sharp) await sharp(Buffer.from(source), { density: 120 }).png().toFile(path.join(__dirname, d.id + '.png'));
    console.log('Rendered:', d.id);
  }
})().catch(error => { console.error(error.message); process.exitCode = 1; });
