import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AdminRequestOut, DayOut, MyRequestsOut, RequestOut, StudentOut } from '../lib/types'
import { base, CLASS, fail, open, person, serve, SESSION } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const leave = (more: Partial<RequestOut> = {}): RequestOut => ({
  id: 12, kind: 'leave', status: 'waiting', reason: 'Family wedding', first_day: '2027-01-04', last_day: '2027-01-06', whole_days: true, classes: [],
  sent_at: '2026-12-28T04:00:00', sent_late: false, file: null, answer: null, answered_at: null, ...more,
})
const waiting = (more: Partial<AdminRequestOut> = {}): AdminRequestOut => ({
  ...leave(), answered_by: null, change_id: null,
  student: { id: 1, login_id: '115472', full_name: 'Asha Rai', photo_id: null, program: 'BIT', section: 'N', study_status: 'studying' }, ...more,
})
const student = (study_status: StudentOut['study_status']) => person('student', { student: { id: 1, study_status } as unknown as StudentOut })
const mine = (requests: RequestOut[]): MyRequestsOut => ({ requests, today: '2026-12-28', earliest: '2026-12-21' })
beforeEach(() => vi.unstubAllGlobals())

describe('Requests of a student', () => {
  it('asks for some classes of one day, and reads the answers', async () => {
    const sent = serve({
      ...base(student('studying')), 'GET /me/requests': mine([leave({ status: 'refused', answer: 'There is a test on that day', answered_at: '2026-12-28T05:00:00' })]),
      'GET /me/requests/classes': [{ offering_id: 7, subject_code: 'CSE 105', subject_name: 'Database', section_name: 'N', taken: true }, { offering_id: 8, subject_code: 'M 1', subject_name: 'Maths', section_name: 'N', taken: false }],
      'POST /me/requests/leave': mine([]),
    })
    open('/requests')
    expect(await find('heading', 'Leave, 4 Jan 2027 to 6 Jan 2027')).toBeVisible()
    expect(screen.getByText('Refused')).toBeVisible()
    expect(screen.getByText('There is a test on that day')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Take back' })).toBeNull() // answered
    await userEvent.click(screen.getByRole('button', { name: 'Ask for leave' }))
    await userEvent.click(screen.getByRole('radio', { name: 'Some classes of one day' }))
    await userEvent.type(screen.getByLabelText('Reason'), 'Doctor')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Choose at least one class.')
    await userEvent.click(await find('checkbox', 'Maths, section N'))
    expect(screen.queryByText(/marked “Sent late”/)).toBeNull()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Database, section N' })) // its attendance was taken
    expect(screen.getByText(/marked “Sent late”/)).toBeVisible()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Database, section N' }))
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    const form = sent.find((s) => s.path === '/me/requests/leave')!.body as FormData
    expect(Object.fromEntries(form.entries())).toEqual({ first_day: '2026-12-28', last_day: '2026-12-28', reason: 'Doctor', classes: '8' })
  })
  it('takes a waiting request back', async () => {
    const sent = serve({ ...base(student('studying')), 'GET /me/requests': mine([leave()]), 'POST /me/requests/12/take-back': mine([]) })
    open('/requests')
    await userEvent.click(await find('button', 'Take back'))
    await userEvent.click(within(await find('dialog', 'Take this request back?')).getByRole('button', { name: 'Take back' }))
    await waitFor(() => expect(sent.some((s) => s.path === '/me/requests/12/take-back')).toBe(true))
  })
  it('who has passed out only reads', async () => {
    serve({ ...base(student('passed_out')), 'GET /me/requests': mine([]) })
    open('/requests')
    expect(await screen.findByText('You have not asked for anything yet.', {}, { timeout: 5000 })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Ask for leave' })).toBeNull()
  })
})

describe('Requests for the admin', () => {
  const admin = person('admin')
  it('shows the number in the menu; refusing needs a reason, and the server’s reason is shown', async () => {
    let answered = false
    const sent = serve({ ...base(admin), 'GET /admin/requests/12': waiting({ sent_late: true }), 'GET /admin/requests': () => (answered ? [] : [waiting({ sent_late: true })]), 'POST /admin/requests/12/decision': () => (answered ? fail(409, 'Sita has refused this request already') : ((answered = true), waiting({ status: 'refused' }))) })
    open('/requests?open=12')
    await waitFor(() => expect(screen.getByRole('link', { name: /^Requests/ })).toHaveTextContent('Requests1'), { timeout: 5000 })
    const panel = within(await find('complementary', 'One request'))
    expect(await panel.findByText('Family wedding')).toBeVisible()
    expect(panel.getByText(/^Sent late: the class had already started/)).toBeVisible()
    await userEvent.click(panel.getByRole('button', { name: 'Refuse' }))
    const box = within(await find('dialog', 'Refuse this request?'))
    expect(box.getByLabelText('Why?')).toBeRequired()
    await userEvent.type(box.getByLabelText('Why?'), 'There is a test')
    await userEvent.click(box.getByRole('button', { name: 'Refuse' }))
    expect(await screen.findByText('No request is waiting.', {}, { timeout: 5000 })).toBeVisible()
    expect(sent.find((s) => s.path.endsWith('/decision'))!.body).toEqual({ approve: false, answer: 'There is a test' })
  })
  it('an answered request links to the change history, where the answer is reverted', async () => {
    const r = waiting({ status: 'approved', answered_by: 'Sita', answered_at: '2026-12-28T05:00:00', change_id: 77 })
    serve({ ...base(admin), 'GET /admin/requests': [r], 'GET /admin/requests/12': r })
    open('/requests?show=answered&open=12')
    expect(await find('link', 'Revert it in the change history')).toHaveAttribute('href', '/changes?open=77')
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
  })
  it('a teacher has no page Requests', async () => {
    serve(base(person('teacher')))
    open('/requests')
    expect(await find('link', /^Announcements/)).toBeVisible()
    expect(screen.queryByRole('link', { name: 'Requests' })).toBeNull()
  })
})

describe('Approved leave on the attendance sheet', () => {
  it('chooses absent for this student, keeps it with one click for the others, and stays changeable', async () => {
    const row = (id: number, name: string, on_leave: boolean): DayOut['students'][number] => ({ student_id: id, student_no: `S${id}`, full_name: name, status: null, study_status: 'studying', enrolled: true, correction: null, on_leave })
    const day: DayOut = { offering_id: 7, date: '2026-12-28', today: '2026-12-28', saved: false, taken_by: null, updated_at: null, can_edit: true, reason: null, students: [row(1, 'Asha Rai', true), row(2, 'Bina Rai', false)] } as DayOut
    const sent = serve({ ...base(person('teacher')), 'GET /offerings/7': { ...CLASS, academic_session: SESSION }, 'GET /offerings/7/attendance/day': day, 'PUT /offerings/7/attendance/day': day, 'GET /offerings/7/attendance': [], 'GET /offerings/7/attendance/summary': fail(404, 'x') })
    open('/classes/7/attendance')
    const asha = within(await find('radiogroup', 'Asha Rai'))
    expect(asha.getByRole('radio', { name: 'Absent' })).toBeChecked()
    expect(screen.getAllByText('Approved leave')).toHaveLength(1)
    expect(screen.queryByText('These changes are not saved yet.')).toBeNull() // nobody changed anything
    const save = screen.getByRole('button', { name: 'Save attendance' })
    expect(save).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Mark the others present' }))
    expect(asha.getByRole('radio', { name: 'Absent' })).toBeChecked()
    await userEvent.click(asha.getByRole('radio', { name: 'Late' })) // came anyway
    await userEvent.click(save)
    expect(sent.find((s) => s.method === 'PUT')!.body).toEqual({ date: '2026-12-28', records: [{ student_id: 1, status: 'LP' }, { student_id: 2, status: 'P' }] })
  })
})
