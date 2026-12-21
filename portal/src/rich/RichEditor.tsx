import Quill, { Parchment } from 'quill'
import Delta from 'quill-delta'
import 'quill/dist/quill.core.css'
import { useEffect, useImperativeHandle, useRef, useState, type ReactNode, type Ref } from 'react'
import type { ApiError } from '../lib/api'
import { useToast } from '../ui/feedback'
import { FileButton } from '../ui/kit'
import { APA, APA_FONT, FONTS, SIZES, SPACINGS, apaLine, apaPieces, type ApaKind, type Piece, type Style } from './model'
import { piecesFromHtml } from './paste'
import './rich.css'

// Quill's own formats, but saved as Word-like values, and the paragraph settings it doesn't know
type StyleAttributor = InstanceType<typeof Parchment.StyleAttributor>
const font = Quill.import('attributors/style/font') as StyleAttributor
font.whitelist = FONTS
const size = Quill.import('attributors/style/size') as StyleAttributor
size.whitelist = undefined
const block = { scope: Parchment.Scope.BLOCK }
Quill.register({
  'formats/font': font,
  'formats/size': size,
  'formats/color': Quill.import('attributors/style/color'),
  'formats/background': Quill.import('attributors/style/background'),
  'formats/align': Quill.import('attributors/style/align'),
  'formats/line-height': new Parchment.StyleAttributor('line-height', 'line-height', block),
  'formats/hanging': new Parchment.Attributor('hanging', 'data-hanging', block),
  'formats/first-line': new Parchment.Attributor('first-line', 'data-first-line', block),
} as never, true)

const SINGLE = 1.17 // Word's "single" spacing, as part of the text size

/** The server's values -> the editor's, and back. */
export function toEditor(style: Style): Style {
  const s = { ...style }
  if (s.size) s.size = `${Number(s.size)}pt`
  if (s['line-height']) s['line-height'] = String(Math.round(Number(s['line-height']) * SINGLE * 1000) / 1000)
  for (const k of ['hanging', 'first-line']) if (s[k]) s[k] = 'true'
  return s
}
export function fromEditor(style: Style): Style {
  const s = { ...style }
  if (typeof s.size === 'string') {
    const n = parseFloat(s.size)
    s.size = Math.round((s.size.endsWith('px') ? n * 0.75 : n) * 2) / 2
    if (s.size === 12) delete s.size
  }
  if (s['line-height']) s['line-height'] = Math.round((Number(s['line-height']) / SINGLE) * 100) / 100
  for (const k of ['hanging', 'first-line']) if (s[k]) s[k] = true
  return s
}
const ops = (pieces: Piece[]) => pieces.map((p) => (p.attributes ? { insert: p.insert, attributes: toEditor(p.attributes) } : { insert: p.insert }))

export interface EditorHandle {
  text: () => string
  pieces: () => Piece[]
}
interface Props {
  ref?: Ref<EditorHandle>
  label: string
  text?: string | null
  format?: Record<string, unknown>[] | null
  onChange?: () => void
  readWord: (f: File) => Promise<Piece[]>
}

