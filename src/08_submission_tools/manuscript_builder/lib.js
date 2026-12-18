// Shared helpers for building the manuscript and supplementary documents.
const fs = require('fs');
const D = require('docx');
const { Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType, BorderStyle, AlignmentType,
  HeadingLevel, ShadingType, TabStopType, VerticalAlign } = D;

const FONT = 'Times New Roman';
const TEXT_W = 9026; // A4 with 1-inch margins, DXA

function makeCiter() {
  const order = [];
  const num = k => { let i = order.indexOf(k); if (i < 0) { order.push(k); i = order.length - 1; } return i + 1; };
  function cite(keys) {
    const ns = [...new Set(keys.map(num))].sort((a, b) => a - b);
    const parts = []; let s = ns[0], p = ns[0];
    for (let i = 1; i <= ns.length; i++) {
      if (ns[i] === p + 1) { p = ns[i]; continue; }
      parts.push(s === p ? `${s}` : (p === s + 1 ? `${s},${p}` : `${s}–${p}`));
      s = p = ns[i];
    }
    return `[${parts.join(',')}]`;
  }
  return { cite, order };
}

// Inline markup: [[k1,k2]] citation, *italic*, **bold**, _{sub}, ^{sup}, {{hl:text}} highlighted placeholder
function runs(text, citer, base = {}) {
  const out = [];
  const re = /(\[\[[^\]]+\]\]|\*\*[^*]+\*\*|\*[^*]+\*|_\{[^}]*\}|\^\{[^}]*\}|\{\{hl:[^}]*\}\})/g;
  let last = 0, m;
  const push = (t, o = {}) => { if (t) out.push(new TextRun({ text: t, font: FONT, ...base, ...o })); };
  while ((m = re.exec(text))) {
    push(text.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith('[[')) push(citer.cite(tok.slice(2, -2).split(',').map(s => s.trim())));
    else if (tok.startsWith('**')) push(tok.slice(2, -2), { bold: true });
    else if (tok.startsWith('*')) push(tok.slice(1, -1), { italics: true });
    else if (tok.startsWith('_{')) push(tok.slice(2, -1), { subScript: true });
    else if (tok.startsWith('^{')) push(tok.slice(2, -1), { superScript: true });
    else if (tok.startsWith('{{hl:')) push(tok.slice(5, -2), { highlight: 'yellow' });
    last = m.index + tok.length;
  }
  push(text.slice(last));
  return out;
}

function builder(citer) {
  const P = (text, opts = {}) => new Paragraph({ children: runs(text, citer, opts.run || {}), spacing: { after: 120, line: 360 }, alignment: AlignmentType.JUSTIFIED, ...opts.para });
  const H1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: t, font: FONT })] });
  const H2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text: t, font: FONT })] });
  const EQ = (text, n) => new Paragraph({
    tabStops: [{ type: TabStopType.CENTER, position: TEXT_W / 2 }, { type: TabStopType.RIGHT, position: TEXT_W }],
    spacing: { before: 60, after: 120, line: 360 },
    children: [new TextRun({ text: '\t', font: FONT }), ...runs(text, citer, { italics: false }), new TextRun({ text: `\t(${n})`, font: FONT })],
  });
  const BUL = (text, ref = 'bullets') => new Paragraph({ numbering: { reference: ref, level: 0 }, children: runs(text, citer), spacing: { after: 80, line: 360 } });
  const NUM = (text, ref) => new Paragraph({ numbering: { reference: ref, level: 0 }, children: runs(text, citer), spacing: { after: 80, line: 360 } });

  function pngSize(file) {
    const b = fs.readFileSync(file);
    return { w: b.readUInt32BE(16), h: b.readUInt32BE(20), data: b };
  }
  function FIG(file, caption, widthPx = 600) {
    const { w, h, data } = pngSize(file);
    return [
      new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 60 },
        children: [new ImageRun({ type: 'png', data, transformation: { width: widthPx, height: Math.round(widthPx * h / w) } })] }),
      new Paragraph({ children: runs(caption, citer, { size: 20 }), spacing: { after: 240, line: 276 }, alignment: AlignmentType.JUSTIFIED }),
    ];
  }
  const border = { style: BorderStyle.SINGLE, size: 4, color: '000000' };
  const none = { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' };
  function TABLE(caption, header, rows, widths, opts = {}) {
    const total = widths.reduce((a, b) => a + b, 0);
    const scale = TEXT_W / total;
    const ws = widths.map(x => Math.floor(x * scale));
    ws[ws.length - 1] += TEXT_W - ws.reduce((a, b) => a + b, 0);
    const cell = (t, i, isHead, isLast) => new TableCell({
      width: { size: ws[i], type: WidthType.DXA },
      verticalAlign: VerticalAlign.CENTER,
      margins: { top: 40, bottom: 40, left: 70, right: 70 },
      shading: isHead ? { type: ShadingType.CLEAR, color: 'auto', fill: 'F2F2F2' } : undefined,
      borders: { top: isHead ? border : none, bottom: (isHead || isLast) ? border : none, left: none, right: none },
      children: [new Paragraph({ alignment: i === 0 && !opts.centerFirst ? AlignmentType.LEFT : AlignmentType.CENTER,
        children: runs(String(t), citer, { size: 18, bold: isHead }) })],
    });
    const trs = [new TableRow({ tableHeader: true, children: header.map((t, i) => cell(t, i, true, false)) }),
      ...rows.map((r, j) => new TableRow({ cantSplit: true, children: r.map((t, i) => cell(t, i, false, j === rows.length - 1)) }))];
    const out = [new Paragraph({ keepNext: true, children: runs(caption, citer, { size: 20 }), spacing: { before: 240, after: 80, line: 276 }, alignment: AlignmentType.JUSTIFIED }),
      new Table({ width: { size: TEXT_W, type: WidthType.DXA }, columnWidths: ws, rows: trs })];
    if (opts.note) out.push(new Paragraph({ children: runs(opts.note, citer, { size: 18 }), spacing: { before: 60, after: 240, line: 260 } }));
    else out.push(new Paragraph({ spacing: { after: 160 }, children: [] }));
    return out;
  }
  return { P, H1, H2, EQ, BUL, NUM, FIG, TABLE };
}

function docStyles() {
  return {
    default: { document: { run: { font: FONT, size: 24 } } },
    paragraphStyles: [
      { id: 'Title', name: 'Title', basedOn: 'Normal', run: { font: FONT, size: 32, bold: true }, paragraph: { spacing: { before: 0, after: 240 }, alignment: AlignmentType.CENTER, keepNext: true } },
      { id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', quickFormat: true, run: { font: FONT, size: 26, bold: true }, paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0 } },
      { id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', quickFormat: true, run: { font: FONT, size: 24, bold: true, italics: true }, paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 } },
    ],
  };
}
const numbering = {
  config: [
    { reference: 'bullets', levels: [{ level: 0, format: D.LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
    { reference: 'contrib', levels: [{ level: 0, format: D.LevelFormat.LOWER_ROMAN, text: '(%1)', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 600, hanging: 420 } } } }] },
    { reference: 'limits', levels: [{ level: 0, format: D.LevelFormat.DECIMAL, text: '(%1)', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 600, hanging: 420 } } } }] },
  ],
};
module.exports = { D, FONT, TEXT_W, makeCiter, runs, builder, docStyles, numbering };
