/** The weeks of a session as rows, for the calendars of attendance. The app draws them the same way. */
import { isoDay, toDay } from './format'

export interface SchoolDay { date: string; mark: 'P' | 'LP' | 'A' | null; inSession: boolean; future: boolean; holiday: string | null; beforeJoining: boolean; leave: boolean }
interface Session {
  session_start: string; session_end: string; today: string; joined_on: string
  class_weekdays: number[]; holidays: { date: string; name: string }[]; days: { date: string; status: 'P' | 'LP' | 'A'; on_leave: boolean }[]
}

/** A week starts on the first class day after a day without class: Mon-Fri, or Sun-Thu. 1 = Monday, 7 = Sunday. */
export function weekColumns(weekdays: number[]): number[] {
  if (!weekdays.length) return [1, 2, 3, 4, 5]
  const has = new Set(weekdays)
  const first = [1, 2, 3, 4, 5, 6, 7].find((d) => has.has(d) && !has.has(d === 1 ? 7 : d - 1)) ?? 1
  return Array.from({ length: 7 }, (_, i) => ((first - 1 + i) % 7) + 1).filter((d) => has.has(d))
}

export function schoolWeeks(s: Session): { columns: number[]; weeks: SchoolDay[][] } {
  const columns = weekColumns(s.class_weekdays)
  const marks = new Map(s.days.map((d) => [d.date, d.status]))
  const leave = new Set(s.days.filter((d) => d.on_leave).map((d) => d.date)) // absent with an approved leave
  const holidays = new Map(s.holidays.map((h) => [h.date, h.name]))
  const first = columns[0]!
  const start = toDay(s.session_start)
  start.setDate(start.getDate() - (((start.getDay() || 7) - first + 7) % 7))
  const weeks: SchoolDay[][] = []
  for (; isoDay(start) <= s.session_end; start.setDate(start.getDate() + 7)) {
    weeks.push(columns.map((c) => {
      const d = new Date(start)
      d.setDate(d.getDate() + ((c - first + 7) % 7))
      const date = isoDay(d)
      return { date, mark: marks.get(date) ?? null, inSession: date >= s.session_start && date <= s.session_end, future: date > s.today, holiday: holidays.get(date) ?? null, beforeJoining: date < s.joined_on, leave: leave.has(date) }
    }))
  }
  return { columns, weeks }
}
