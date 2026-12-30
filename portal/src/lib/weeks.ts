/** The weeks of a session as rows, for the calendars of attendance. The app draws them the same way. */
import { dayMonth, isoDay, toDay } from './format'
import type { DayChange, MyClassDetail } from './types'

type P = 'P' | 'LP' | 'A'
/** `from`: the class of that day was moved here. */
export interface DayMark { mark: P; leave: boolean; from: string | null }
export interface SchoolDay {
  date: string
  marks: DayMark[] // two of them when a class was moved to a day that has one already
  inSession: boolean // a class can be here: not outside the session, and not a free weekday
  future: boolean
  holiday: string | null
  beforeJoining: boolean
  gone: DayChange | null // the class of this day was moved, cancelled, or waits for a new day
  comes: string[] // the classes of these days take place here
}
type Session = Pick<MyClassDetail, 'session_start' | 'session_end' | 'today' | 'joined_on' | 'class_weekdays' | 'holidays' | 'days' | 'changes'>

const weekday = (date: string) => toDay(date).getDay() || 7

/** A week starts on the first class day after a day without class: Mon-Fri, or Sun-Thu. 1 = Monday, 7 = Sunday.
 * `more`: other weekdays that got a class, for example a Saturday. */
export function weekColumns(weekdays: number[], more: number[] = []): number[] {
  const usual = weekdays.length ? weekdays : [1, 2, 3, 4, 5]
  const has = new Set(usual)
  const first = [1, 2, 3, 4, 5, 6, 7].find((d) => has.has(d) && !has.has(d === 1 ? 7 : d - 1)) ?? 1
  const shown = new Set([...usual, ...more])
  return Array.from({ length: 7 }, (_, i) => ((first - 1 + i) % 7) + 1).filter((d) => shown.has(d))
}

export function schoolWeeks(s: Session): { columns: number[]; weeks: SchoolDay[][] } {
  const gone = new Map(s.changes.filter((c) => c.to_day !== c.day).map((c) => [c.day, c]))
  const comes = new Map<string, string[]>()
  for (const c of gone.values()) if (c.to_day) comes.set(c.to_day, [...(comes.get(c.to_day) ?? []), c.day])
  const usual = new Set(s.class_weekdays)
  const columns = weekColumns(s.class_weekdays, [...comes.keys(), ...s.days.map((d) => d.date)].map(weekday))
  const holidays = new Map(s.holidays.map((h) => [h.date, h.name]))
  const first = weekColumns(s.class_weekdays)[0]!
  const start = toDay(s.session_start)
  start.setDate(start.getDate() - (((start.getDay() || 7) - first + 7) % 7))
  const weeks: SchoolDay[][] = []
  for (; isoDay(start) <= s.session_end; start.setDate(start.getDate() + 7)) {
    weeks.push(columns.map((c) => {
      const d = new Date(start)
      d.setDate(d.getDate() + ((c - first + 7) % 7))
      const date = isoDay(d)
      const marks = s.days.filter((x) => x.date === date).map((x) => ({ mark: x.status, leave: x.on_leave, from: x.for_day === date ? null : x.for_day }))
      return {
        date, marks, future: date > s.today, holiday: holidays.get(date) ?? null, beforeJoining: date < s.joined_on, gone: gone.get(date) ?? null, comes: comes.get(date) ?? [],
        inSession: date >= s.session_start && date <= s.session_end && (usual.has(c) || comes.has(date) || marks.length > 0),
      }
    }))
  }
  return { columns, weeks }
}

/** What stands on a day whose class takes place on another day, or not at all. */
export const goneText = (c: DayChange) => (c.state === 'moved' ? `Moved to ${dayMonth(c.to_day!)}` : c.state === 'waits' ? 'New day later' : 'Cancelled')
export const fromText = (day: string) => `Class of ${dayMonth(day)}`
