/** Turns what Word, Google Docs or a web page puts on the clipboard (HTML) into our pieces. The same rules
 * as the app's word_paste.dart. Dropped: pictures and page layout; a table becomes lines of text. */
import type { Piece, Style } from './model'

type Css = Record<string, string>
const BLOCKS = new Set('p div h1 h2 h3 h4 h5 h6 li ul ol blockquote pre table tbody thead tfoot tr section article header footer main body html center dl dt dd'.split(' '))
const SKIPPED = new Set(['script', 'style', 'head', 'title', 'meta', 'link', 'img', 'svg', 'object', 'xml'])

export const piecesFromHtml = (source: string): Piece[] => new Reader(source).read()

class Reader {
  private doc: Document
  private fromGoogle: boolean // Google Docs writes "double" as 2.4: 1.2 is its single spacing
  private rules: Record<string, Css> = {} // "p.MsoNormal" -> its settings
  private out: Piece[] = []
  private line: { text: string; style: Style }[] = []
  private tabbed = false // it began with the Tab key: an indent made by hand

  constructor(source: string) {
    this.doc = new DOMParser().parseFromString(source, 'text/html') // scripts in it never run
    this.fromGoogle = source.includes('docs-internal-guid')
    this.doc.querySelectorAll('style').forEach((s) => this.readSheet(s.textContent ?? ''))
  }

  read(): Piece[] {
    this.children(this.doc.body, {}, {})
    this.endLine({})
    // one line without settings: paste it into the current paragraph, no new one
    const last = this.out.at(-1)
    if (last?.insert === '\n' && !last.attributes) this.out.pop()
    return this.out
  }

