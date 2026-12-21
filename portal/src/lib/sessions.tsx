/** Which academic session the pages show: the current one, or an earlier one the user picked. */
import { createContext, useContext, useState, type ReactNode } from 'react'
import { useGet } from './data'
import { toDay } from './format'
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
  const { data = [] } = useGet<AcademicSessionOut[]>('/academic-sessions')
  const sessions = [...data].sort((a, b) => b.start_date.localeCompare(a.start_date))
  const chosen = sessions.find((s) => s.id === id) ?? sessions.find((s) => s.status === 'current') ?? null
  return <Context.Provider value={{ sessions, chosen, param: chosen ? String(chosen.id) : 'current', choose }}>{children}</Context.Provider>
}

/** Week 1 starts with the session's first day. Null before it starts and after it ends. */
export function weekOf(s: { start_date: string; end_date: string; weeks: number }, now = new Date()): number | null {
  const week = Math.floor((now.getTime() - toDay(s.start_date).getTime()) / (7 * 86_400_000)) + 1
  return week < 1 || now.getTime() > toDay(s.end_date).getTime() + 86_400_000 ? null : Math.min(week, s.weeks)
}

export function SessionPicker({ dark }: { dark?: boolean }) {
  const { sessions, chosen, choose } = useSessions()
  if (!sessions.length) return null
  return (
    <label className={dark ? 'session dark' : 'session'}>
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
