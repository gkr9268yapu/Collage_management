import type { OfferingOut, Result } from './types'

/** Server times are UTC without a zone. */
export const toDate = (s: string) => new Date(/[zZ]|[+-]\d\d:\d\d$/.test(s) ? s : `${s}Z`)
/** A plain date (2026-12-21) as that day here, not as midnight in London. */
export const toDay = (s: string) => new Date(`${s}T00:00:00`)

const fmt = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('en-GB', o)
const DAY = fmt({ weekday: 'short', day: 'numeric', month: 'short' })
const LONG = fmt({ weekday: 'long', day: 'numeric', month: 'long' })
const FULL = fmt({ day: 'numeric', month: 'short', year: 'numeric' })
const DAY_MONTH = fmt({ day: 'numeric', month: 'short' })
const TIME = new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit' })
const plain = (s: string) => s.replace(',', '')

export const day = (s: string) => plain(DAY.format(toDay(s)))
export const longDay = (s: string) => plain(LONG.format(toDay(s)))
/** "7 Dec" */
export const dayMonth = (s: string) => plain(DAY_MONTH.format(toDay(s)))
export const fullDate = (s: string) => FULL.format(toDay(s))
/** A time of the timetable: "10:30:00" -> "10:30" */
export const hm = (t: string | null) => t?.slice(0, 5) ?? ''
export const hours = (c: { start: string | null; end: string | null }) => (c.start ? `${hm(c.start)} to ${hm(c.end)}` : '')
/** "204" -> "Room 204", "Lab 2" stays */
export const roomName = (room: string | null) => (room ? (/^\d/.test(room) ? `Room ${room}` : room) : '')
export const clock = (d: Date) => TIME.format(d).toLowerCase()
export const isoDay = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

const daysFromNow = (d: Date, now: Date) =>
  Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date(now).setHours(0, 0, 0, 0)) / 86_400_000)

/** The same inside a sentence: "Due tomorrow, 5:00 pm" */
export const whenIn = (s: string, now = new Date()) => when(s, now).replace(/^(Today|Tomorrow|Yesterday)/, (w) => w.toLowerCase())

/** "Today, 11:59 pm" · "Tomorrow, 5:00 pm" · "Sun 27 Dec, 11:59 pm" */
export function when(s: string, now = new Date()): string {
  const d = toDate(s)
  const n = daysFromNow(d, now)
  const name =
    n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : n === -1 ? 'Yesterday' : d.getFullYear() === now.getFullYear() ? plain(DAY.format(d)) : FULL.format(d)
  return `${name}, ${clock(d)}`
}

/** For lists of messages: the time today, the day before that. */
export function ago(s: string, now = new Date()): string {
  const d = toDate(s)
  const minutes = Math.floor((now.getTime() - d.getTime()) / 60_000)
  if (minutes < 1) return 'Now'
  if (minutes < 60) return `${minutes} min ago`
  const n = daysFromNow(d, now)
  if (n === 0) return clock(d)
  return n === -1 ? 'Yesterday' : d.getFullYear() === now.getFullYear() ? plain(DAY.format(d)) : FULL.format(d)
}

export const isToday = (s: string, now = new Date()) => daysFromNow(toDate(s), now) === 0

/** For <input type="datetime-local">: the server's UTC time as local text, and back with the zone. */
export function toInput(s: string | null): string {
  if (!s) return ''
  const d = toDate(s)
  return `${isoDay(d)}T${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}
export const fromInput = (s: string) => (s ? new Date(s).toISOString() : null)

/** 9 -> "9", 8.5 -> "8.5", 61.256 -> "61.26" */
export const num = (n: number | null | undefined) => (n === null || n === undefined ? '–' : String(Math.round(n * 100) / 100))
export const many = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
/** [1, 2, 3, 4, 5] -> "Mon to Fri", [7, 1] -> "Sun, Mon" (the week begins on Sunday) */
export function weekdayNames(days: number[]): string {
  const order = [7, 1, 2, 3, 4, 5, 6], at = days.map((d) => order.indexOf(d)).sort((a, b) => a - b), name = (i: number) => WEEKDAYS[order[i]! - 1]!
  return at.length > 2 && at.at(-1)! - at[0]! === at.length - 1 ? `${name(at[0]!)} to ${name(at.at(-1)!)}` : at.map(name).join(', ')
}
export const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join('')
export const fileSize = (n: number) =>
  n < 1024 ? `${n} B` : n < 1024 * 1024 ? `${Math.round(n / 1024)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`

export const sectionName = (o: { program: { code: string }; section: { name: string } }) => `${o.program.code}, section ${o.section.name}`
export const className = (o: OfferingOut) => `${o.subject.name}, ${o.program.code} section ${o.section.name}`

export const kindName = (kind: string) => (kind === 'discussion' ? 'DQ' : 'Assignment')
export const STUDY = { studying: 'Studying', dropped_out: 'Dropped out', passed_out: 'Passed out', on_break: 'Study break' }
/** Why somebody on an old sheet is not in the class any more. */
export const leftText = (s: { study_status: keyof typeof STUDY }) => (s.study_status === 'studying' ? 'Left the class' : STUDY[s.study_status])
export const STATUS: Record<string, string> = { missing: 'Not handed in', submitted: 'Handed in', late: 'Handed in late', graded: 'Marked' }

/** "8 / 10", and how it was worked out when marks were cut for being late. */
export function marksText(r: Result, max: number): string {
  const cut = r.penalty_percent > 0 && !r.penalty_waived
  return `${num(r.final_marks)} / ${num(max)}${cut ? ` (${num(r.marks)} minus ${num(r.penalty_percent)}% for being late)` : ''}`
}
export const lateDays = (due: string | null, now: string) =>
  due ? Math.max(0, Math.ceil((toDate(now).getTime() - toDate(due).getTime()) / 86_400_000)) : 0
