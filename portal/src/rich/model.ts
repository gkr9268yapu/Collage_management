/** A formatted answer, as the server keeps it (backend/app/services/rich_text.py) and the app shows it
 * (mobile/lib/features/rich_text): {insert: 'text', attributes: {bold: true}}. A paragraph's settings
 * (list, alignment, spacing...) sit on the line break that ends it. Sizes are points, 12 is normal. */
export type Style = Record<string, unknown>
export interface Piece {
  insert: string
  attributes?: Style
}

export const FONTS = ['Times New Roman', 'Arial', 'Calibri', 'Cambria', 'Georgia', 'Courier New']
export const SIZES = [8, 9, 10, 10.5, 11, 12, 14, 16, 18, 20, 22, 24, 26, 28, 36, 48, 72]
export const SPACINGS = [1, 1.15, 1.5, 2, 2.5, 3]

export interface Paragraph {
  runs: { text: string; style: Style }[]
  style: Style
  number?: number // numbered lists: 1, 2, 3...
}

export function paragraphsOf(pieces: Piece[]): Paragraph[] {
  const out: Paragraph[] = []
  let runs: Paragraph['runs'] = []
  const counts = new Map<number, number>() // indent level -> last number
  const end = (style: Style) => {
    const level = Number(style.indent ?? 0)
    let number: number | undefined
    if (!style.list) counts.clear()
    else {
      for (const l of [...counts.keys()]) if (l > level) counts.delete(l)
      if (style.list === 'ordered') counts.set(level, (number = (counts.get(level) ?? 0) + 1))
      else counts.delete(level)
    }
    out.push({ runs, style, number })
    runs = []
  }
  for (const p of pieces) {
    if (typeof p.insert !== 'string') continue
    const style = p.attributes ?? {}
    p.insert.split('\n').forEach((line, i) => {
      if (i > 0) end(style)
      if (line) runs.push({ text: line, style })
    })
  }
  if (runs.length) end({})
  return out
}

const letters = (n: number) => {
  let s = ''
  for (let x = n; x > 0; x = Math.floor((x - 1) / 26)) s = String.fromCharCode(97 + ((x - 1) % 26)) + s
  return s
}
const roman = (n: number) => {
  let s = ''
  for (const [v, l] of [[100, 'c'], [90, 'xc'], [50, 'l'], [40, 'xl'], [10, 'x'], [9, 'ix'], [5, 'v'], [4, 'iv'], [1, 'i']] as const)
    while (n >= v) { s += l; n -= v }
  return s
}
/** 1. then a. then i. by level, like Word. */
export const listNumber = (n: number, level: number) => `${[String(n), letters(n), roman(n)][level % 3]}.`

// ---------- APA 7 ----------
export const APA = {
  body: { label: 'Paragraph (first line indent)', line: { 'first-line': true }, text: {} },
  title: { label: 'Title or heading 1 (centred, bold)', line: { align: 'center' }, text: { bold: true } },
  heading2: { label: 'Heading 2 (left, bold)', line: {}, text: { bold: true } },
  heading3: { label: 'Heading 3 (left, bold italic)', line: {}, text: { bold: true, italic: true } },
  quote: { label: 'Long quote (40+ words, moved in)', line: { indent: 1 }, text: {} },
  reference: { label: 'Reference (hanging indent)', line: { hanging: true }, text: {} },
} as const
export type ApaKind = keyof typeof APA
export const apaLine = (kind: ApaKind): Style => ({ ...APA[kind].line, 'line-height': 2 })
export const APA_FONT = 'Times New Roman'

const REFERENCES = /^\s*(references?|reference list|bibliography|works cited)\s*:?\s*$/i

/** The whole answer in APA 7: font, size, double spacing, first-line indents, hanging indents after the
 * "References" title, no empty lines. The words stay the same. */
export function apaPieces(pieces: Piece[]): Piece[] {
  const out: Piece[] = []
  let inReferences = false
  let first = true
  for (const p of paragraphsOf(pieces)) {
    const text = p.runs.map((r) => r.text).join('')
    if (!text.trim()) continue
    const every = (test: (s: Style) => boolean) => p.runs.every((r) => !r.text.trim() || test(r.style))
    const short = text.length < 120
    const bold = every((s) => s.bold === true)
    const big = every((s) => Number(s.size ?? 12) >= 13)
    const hanging = p.style.hanging === true && !p.style.list
    let kind: ApaKind
    if (REFERENCES.test(text)) { inReferences = true; kind = 'title' }
    else if (inReferences || hanging) kind = 'reference'
    else if (p.style.header === 1 || (short && p.style.align === 'center' && (bold || first))) kind = 'title'
    else if (p.style.header === 3 || (short && bold && every((s) => s.italic === true))) kind = 'heading3'
    else if (p.style.header === 2 || (short && (bold || (big && !p.style.list)))) kind = 'heading2'
    else if (!p.style.list && Number(p.style.indent ?? 0) > 0) kind = 'quote'
    else kind = 'body'
    first = false
    for (const r of p.runs) {
      const kept = Object.fromEntries(['bold', 'italic', 'underline', 'strike', 'link', 'script'].filter((k) => r.style[k] != null).map((k) => [k, r.style[k]]))
      out.push({ insert: r.text, attributes: { ...kept, ...APA[kind].text, font: APA_FONT } })
    }
    out.push({
      insert: '\n',
      attributes: p.style.list && !inReferences
        ? { list: p.style.list, ...(p.style.indent ? { indent: p.style.indent } : {}), 'line-height': 2 }
        : apaLine(kind),
    })
  }
  return out
}
