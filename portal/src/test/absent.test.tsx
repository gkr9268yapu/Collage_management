import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AbsentDay, AbsentStudent } from '../lib/types'
import { base, fail, open, person, serve } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const student = (more: Partial<AbsentStudent> = {}): AbsentStudent => ({
  id: 21, login_id: '115473', full_name: 'Bikash Lama', program: 'BIT', section: 'N', phones: [{ who: 'Mobile', phone: '984-1000111' }, { who: 'Ram Lama, Father', phone: '9800000002' }],
  missed: [{ subject: 'Database', section: 'N', leave: 'none' }, { subject: 'Maths', section: 'N', leave: 'refused' }], state: 'to_call', call: null, earlier: [], why_not: null, ...more,
})
const WAITS = student({ id: 22, login_id: '115474', full_name: 'Chandra Gurung', phones: [], missed: [{ subject: 'Maths', section: 'N', leave: 'waiting' }], state: 'leave_waits' })
const TOLD = { result: 'reason' as const, reason: 'Is ill', called_by: 'Rina Desk', called_at: '2026-12-28T05:00:00' }
const CALLED = student({ id: 23, login_id: '115475', full_name: 'Deepa Shrestha', state: 'called', call: TOLD, earlier: [{ ...TOLD, result: 'no_answer', reason: null }] })
const day = (students: AbsentStudent[], more: Partial<AbsentDay> = {}): AbsentDay => ({ day: '2026-12-28', today: '2026-12-28', classes_taken: 3, classes_total: 8, students, ...more })
const desk = person('staff', { levels: ['reception'], full_name: 'Rina Desk' })
beforeEach(() => vi.unstubAllGlobals())

describe('Absent today', () => {
  it('Reception finds it on the home page, and has nothing else', async () => {
    serve({ ...base(desk), 'GET /absent': day([]) })
    open('/')
    await userEvent.click(await find('link', 'Open Absent today'))
    expect(await screen.findByText('Nobody to call.')).toBeVisible() // first: Home has the same heading
    expect(await find('heading', 'Absent today')).toBeVisible()
    expect(screen.getByText(/^3 of 8 classes have taken attendance/)).toBeVisible()
    expect(within(screen.getAllByRole('navigation')[0]!).getAllByRole('link').map((x) => x.textContent)).toEqual(['Home', 'Notices', 'Absent today', 'My times', 'My leave', 'My salary', 'Settings'])
  })
  it('calls a student and writes the reason', async () => {
    let list = [student(), WAITS, CALLED]
    const sent = serve({ ...base(desk), 'GET /absent': () => day(list), 'PUT /absent/21/call': () => { list = [student({ state: 'called', call: TOLD }), WAITS, CALLED]; return day(list) } })
    open('/absent')
    expect(await find('tab', 'To call (1)')).toBeVisible()
    expect(screen.queryByText('Chandra Gurung')).toBeNull() // the leave waits: another list
    await userEvent.click(screen.getByRole('button', { name: 'Bikash Lama' }))
    const panel = within(await find('complementary', 'One student'))
    expect(panel.getByRole('link', { name: '984-1000111' })).toHaveAttribute('href', 'tel:9841000111')
    expect(panel.getByText('Ram Lama, Father')).toBeVisible()
    expect(panel.getByText('Leave refused')).toBeVisible()
    expect(panel.queryByRole('link', { name: 'Bikash Lama' })).toBeNull() // no page of the student for Reception
    expect(panel.getByRole('button', { name: 'Save the reason' })).toBeDisabled()
    await userEvent.type(panel.getByLabelText('Why was the student absent?'), 'Is ill')
    await userEvent.click(panel.getByRole('button', { name: 'Save the reason' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ day: '2026-12-28', correct: false, result: 'reason', reason: 'Is ill' }))
    expect(await find('tab', 'Called (2)')).toBeVisible()
    expect(await panel.findByRole('button', { name: 'Correct it' })).toBeVisible()
  })
  it('no answer; a half-written reason is not lost when another student is opened', async () => {
    const other = student({ id: 24, login_id: '115476', full_name: 'Elina Thapa' })
    const sent = serve({ ...base(desk), 'GET /absent': day([student(), other]), 'PUT /absent/24/call': fail(409, 'Sita Desk has written a result for Elina Thapa already') })
    open('/absent')
    await userEvent.click(await find('button', 'Bikash Lama'))
    await userEvent.type(screen.getByLabelText('Why was the student absent?'), 'At the doc')
    await userEvent.click(screen.getByRole('button', { name: 'Elina Thapa' }))
    expect(screen.getByLabelText('Why was the student absent?')).toHaveValue('')
    await userEvent.click(screen.getByRole('button', { name: 'No answer' }))
    expect(await screen.findByText('Sita Desk has written a result for Elina Thapa already')).toBeVisible()
    expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ day: '2026-12-28', correct: false, result: 'no_answer', reason: null })
    await userEvent.click(screen.getByRole('button', { name: 'Bikash Lama' }))
    expect(screen.getByLabelText('Why was the student absent?')).toHaveValue('At the doc')
  })
  it('while a leave request waits, nobody calls', async () => {
    serve({ ...base(desk), 'GET /absent': day([WAITS]) })
    open('/absent?show=leave_waits')
    await userEvent.click(await find('button', 'Chandra Gurung'))
    expect(screen.getByText('The leave request still waits for the admin. Do not call yet.')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'No answer' })).toBeNull()
    expect(screen.getByText('No phone number is saved for this student.')).toBeVisible()
  })
  it('corrects a result, and removes one written for the wrong student', async () => {
    const sent = serve({ ...base(desk), 'GET /absent': day([CALLED]), 'PUT /absent/23/call': day([CALLED]), 'DELETE /absent/23/call': day([]) })
    open('/absent?show=called&open=23')
    expect(await find('heading', 'Written before')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Correct it' }))
    const box = screen.getByLabelText('Why was the student absent?')
    expect(box).toHaveValue('Is ill')
    await userEvent.type(box, ' until Friday')
    await userEvent.click(screen.getByRole('button', { name: 'Save the reason' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ day: '2026-12-28', correct: true, result: 'reason', reason: 'Is ill until Friday' }))
    await userEvent.click(await find('button', 'Written for the wrong student'))
    await userEvent.click(within(await find('dialog', 'Remove this result?')).getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(sent.some((s) => s.method === 'DELETE' && s.path === '/absent/23/call?day=2026-12-28')).toBe(true))
  })
  it('the admin opens an earlier day, and the page of the student', async () => {
    const old = { ...CALLED, missed: [], why_not: 'Asha wrote this as Admin, so it stays' }
    serve({ ...base(person('admin')), 'GET /absent?day=2026-12-21': day([old], { day: '2026-12-21' }), 'GET /absent': day([]) })
    open('/absent?day=2026-12-21&show=called&open=23')
    expect(await find('heading', 'Absent on Monday 21 December')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Deepa Shrestha' })).toHaveAttribute('href', '/students/23')
    expect(screen.getByText('Asha wrote this as Admin, so it stays.')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Correct it' })).toBeNull()
    expect(screen.getByText(/^Not absent without leave any more/)).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Today' }))
    expect(await find('heading', 'Absent today')).toBeVisible()
  })
  it('a teacher has no such page', async () => {
    serve(base(person('teacher')))
    open('/absent')
    expect(await screen.findByText(/This page does not exist/, {}, { timeout: 5000 })).toBeVisible()
  })
})