/** The answer box: like Word, and a new answer starts in APA 7 (Times New Roman 12, double spaced). */
export function RichEditor({ ref, label, text, format, onChange, readWord }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const quill = useRef<Quill | null>(null)
  const changed = useRef(onChange)
  changed.current = onChange
  const [now, setNow] = useState<Style>({})
  const [opening, setOpening] = useState(false)
  const toast = useToast()

  useEffect(() => {
    const host = document.createElement('div')
    box.current!.append(host)
    const q = new Quill(host, { modules: { toolbar: false, history: { userOnly: true } } })
    quill.current = q
    for (const [k, v] of [['aria-label', label], ['role', 'textbox'], ['aria-multiline', 'true']] as const) q.root.setAttribute(k, v)
    q.root.spellcheck = true
    if (format?.length) q.setContents(ops(format as unknown as Piece[]) as never, 'silent')
    else if (text) q.setText(text, 'silent')
    else q.formatLine(0, 1, toEditor(apaLine('body')) as never, 'silent')
    // the buttons show the start style already before the first click
    setNow({ ...fromEditor(q.getFormat(0) as Style), ...(q.getLength() <= 1 && { font: APA_FONT }) })
    const look = () => {
      const range = q.getSelection()
      if (!range) return
      if (q.getLength() <= 1 && !q.getFormat(range).font) q.format('font', APA_FONT, 'silent')
      setNow(fromEditor(q.getFormat(range) as Style))
    }
    q.on('selection-change', look)
    q.on('text-change', () => { changed.current?.(); look() })
    // copied from Word, Google Docs or a page: read it ourselves, so fonts, spacing and indents stay
    const paste = (e: ClipboardEvent) => {
      const html = e.clipboardData?.getData('text/html')
      if (!html) return
      e.preventDefault()
      e.stopPropagation()
      insert(piecesFromHtml(html))
    }
    q.root.addEventListener('paste', paste, true)
    return () => {
      q.root.removeEventListener('paste', paste, true)
      host.remove()
      quill.current = null
    }
    // the first text is only used once: what the student types is never replaced
  }, [])

  function insert(pieces: Piece[]) {
    const q = quill.current!
    if (!pieces.length) return
    const range = q.getSelection(true)
    const added = new Delta(ops(pieces) as never)
    q.updateContents(new Delta().retain(range.index).delete(range.length).concat(added), 'user')
    q.setSelection(range.index + added.length(), 0, 'user')
  }
  const read = (): Piece[] =>
    quill.current!.getContents().ops.filter((o) => typeof o.insert === 'string').map((o) => {
      const attributes = o.attributes ? fromEditor(o.attributes) : {}
      return Object.keys(attributes).length ? { insert: o.insert as string, attributes } : { insert: o.insert as string }
    })
  useImperativeHandle(ref, () => ({ text: () => quill.current!.getText().trim(), pieces: read }))

  const set = (name: string, value: unknown) => {
    const q = quill.current!
    q.focus()
    q.format(name, value === false || value === '' ? false : (toEditor({ [name]: value })[name] as never), 'user')
  }
  function paragraph(kind: ApaKind) {
    const q = quill.current!
    const range = q.getSelection(true)
    const reset = { list: false, align: false, indent: false, hanging: false, 'first-line': false, header: false }
    q.formatLine(range.index, Math.max(1, range.length), { ...reset, ...toEditor(apaLine(kind)) } as never, 'user')
    const lines = q.getLines(range.index, range.length)
    const start = q.getIndex(lines[0]!)
    const length = lines.reduce((n, l) => n + l.length(), 0)
    const look = { bold: false, italic: false, size: false, ...APA[kind].text, font: APA_FONT }
    if (length > 1) q.formatText(start, length - 1, look as never, 'user')
    else for (const [k, v] of Object.entries(look)) q.format(k, v as never, 'user')
  }
  const indent = (by: 1 | -1) => set('indent', Math.max(0, Math.min(8, Number(now.indent ?? 0) + by)) || false)
  function link() {
    if (now.link) return set('link', false)
    const q = quill.current!
    const range = q.getSelection(true)
    if (!range.length) return toast('Select the words for the link first.')
    const address = prompt('Address of the page (https://...)')?.trim()
    if (address) q.formatText(range.index, range.length, 'link', /^(https?:\/\/|mailto:)/i.test(address) ? address : `https://${address}`, 'user')
  }
  async function openWord(f: File) {
    if (!f.name.toLowerCase().endsWith('.docx')) return toast('Choose a Word file (.docx).', 'bad')
    if (f.size > 10 * 1024 * 1024) return toast(`${f.name} is bigger than 10 MB.`, 'bad')
    setOpening(true)
    try {
      insert(await readWord(f))
    } catch (e) {
      toast((e as ApiError).message, 'bad')
    } finally {
      setOpening(false)
    }
  }

  const act = (title: string, face: ReactNode, run: () => void, on?: boolean) => (
    <button type="button" title={title} aria-label={title} aria-pressed={on} className={on ? 'on' : undefined}
      onMouseDown={(e) => e.preventDefault()} onClick={run}>{face}</button>
  )
  const b = (name: string, value: unknown, title: string, face: ReactNode) => act(title, face, () => set(name, now[name] === value ? false : value), now[name] === value)
  const withNow = (list: number[], value: unknown) => [...new Set([...list, Number(value)])].sort((x, y) => x - y)
  return (
    <div className="rich" ref={box}>
      <div className="rich-bar" role="toolbar" aria-label="Formatting">
        <select aria-label="Paragraph style (APA 7)" value="" onChange={(e) => paragraph(e.target.value as ApaKind)}>
          <option value="" disabled>APA 7 style</option>
          {(Object.keys(APA) as ApaKind[]).map((k) => <option key={k} value={k}>{APA[k].label}</option>)}
        </select>
        {act('Put the whole answer in APA 7', 'All in APA 7', () => quill.current!.setContents(ops(apaPieces(read())) as never, 'user'))}
        <i className="gap" />
        <select aria-label="Font" value={String(now.font ?? '')} onChange={(e) => set('font', e.target.value)}>
          <option value="">Normal font</option>
          {FONTS.map((f) => <option key={f} style={{ fontFamily: `"${f}"` }}>{f}</option>)}
        </select>
        <select aria-label="Text size" value={String(now.size ?? 12)} onChange={(e) => set('size', Number(e.target.value))}>
          {withNow(SIZES, now.size ?? 12).map((s) => <option key={s}>{s}</option>)}
        </select>
        {b('bold', true, 'Bold', 'B')}
        {b('italic', true, 'Italic', <i>I</i>)}
        {b('underline', true, 'Underline', <u>U</u>)}
        {b('strike', true, 'Strikethrough', <s>S</s>)}
        {b('script', 'super', 'Superscript', <>x<sup>2</sup></>)}
        {b('script', 'sub', 'Subscript', <>x<sub>2</sub></>)}
        <label className="color" title="Text colour">Colour<input type="color" aria-label="Text colour" value={String(now.color ?? '#000000')} onChange={(e) => set('color', e.target.value === '#000000' ? false : e.target.value)} /></label>
        <label className="color" title="Highlight colour">Highlight<input type="color" aria-label="Highlight colour" value={String(now.background ?? '#ffffff')} onChange={(e) => set('background', e.target.value === '#ffffff' ? false : e.target.value)} /></label>
        <i className="gap" />
        <select aria-label="Alignment" value={String(now.align ?? '')} onChange={(e) => set('align', e.target.value)}>
          <option value="">Left</option><option value="center">Centre</option><option value="right">Right</option><option value="justify">Justify</option>
        </select>
        <select aria-label="Line spacing" value={String(now['line-height'] ?? 1)} onChange={(e) => set('line-height', e.target.value === '1' ? false : Number(e.target.value))}>
          {withNow(SPACINGS, now['line-height'] ?? 1).map((s) => <option key={s} value={s}>Spacing {s}</option>)}
        </select>
        {b('list', 'bullet', 'Bullet list', '• List')}
        {b('list', 'ordered', 'Numbered list', '1. List')}
        {act('Less indent', '⇤', () => indent(-1))}
        {act('More indent', '⇥', () => indent(1))}
        {b('first-line', true, 'First line indent', 'First line')}
        {b('hanging', true, 'Hanging indent (references)', 'Hanging')}
        <i className="gap" />
        {act(now.link ? 'Remove the link' : 'Link', now.link ? 'Unlink' : 'Link', link)}
        {act('Undo', '↶', () => quill.current!.history.undo())}
        {act('Redo', '↷', () => quill.current!.history.redo())}
        <FileButton small icon="doc" busy={opening} accept=".docx" onFiles={([f]) => void openWord(f!)}>Open Word file</FileButton>
      </div>
    </div>
  )
}