  private readSheet(css: string) {
    const text = css.replace(/<!--|-->/g, '').replace(/\/\*.*?\*\//gs, '').replace(/@[^{}]*\{[^{}]*\}/g, '')
    for (const m of text.matchAll(/([^{}]+)\{([^{}]*)\}/g))
      for (const name of m[1]!.split(',')) Object.assign((this.rules[name.trim().toLowerCase()] ??= {}), declarations(m[2]!))
  }
  private css(e: Element): Css {
    const tag = e.localName
    const classes = (e.getAttribute('class') ?? '').toLowerCase().split(/\s+/).filter(Boolean)
    const align = e.getAttribute('align')
    return Object.assign({}, this.rules[tag], ...classes.flatMap((c) => [this.rules[`.${c}`], this.rules[`${tag}.${c}`]]),
      align ? { 'text-align': align } : {}, declarations(e.getAttribute('style') ?? ''))
  }

  private children(parent: Node, style: Style, line: Style) {
    for (const n of parent.childNodes) {
      if (n.nodeType === Node.TEXT_NODE) this.text(n.textContent ?? '', style)
      else if (n.nodeType === Node.ELEMENT_NODE) this.element(n as Element, style, line)
    }
  }

  private element(e: Element, style: Style, line: Style) {
    const tag = e.localName
    if (SKIPPED.has(tag)) return
    if (tag === 'br') {
      if (!(e.getAttribute('class') ?? '').includes('Apple-interchange')) this.endLine(line, true)
      return
    }
    const css = this.css(e)
    if ((css['mso-list'] ?? '').toLowerCase() === 'ignore') return // Word's typed "1.": we draw our own
    if ('mso-tab-count' in css) {
      if (this.line.length) this.line.push({ text: '\u2003', style })
      else this.tabbed = true
      return
    }
    if (css.display === 'none' || css['mso-hide'] === 'all') return
    const inner = textStyle(tag, css, style)
    const href = e.getAttribute('href')
    if (href && /^(https?:|mailto:)/i.test(href)) {
      inner.link = href
      delete inner.color
      delete inner.underline
    }
    if (tag === 'td' || tag === 'th') {
      if (this.line.length) this.line.push({ text: '   ', style: {} })
      this.inlineOnly(e, inner)
      return
    }
    if (!BLOCKS.has(tag)) return this.children(e, inner, line)

    this.endLine(line) // text before this block
    const own = this.lineStyle(e, tag, css, line)
    const before = this.out.length
    this.children(e, inner, own)
    const isLeaf = this.out.length === before && ![...e.children].some((c) => BLOCKS.has(c.localName))
    this.endLine(own, isLeaf && (tag === 'p' || tag === 'li'))
  }

  private inlineOnly(e: Element, style: Style) {
    for (const n of e.childNodes) {
      if (n.nodeType === Node.TEXT_NODE) this.text(n.textContent ?? '', style)
      else if (n.nodeType === Node.ELEMENT_NODE && !SKIPPED.has((n as Element).localName)) {
        const el = n as Element
        if (this.line.length && BLOCKS.has(el.localName)) this.line.push({ text: ' ', style: {} })
        this.inlineOnly(el, textStyle(el.localName, this.css(el), style))
      }
    }
  }

  private text(data: string, style: Style) {
    let text = data.replace(/[ \t\r\n\f]+/g, ' ').replaceAll('\u00a0', ' ')
    if (text.startsWith(' ') && !data.startsWith('\u00a0') && (!this.line.length || this.line.at(-1)!.text.endsWith(' '))) text = text.slice(1)
    if (text) this.line.push({ text, style })
  }

  private endLine(style: Style, evenEmpty = false) {
    const empty = this.line.every((r) => !r.text.trim())
    if (empty && !evenEmpty && !this.line.length) return
    const own = { ...style }
    if (this.tabbed && !own.list && !own.hanging) own['first-line'] = true
    this.tabbed = false
    if (empty) delete own.list
    else this.line.forEach((r) => this.add(r.text, r.style))
    this.add('\n', own)
    this.line = []
  }

  private add(text: string, style: Style) {
    const last = this.out.at(-1)
    if (text !== '\n' && last && last.insert !== '\n' && same(last.attributes ?? {}, style)) last.insert += text
    else this.out.push(Object.keys(style).length ? { insert: text, attributes: { ...style } } : { insert: text })
  }

  private lineStyle(e: Element, tag: string, css: Css, parent: Style): Style {
    const s = { ...parent }
    delete s['first-line']
    const align = css['text-align']?.toLowerCase()
    if (align === 'center' || align === 'right' || align === 'justify') s.align = align
    else if (align === 'left' || align === 'start') delete s.align
    if (tag === 'center') s.align = 'center'
    const h = /^h([1-6])$/.exec(tag)
    if (h && !css['font-size']) s.header = Math.min(3, Number(h[1]))

    const size = points(css['font-size'], 12) ?? 12
    const height = css['line-height']
    if (height) {
      let ratio = /^[\d.]+$/.test(height) ? Number(height) : height.endsWith('%') ? (parseFloat(height) || 100) / 100 : (points(height, size) ?? size) / size
      if (this.fromGoogle) ratio /= 1.2
      delete s['line-height']
      if (ratio >= 1.05) s['line-height'] = Math.round(Math.min(4, ratio) * 100) / 100
    }
    // lists: Word writes paragraphs with "mso-list: l0 level2 lfo1"; everybody else uses <ul>/<ol>
    const word = /level(\d)/.exec(css['mso-list'] ?? '')
    if (word) {
      const level = Number(word[1]) - 1
      s.list = /^\s*\(?([0-9]+|[a-zA-Z]|[ivxIVX]+)[.)]/.test(marker(e)) ? 'ordered' : 'bullet'
      if (level > 0) s.indent = Math.min(8, level)
      else delete s.indent
      return s
    }
    if (tag === 'ul' || tag === 'ol') {
      const inside = !!s.list
      s.list = tag === 'ol' ? 'ordered' : 'bullet'
      if (inside) s.indent = Math.min(8, Number(s.indent ?? 0) + 1)
      return s
    }
    if (s.list) return s

    const m = css.margin?.split(/\s+/)
    const left = points(css['margin-left'] ?? (m && m[m.length === 4 ? 3 : m.length > 1 ? 1 : 0]), size) ?? 0
    const first = points(css['text-indent'], size) ?? 0
    const hanging = first <= -9
    if (hanging) s.hanging = true
    else if (first >= 9) s['first-line'] = true
    const steps = Math.max(0, Math.min(8, Math.round((left + (hanging ? first : 0)) / 36))) // 36 points = half an inch
    if (steps > 0) s.indent = steps
    return s
  }
}

const same = (a: Style, b: Style) => Object.keys(a).length === Object.keys(b).length && Object.keys(a).every((k) => a[k] === b[k])
function declarations(text: string): Css {
  const out: Css = {}
  for (const part of text.split(';')) {
    const i = part.indexOf(':')
    if (i > 0) out[part.slice(0, i).trim().toLowerCase()] = part.slice(i + 1).trim()
  }
  return out
}
const marker = (e: Element) =>
  [...e.querySelectorAll('span')].find((s) => declarations(s.getAttribute('style') ?? '')['mso-list']?.toLowerCase() === 'ignore')?.textContent ?? ''

function textStyle(tag: string, css: Css, parent: Style): Style {
  const s = { ...parent }
  const set = (key: string, on: boolean) => { if (on) s[key] = true; else delete s[key] }
  if (['b', 'strong', 'th'].includes(tag)) s.bold = true
  if (['i', 'em', 'cite'].includes(tag)) s.italic = true
  if (['u', 'ins'].includes(tag)) s.underline = true
  if (['s', 'strike', 'del'].includes(tag)) s.strike = true
  const heading = /^h[1-6]$/.test(tag)
  if (heading && css['font-size']) s.bold = true
  const w = css['font-weight']
  if (w && (!heading || css['font-size'])) set('bold', w.startsWith('bold') || Number(w) >= 600)
  if (css['font-style']) set('italic', ['italic', 'oblique'].includes(css['font-style']))
  const line = css['text-decoration'] ?? css['text-decoration-line']
  if (line?.includes('underline')) s.underline = true
  if (line?.includes('line-through')) s.strike = true
  const size = points(css['font-size'], Number(s.size ?? 12))
  if (size !== null) {
    const half = Math.round(Math.min(96, Math.max(6, size)) * 2) / 2
    if (half === 12) delete s.size
    else s.size = half
  }
  const family = css['font-family'] ?? /(?:pt|px|em|%)\S*\s+(.+)$/.exec(css.font ?? '')?.[1]
  if (family) {
    const name = fontNamed(family)
    if (name) s.font = name
    else delete s.font
  }
  if (tag === 'sub' || tag === 'sup') s.script = tag === 'sub' ? 'sub' : 'super'
  for (const [key, value] of [['color', css.color], ['background', css['mso-highlight'] ?? css['background-color'] ?? css.background]] as const) {
    if (!value) continue
    const c = color(value)
    if (c) s[key] = c
    else delete s[key]
  }
  return s
}

const KNOWN: [string, RegExp][] = [
  ['Georgia', /georgia/], ['Cambria', /cambria/], ['Courier New', /courier|consolas|mono|console/],
  ['Calibri', /calibri|aptos|candara|segoe|corbel|trebuchet|carlito/],
  ['Arial', /arial|helvetica|verdana|tahoma|lucida sans|liberation sans/],
  ['Times New Roman', /times|garamond|palatino|antiqua|century|baskerville|computer modern|liberation serif/],
]
/** The nearest font we have; null = the normal font. */
export function fontNamed(css: string): string | null {
  for (const name of css.toLowerCase().split(',').map((n) => n.replace(/["']/g, '').trim())) {
    const found = KNOWN.find(([, test]) => test.test(name))
    if (found) return found[0]
    if (name === 'serif') return 'Times New Roman'
  }
  return null
}

const NAMED: Record<string, string> = {
  red: 'FF0000', yellow: 'FFFF00', lime: '00FF00', aqua: '00FFFF', cyan: '00FFFF', fuchsia: 'FF00FF', magenta: 'FF00FF',
  blue: '0000FF', navy: '000080', teal: '008080', green: '008000', purple: '800080', maroon: '800000', olive: '808000', orange: 'FFA500',
}
/** Black, white and grey are left out: in the app they must follow light or dark mode. */
function color(css: string): string | null {
  const text = css.trim().toLowerCase()
  let hex = NAMED[text.split(/\s/)[0]!] ?? /^#([0-9a-f]{6})/.exec(text)?.[1]
  const short = /^#([0-9a-f])([0-9a-f])([0-9a-f])(?![0-9a-f])/.exec(text)
  if (!hex && short) hex = short.slice(1).map((c) => c + c).join('')
  const rgb = /^rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)/.exec(text)
  if (rgb) hex = rgb.slice(1).map((n) => Math.min(255, Number(n)).toString(16).padStart(2, '0')).join('')
  if (!hex) return null
  const parts = [0, 2, 4].map((i) => parseInt(hex!.slice(i, i + 2), 16))
  return Math.max(...parts) - Math.min(...parts) > 40 ? `#${hex.toUpperCase()}` : null
}
/** "0.5in", "12.0pt", "16px", "1.27cm" -> points */
function points(text: string | undefined, fontSize: number): number | null {
  const m = /^(-?(?:\d+\.?\d*|\.\d+))\s*(pt|px|in|cm|mm|em|rem|%)?$/.exec((text ?? '').trim().toLowerCase())
  if (!m) return null
  const n = Number(m[1])
  const per: Record<string, number> = { pt: 1, px: 0.75, in: 72, cm: 28.35, mm: 2.835, em: fontSize, rem: 12, '%': fontSize / 100 }
  return m[2] ? n * per[m[2]]! : n === 0 ? 0 : null
}
