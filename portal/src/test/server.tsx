/** A pretend college server for the page tests: answers by "GET /path", and remembers what was sent. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'
import { App } from '../App'
import { setToken } from '../lib/api'
import { AuthProvider } from '../lib/session'
import type { MeOut, OfferingOut, Result, ScoreOut } from '../lib/types'
import { FeedbackProvider } from '../ui/feedback'

export interface Sent { method: string; path: string; body: unknown; auth: string | null }
type Reply = unknown | ((s: Sent) => unknown)
/** Give this back to answer with an error. */
export const fail = (status: number, detail: unknown) => ({ __status: status, detail })

export function serve(routes: Record<string, Reply>) {
  const sent: Sent[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = String(url).replace('/api/v1', '')
    const headers = (init.headers ?? {}) as Record<string, string>
    const s: Sent = { method: init.method ?? 'GET', path, body: typeof init.body === 'string' ? JSON.parse(init.body) : init.body, auth: headers.Authorization ?? null }
    sent.push(s)
    const key = [`${s.method} ${path}`, `${s.method} ${path.split('?')[0]}`].find((k) => k in routes)
    const reply = key === undefined ? fail(404, `no answer for ${s.method} ${path}`) : routes[key]
    const data = typeof reply === 'function' ? reply(s) : reply
    const status = (data as { __status?: number } | null)?.__status ?? 200
    const total = Array.isArray(data) ? String(data.length) : ''
    return new Response(data === undefined ? null : JSON.stringify(status === 200 ? data : { detail: (data as { detail: unknown }).detail }), { status: data === undefined ? 204 : status, headers: { 'X-Total-Count': total } })
  }))
  return sent
}

export const person = (role: string, more: Partial<MeOut> = {}): MeOut => ({
  id: role === 'teacher' ? 9 : 1, role, login_id: '115472', full_name: 'Asha Rai', email: null, phone: null, photo_id: null, must_change_password: false, student: null, teacher: null, job_title: null, levels: role === 'admin' ? ['admin'] : [], rights: [], head: null, email_step: false, ...more,
})
export const SESSION = { id: 5, name: 'Nov-Dec 2026', status: 'current', weeks: 8, start_date: '2026-11-09', end_date: '2027-01-01', class_weekdays: [1, 2, 3, 4, 5], holidays: [], class_days: 40 }
export const CLASS: OfferingOut = {
  id: 7, program: { id: 1, code: 'BIT', name: 'BIT' }, subject: { id: 2, code: 'CSE 105', name: 'Database Management Systems' }, section: { id: 3, name: 'N', batch_year: null },
  academic_session: SESSION, teachers: [{ id: 9, login_id: 'T1', full_name: 'Hari Thapa', photo_id: null }], attendance_max_marks: null,
}
export const RESULT: Result = { status: 'missing', submitted_at: null, late_days: 0, marks: null, penalty_percent: 0, penalty_waived: false, waive_reason: null, final_marks: null, feedback: null, outside_app: false, correction: null, returned: false, return_note: null }
export const SCORE: ScoreOut = { days: 20, present: 18, late: 1, absent: 1, late_as_absent: 0, class_days: 40, points: 19, percent: 47.5, marks: null }

/** What every page of the portal asks for. */
export const base = (me: MeOut): Record<string, Reply> => ({
  'POST /auth/web/refresh': { access_token: 'token-1', expires_in: 900, user: me },
  'GET /me': me, 'GET /academic-sessions': [SESSION], 'GET /announcements': [], 'GET /notices/chat': { unread: 0, last_text: null, last_at: null, can_write: null }, 'GET /me/notifications/unread': { unread: 0 }, 'GET /me/home': { coming_up: [], questions: [], work: [], classes_today: [], classes_total: 0, classes_taken: 0 },
})

export function open(path: string) {
  setToken(null)
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={cache}><MemoryRouter initialEntries={[path]}><FeedbackProvider><AuthProvider><App /></AuthProvider></FeedbackProvider></MemoryRouter></QueryClientProvider>,
  )
}
