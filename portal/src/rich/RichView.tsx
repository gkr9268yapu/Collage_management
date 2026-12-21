import type { CSSProperties } from 'react'
import { listNumber, paragraphsOf, type Piece, type Style } from './model'
import './rich.css'

const STEP = 48 // half an inch on screen

export const safeLink = (v: unknown) => (typeof v === 'string' && /^(https?:\/\/|mailto:)/i.test(v) ? v : undefined)

function lineCss(s: Style): CSSProperties {
  const indent = Number(s.indent ?? 0) * STEP
  const css: CSSProperties = { paddingLeft: indent || undefined, textAlign: s.align as CSSProperties['textAlign'] }
  if (s['line-height']) css.lineHeight = Number(s['line-height']) * 1.17
  if (s.list) css.paddingLeft = indent + 32
  else if (s.hanging) Object.assign(css, { paddingLeft: indent + STEP, textIndent: -STEP })
  else if (s['first-line']) css.textIndent = STEP
  return css
}
const runCss = (s: Style): CSSProperties => ({
  fontWeight: s.bold ? 700 : undefined,
  fontStyle: s.italic ? 'italic' : undefined,
  textDecoration: [s.underline && 'underline', s.strike && 'line-through'].filter(Boolean).join(' ') || undefined,
  fontFamily: s.font ? `"${s.font}", serif` : undefined,
  fontSize: s.size ? `${Number(s.size)}pt` : undefined,
  color: s.color as string | undefined,
  background: s.background as string | undefined,
})

/** An answer exactly as the student wrote it. Only text and the known settings are shown, never HTML. */
export function RichView({ text, format }: { text: string | null; format: Record<string, unknown>[] | null }) {
  if (!format) return text ? <div className="answer plain">{text}</div> : null
  return (
    <div className="answer">
      {paragraphsOf(format as unknown as Piece[]).map((p, i) => (
        <p key={i} className={p.style.header ? `h${p.style.header}` : undefined} style={lineCss(p.style)}>
          {!!p.style.list && <span className="marker">{p.number ? listNumber(p.number, Number(p.style.indent ?? 0)) : '•'}</span>}
          {p.runs.length === 0 ? <br /> : p.runs.map((r, j) => {
            const href = safeLink(r.style.link)
            const inner = r.style.script === 'sub' ? <sub>{r.text}</sub> : r.style.script === 'super' ? <sup>{r.text}</sup> : r.text
            return href
              ? <a key={j} href={href} target="_blank" rel="noopener noreferrer" style={runCss(r.style)}>{inner}</a>
              : <span key={j} style={runCss(r.style)}>{inner}</span>
          })}
        </p>
      ))}
    </div>
  )
}
