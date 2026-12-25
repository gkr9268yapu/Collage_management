/** Which academic session the pages show: the current one, or an earlier one the user picked. */
import { createContext, useContext, useState, type ReactNode } from 'react'
import { everything } from './access'
import { query } from './api'
import { useGet } from './data'
import { day, isoDay, toDay } from './format'
import { useMe } from './session'
import type { AcademicSessionOut } from './types'

interface Choice {
  sessions: AcademicSessionOut[]
  chosen: AcademicSessionOut | null // null = no current session (holiday between two sessions)
  param: string // for ?academic_session=
  choose: (id: number) => void
}
const Context = createContext<Choice>({ sessions: [], chosen: null, param: 'current', choose: () => {} })
export const useSessions = () => useContext(Context)

export function SessionsProvider({ children }: { children: ReactNode }) {
  const [id, choose] = useState<number | null>(null)
  const { data = [] } = useGet<AcademicSessionOut[]>(`/academic-sessions${query({ everything: everything(useMe()) })}`)
  const sessions = [...data].sort((a, b) => b.start_date.localeCompare(a.start_date))
  const chosen = sessions.find((s) => s.id === id) ?? sessions.find((s) => s.status === 'current') ?? null
  return <Context.Provider value={{ sessions, chosen, param: chosen ? String(chosen.id) : 'current', choose }}>{children}</Context.Provider>
}

/** Week 1 starts with the session's first day. Null before it starts and after it ends. */
export function weekOf(s: { start_date: string; end_date: string; weeks: number }, now = new Date()): number | null {
  const week = Math.floor((now.getTime() - toDay(s.start_date).getTime()) / (7 * 86_400_000)) + 1
  return week < 1 || now.getTime() > toDay(s.end_date).getTime() + 86_400_000 ? null : Math.min(week, s.weeks)
}

/** 1 to the session's last week, or to the last week that has work if that is later. */
export const weekList = (weeks: number, work: { week_no: number }[] = []) => Array.from({ length: Math.max(weeks, ...work.map((a) => a.week_no)) }, (_, i) => i + 1)

/** "Mon 7 Dec to Sun 13 Dec": the days of one week. The last week ends with the session. */
export function weekDays(s: { start_date: string; end_date: string; weeks: number }, week: number): string {
  const from = toDay(s.start_date)
  from.setDate(from.getDate() + 7 * (week - 1))
  const to = new Date(from)
  to.setDate(to.getDate() + 6)
  const last = week >= s.weeks || isoDay(to) > s.end_date ? s.end_date : isoDay(to)
  return isoDay(from) > s.end_date ? '' : `${day(isoDay(from))} to ${day(last)}`
}

export function SessionPicker() {
  const { sessions, chosen, choose } = useSessions()
  if (!sessions.length) return null
  return (
    <label className="session">
      <span>Session</span>
      <select value={chosen?.id ?? ''} onChange={(e) => choose(Number(e.target.value))}>
        {!chosen && <option value="">No current session</option>}
        {sessions.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}{s.status === 'current' ? '' : ` (${s.status})`}
          </option>
        ))}
      </select>
    </label>
  )
}
