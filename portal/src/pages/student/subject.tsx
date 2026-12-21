/** Each subject has its own colour and picture on the student's cards. */
import type { ReactNode } from 'react'
import type { OfferingOut } from '../../lib/types'

const COLORS: [string, string][] = [
  ['var(--c)', 'color-mix(in srgb, var(--c) 76%, #8fb4ff)'],
  ['#00695f', '#1b8f83'],
  ['#a63a16', '#cf5a2f'],
  ['#5b2a86', '#7f49b0'],
  ['#1d5f8a', '#3a86b8'],
  ['#7a4a00', '#a8701a'],
]
export const subjectColor = (index: number) => COLORS[index % COLORS.length]!

const ART: [RegExp, (c: string) => ReactNode][] = [
  [/data ?base|dbms|\bsql\b/i, (c) => <g fill={c}><path d="M40 40c0-22 110-22 110 0v26c0 22-110 22-110 0zM40 82c20 16 90 16 110 0v26c0 22-110 22-110 0zM40 124c20 16 90 16 110 0v26c0 22-110 22-110 0z" /></g>],
  [/structure|algorithm|network|discrete/i, (c) => <><g fill="none" stroke={c} strokeWidth="7"><path d="M90 40 50 96M90 40l44 56M50 96l-24 50M50 96l24 50" /></g><g fill={c}><circle cx="90" cy="40" r="17" /><circle cx="50" cy="96" r="15" /><circle cx="134" cy="96" r="15" /><circle cx="26" cy="146" r="12" /><circle cx="76" cy="146" r="12" /></g></>],
  [/art|cultur|history|societ|nepal/i, (c) => <g fill={c}><path d="M20 78 95 36l75 42zM45 84h100v26H45zM10 126l85-20 75 20v10H10zM35 142h120v46H35z" /></g>],
  [/program|python|java|web|software|code|computer|system|information/i, (c) => <g fill="none" stroke={c} strokeWidth="13" strokeLinecap="round" strokeLinejoin="round"><path d="M50 62 14 100l36 38M124 62l36 38-36 38M104 46 70 154" /></g>],
  [/math|calculus|statistic|numeric|physics/i, (c) => <g fill="none" stroke={c} strokeWidth="9" strokeLinecap="round"><path d="M20 160h140M30 170V40M34 150c40 0 40-90 70-90s26 50 56 40" /></g>],
  [/business|account|finance|econom|market|manage/i, (c) => <g fill={c}><path d="M22 122h26v50H22zM60 94h26v78H60zM98 66h26v106H98zM136 34h26v138h-26z" /></g>],
  [/english|write|writing|communicat|language/i, (c) => <g fill={c}><path d="M24 44h110a12 12 0 0 1 12 12v66a12 12 0 0 1-12 12H76l-30 28v-28H24a12 12 0 0 1-12-12V56a12 12 0 0 1 12-12z" /></g>],
]
const BOOK = (c: string) => <g fill={c}><path d="M88 58C64 40 38 38 10 42v104c28-4 54-2 78 16zM98 58c24-18 44-20 72-16v104c-28-4-48-2-72 16z" /></g>

export function SubjectArt({ offering, color }: { offering: OfferingOut; color: string }) {
  const draw = ART.find(([test]) => test.test(offering.subject.name))?.[1] ?? BOOK
  return <svg className="art" viewBox="0 0 170 190" aria-hidden="true">{draw(color)}</svg>
}
export const subjectOrder = (list: OfferingOut[]) => [...list].sort((a, b) => a.subject.name.localeCompare(b.subject.name) || a.id - b.id)
