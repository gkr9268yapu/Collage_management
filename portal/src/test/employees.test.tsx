/** Stage 16: employees, leave, and the classes of a teacher on leave. */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { weekdayNames } from '../lib/format'
import type { DetailGroup, EmployeeChoices, EmployeeFull, EmployeeOut, EmployeesOut, LeaveBalance, LeaveBoard, LeaveFull, LeaveOut, LeavePreview, MyEmployeeOut, MyLeaveOut } from '../lib/types'
import { base, CLASS, fail, open, person, serve } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const menu = () => within(screen.getByRole('navigation', { name: 'Main menu' })).getAllByRole('link').map((x) => x.textContent)
const field = (key: string, label: string, value: string | null = null) => ({ key, label, column: key, kind: 'text' as const, max: 100, options: [], country: null, within: null, districts: {}, value })
const details = (pan: string | null = null): DetailGroup[] => [{ key: 'contact', title: 'Contact', fields: [field('address', 'Address', 'Patan'), field('contact_name', 'Emergency contact')] }, { key: 'papers', title: 'Papers', fields: [field('pan', 'PAN', pan)] }]
const GITA: EmployeeOut = { id: 40, login_id: 'E-1001', full_name: 'Gita Lama', photo_id: null, kind: 'other', position: 'Guard', department: 'Security', program: null, part_time: false, phone: null, email: null, state: 'working', last_day: null, is_active: true, waits_for_login: false, missing: ['Gender', 'PAN'] }
const TARA: EmployeeOut = { ...GITA, id: 41, login_id: 'T-1001', full_name: 'Tara Sen', kind: 'teacher', position: 'Lecturer', department: null, program: 'BIT' }
const full = (e: EmployeeOut, more: Partial<EmployeeFull> = {}): EmployeeFull => ({
  ...e, details: details('334455'), department_id: null, program_id: null, weekdays: null, usual_weekdays: [1, 2, 3, 4, 5], work_start: null, work_end: null, usual_start: '10:00:00', usual_end: '17:00:00', first_day: '2026-02-01', paid_days: null, college_paid_days: 12, left_reason: null,
  classes: e.kind === 'teacher' ? [CLASS] : [], tabs: e.kind === 'teacher' ? ['overview', 'timetable', 'leave'] : ['overview', 'leave'], may_change: true, why_not_leave: null, may_give_password: false, ...more,
})
const list = (employees: EmployeeOut[], more: Partial<EmployeesOut> = {}): EmployeesOut => ({ employees, total: employees.length, teachers: 1, others: 1, missing: 1, ...more })
const CHOICES: EmployeeChoices = { departments: [{ id: 3, name: 'Security', people: 1 }], programs: [{ id: 1, code: 'BIT', name: 'BIT' }], usual_weekdays: [1, 2, 3, 4, 5], usual_start: '10:00:00', usual_end: '17:00:00', details: details(), college_paid_days: 12 }
const HR = person('staff', { id: 30, levels: ['hr'] })
const FOUNDER = person('staff', { id: 31, levels: ['founder'], rights: ['see_employees', 'decide_leave', 'decide_section'] })

const BALANCE: LeaveBalance = { first: '2026-01-01', last: '2026-12-31', paid: 12, paid_used: 9, paid_waiting: 1, paid_left: 2, sick: 0, sick_used: 0, sick_waiting: 0, sick_left: 0, unpaid: 0 }
const LEAVE: LeaveOut = {
  id: 5, employee: { id: 41, login_id: 'T-1001', full_name: 'Tara Sen', photo_id: null }, employee_kind: 'teacher', position: 'Lecturer', part_time: false, status: 'waiting', asked_kind: 'paid', kind: null, first_day: '2027-01-07', last_day: '2027-01-11', part: 'day',
  days: 3, split: { paid: 0, sick: 0, unpaid: 0 }, reason: 'A wedding', sent_late: false, asked_at: '2026-12-30T05:00:00', asked_by: null, extra_reason: null, note: null, checked_by: null, checked_at: null, answer: null, answered_by: null, answered_at: null,
  may_take_back: false, may_check: false, may_undo_check: false, may_answer: false, why_not_answer: null, may_undo_answer: false,
}
const PLANS: LeaveFull['plans'] = [{ kind: 'paid', days: { paid: 2, sick: 0, unpaid: 1 }, enough: false }, { kind: 'unpaid', days: { paid: 0, sick: 0, unpaid: 3 }, enough: true }]
const one = (more: Partial<LeaveFull> = {}): LeaveFull => ({ ...LEAVE, balances: [BALANCE], plans: PLANS, classes: [{ offering_id: 7, for_day: '2027-01-07', day: '2027-01-07', start: '10:30:00', end: '11:30:00', subject: 'Database', section: 'BIT-N', substitute: null }], ...more })
const SENT = { status: 'sent', kind: 'paid', split: { paid: 2, sick: 0, unpaid: 1 }, checked_by: 'Hira Rai', checked_at: '2026-12-30T06:00:00', note: 'Please say yes' } as const
const posts = (sent: ReturnType<typeof serve>, path: string, method = 'POST') => sent.filter((s) => s.method === method && s.path === path).map((s) => s.body)
beforeEach(() => { window.scrollTo = vi.fn() })

it('names working days shortly', () => {
  expect([[1, 2, 3, 4, 5], [7, 1, 2, 3, 4, 5], [1, 7], [2, 4, 6], [3]].map(weekdayNames)).toEqual(['Mon to Fri', 'Sun to Fri', 'Sun, Mon', 'Tue, Thu, Sat', 'Wed'])
})

describe('Employees', () => {
  const routes = { ...base(HR), 'GET /employees': list([TARA]), 'GET /employees/choices': CHOICES, 'GET /leave': { check: [], now: [], coming: [], sent: [] } }
  it('HR finds both lists, filters them, and keeps the filters in the address', async () => {
    const sent = serve({ ...routes, 'GET /employees': (s: { path: string }) => list(s.path.includes('kind=other') ? [GITA] : [TARA]) })
    open('/employees')
    expect(await find('link', 'Tara Sen')).toHaveAttribute('href', '/employees/41')
    expect(menu()).toEqual(['Home', 'Notices', 'Employees', 'Today', 'Missing records', 'Leave', 'Salary', 'QR screen', 'Change history', 'My times', 'My leave', 'My salary', 'Settings'])
    await userEvent.click(screen.getByRole('tab', { name: /Other employees/ }))
    expect(await find('link', 'Gita Lama')).toBeVisible()
    await userEvent.selectOptions(screen.getByLabelText('Department'), 'Security')
    await userEvent.selectOptions(screen.getByLabelText('Time'), 'Part time')
    await waitFor(() => expect(sent.at(-1)!.path).toBe('/employees?kind=other&department_id=3&part_time=true&show=working&limit=50&offset=0'))
    await userEvent.selectOptions(screen.getByLabelText('Show'), 'Details missing')
    expect(await screen.findByText('Gender, PAN')).toBeVisible()
  })
  it('adds an employee and shows the first password once', async () => {
    const sent = serve({ ...routes, 'POST /employees': { employee: full(GITA), temporary_password: 'abc-123', temporary_password_expires_at: '2027-01-07T05:00:00' } })
    open('/employees')
    await userEvent.click(await find('button', 'Add an employee'))
    const box = within(await find('dialog', 'Add an employee'))
    await userEvent.selectOptions(await box.findByLabelText('What kind?'), 'Other employee')
    expect(box.queryByLabelText('Program')).toBeNull()
    await userEvent.type(box.getByLabelText('Full name'), 'Gita Lama')
    await userEvent.selectOptions(box.getByLabelText('Department'), 'Security')
    await userEvent.selectOptions(box.getByLabelText('Full or part time'), 'Full time')
    await userEvent.click(box.getByRole('button', { name: 'Sun' })); await userEvent.click(box.getByRole('button', { name: 'Mon' }))
    await userEvent.click(box.getByRole('button', { name: 'Add' }))
    expect(await screen.findByText('abc-123')).toBeVisible()
    expect(posts(sent, '/employees')).toEqual([{ kind: 'other', full_name: 'Gita Lama', position: null, department_id: 3, part_time: false, first_day: null, paid_days: null, weekdays: [1, 7], work_start: null, work_end: null, details: { address: null } }].map((b) => ({ ...b, details: expect.anything() })))
  })
  it('sends only what changes', async () => {
    const sent = serve({ ...routes, 'GET /employees/41': full(TARA), 'PATCH /employees/41': full(TARA) })
    open('/employees/41')
    await userEvent.click(await find('button', 'Edit'))
    const box = within(await find('dialog', 'Edit Tara Sen'))
    await userEvent.type(await box.findByLabelText('Paid leave days a year'), '6.5')
    await userEvent.click(box.getByText('Papers'))
    await userEvent.clear(box.getByLabelText('PAN'))
    await userEvent.click(box.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(posts(sent, '/employees/41', 'PATCH')).toEqual([{ paid_days: 6.5, details: { pan: null } }]))
  })
  it('one employee has tabs, and the way back leads to the same list', async () => {
    serve({ ...routes, 'GET /employees/41': full(TARA), 'GET /employees/41/leave': { part_time: false, balance: BALANCE, leaves: [{ ...LEAVE, ...SENT }] } })
    open('/employees?find=tara')
    await userEvent.click(await find('link', 'Tara Sen'))
    expect(await find('heading', 'Tara Sen')).toBeVisible()
    expect(screen.getByText('334455')).toBeVisible()
    expect(screen.getByText('Mon to Fri')).toBeVisible()
    await userEvent.click(screen.getByRole('tab', { name: 'Leave' }))
    expect(await find('link', '7 Jan 2027 to 11 Jan 2027')).toHaveAttribute('href', '/leave?open=5')
    expect(screen.getByText('2 paid, 1 with deduction')).toBeVisible()
  })
  it('marks somebody as left, after showing the classes', async () => {
    const sent = serve({ ...routes, 'GET /employees/41': full(TARA), 'GET /employees/41/leaving': { closes_now: false, classes: [CLASS] }, 'POST /employees/41/left': full(TARA, { state: 'leaving', last_day: '2027-01-31' }) })
    open('/employees/41')
    await userEvent.click(await find('button', 'Left the college'))
    const box = within(await find('dialog', 'Tara Sen leaves the college'))
    expect(await box.findByText('1 class needs another teacher.')).toBeVisible()
    await userEvent.clear(box.getByLabelText('Last day')); await userEvent.type(box.getByLabelText('Last day'), '2027-01-31')
    await userEvent.type(box.getByLabelText('Reason'), 'New work')
    await userEvent.click(box.getByRole('button', { name: 'Mark as left' }))
    await waitFor(() => expect(posts(sent, '/employees/41/left')).toEqual([{ last_day: '2027-01-31', reason: 'New work' }]))
  })
  it('brings somebody back', async () => {
    const sent = serve({ ...routes, 'GET /employees/40': full(GITA, { state: 'left', last_day: '2026-12-01', left_reason: 'Moved away' }), 'POST /employees/40/back': full(GITA) })
    open('/employees/40')
    expect(await screen.findByText(/Left the college. The last day was 1 Dec 2026/)).toBeVisible()
    await userEvent.click(await find('button', 'Bring back'))
    await userEvent.click(within(await find('dialog', 'Bring Gita Lama back?')).getByRole('button', { name: 'Bring back' }))
    await waitFor(() => expect(posts(sent, '/employees/40/back')).toHaveLength(1))
  })
  it('who only looks has no buttons, and the admin sees one teacher without leave', async () => {
    const page = (serve({ ...routes, ...base(FOUNDER) }), open('/employees'))
    expect(await find('link', 'Tara Sen')).toBeVisible()
    expect(screen.queryByRole('button', { name: /Add|Import|Departments/ })).toBeNull()
    page.unmount()
    serve({ ...base(person('admin')), 'GET /employees/41': full(TARA, { tabs: ['overview', 'timetable'], may_change: false, details: details().slice(0, 1) }) })
    open('/employees/41')
    expect(await find('tab', 'Timetable')).toBeVisible()
    expect(screen.queryByRole('tab', { name: 'Leave' })).toBeNull()
    expect(screen.queryByText('Paid leave days')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
  })
  it('changes the departments', async () => {
    const sent = serve({ ...routes, 'GET /departments': CHOICES.departments, 'PUT /departments': [] })
    open('/employees')
    await userEvent.click(await find('button', 'Departments'))
    const box = within(await find('dialog', 'Departments'))
    await userEvent.click(await box.findByRole('button', { name: 'Add a department' }))
    await userEvent.type(box.getByLabelText('Department 2'), 'IT')
    await userEvent.click(box.getByRole('button', { name: 'Save the departments' }))
    await waitFor(() => expect(posts(sent, '/departments', 'PUT')).toEqual([{ departments: [{ id: 3, name: 'Security' }, { id: null, name: 'IT' }] }]))
  })
})

describe('My leave', () => {
  const mine: MyLeaveOut = { part_time: false, kinds: ['paid', 'unpaid'], balance: BALANCE, leaves: [{ ...LEAVE, may_take_back: true }], why_not_ask: null }
  const preview: LeavePreview = { days: 3, dates: [], plans: PLANS, classes: 2, late: false, problem: null }
  const me = person('teacher', { id: 41 })
  it('shows the paid days, counts the days at once, and asks', async () => {
    const sent = serve({ ...base(me), 'GET /me/leave': mine, 'POST /me/leave/preview': preview, 'POST /me/leave': mine })
    open('/my-leave')
    expect(await screen.findByText('+ 1 waiting')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Ask for leave' }))
    const box = within(await find('dialog', 'Ask for leave'))
    await userEvent.clear(box.getByLabelText('First day')); await userEvent.type(box.getByLabelText('First day'), '2027-01-07')
    await userEvent.clear(box.getByLabelText('Last day')); await userEvent.type(box.getByLabelText('Last day'), '2027-01-11')
    expect(await box.findByText('Thu 7 Jan to Mon 11 Jan: 3 leave days')).toBeVisible()
    await userEvent.click(box.getByRole('radio', { name: /^Paid leave/ }))
    expect(box.getByText(/Your paid days are not enough. 2 paid, 1 with deduction/)).toBeVisible()
    await userEvent.type(box.getByLabelText('Reason'), 'A wedding')
    await userEvent.click(box.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(posts(sent, '/me/leave')).toEqual([{ first_day: '2027-01-07', last_day: '2027-01-11', part: 'day', kind: 'paid', reason: 'A wedding' }]))
  })
  it('half a day has one date; a problem stops the button; part time has no kind', async () => {
    serve({ ...base(me), 'GET /me/leave': { ...mine, part_time: true, balance: null, leaves: [] }, 'POST /me/leave/preview': { ...preview, plans: [], problem: 'These are free days or holidays, so no leave is needed' } })
    open('/my-leave')
    expect(await screen.findByText(/You work part time/)).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Ask for leave' }))
    const box = within(await find('dialog', 'Ask for leave'))
    await userEvent.click(box.getByRole('radio', { name: 'Second half' }))
    expect(box.queryByLabelText('Last day')).toBeNull()
    expect(await box.findByText(/no leave is needed/)).toBeVisible()
    expect(box.queryByText('Kind of leave')).toBeNull()
    expect(box.getByRole('button', { name: 'Send' })).toBeDisabled()
  })
  it('takes a leave back', async () => {
    const sent = serve({ ...base(me), 'GET /me/leave': mine, 'POST /me/leave/5/take-back': mine })
    open('/my-leave')
    await userEvent.click(await find('button', 'Take back'))
    await userEvent.click(within(await find('dialog', 'Take this leave back?')).getByRole('button', { name: 'Take back' }))
    await waitFor(() => expect(posts(sent, '/me/leave/5/take-back')).toHaveLength(1))
  })
})

describe('HR checks leave', () => {
  const board: LeaveBoard = { check: [LEAVE], now: [], coming: [], sent: [] }
  const routes = { ...base(HR), 'GET /leave': board }
  it('chooses the kind, writes why more days are paid, and sends it on', async () => {
    const sent = serve({ ...routes, 'GET /leave/5': one({ may_check: true }), 'POST /leave/5/send': one(SENT) })
    open('/leave')
    await userEvent.click(await find('button', /Open the leave of Tara Sen/))
    const panel = within(await find('complementary', 'One leave'))
    expect(await panel.findByText('9 used of 12, 2 left, 1 more wait for approval')).toBeVisible()
    expect(panel.getByText('1 class on these days')).toBeVisible()
    expect(panel.getByRole('radio', { name: /^Paid leave/ })).toBeChecked()
    expect(menu()).toContain('Leave1')
    expect(panel.queryByRole('button', { name: 'Refuse' })).toBeNull()
    await userEvent.type(panel.getByLabelText('Reason to allow more than 12 paid days'), 'Worked in the holidays')
    await userEvent.type(panel.getByLabelText(/^Note for the person/), 'Please say yes')
    await userEvent.click(panel.getByRole('button', { name: 'Send for approval' }))
    await waitFor(() => expect(posts(sent, '/leave/5/send')).toEqual([{ kind: 'paid', extra_reason: 'Worked in the holidays', note: 'Please say yes' }]))
  })
  it('no paid days left: with deduction is chosen, paid needs a reason', async () => {
    serve({ ...routes, 'GET /leave/5': one({ may_check: true, plans: [{ ...PLANS[0]!, days: { paid: 0, sick: 0, unpaid: 3 } }, PLANS[1]!] }) })
    open('/leave?open=5')
    expect(await find('radio', /^Leave with deduction/)).toBeChecked()
    await userEvent.click(screen.getByRole('radio', { name: /^Paid leave/ }))
    expect(screen.getByText(/All 12 paid days are used/)).toBeVisible()
    expect(screen.getByLabelText('Reason to allow more than 12 paid days')).toBeRequired()
  })
  it('takes back what was sent by mistake, and the founder only looks', async () => {
    const sent = serve({ ...routes, 'GET /leave/5': one({ ...SENT, may_undo_check: true }), 'POST /leave/5/undo': one() })
    const page = open('/leave?open=5')
    await userEvent.click(await find('button', 'Undo: not for approval yet'))
    await waitFor(() => expect(posts(sent, '/leave/5/undo')).toHaveLength(1))
    page.unmount()
    serve({ ...base(FOUNDER), 'GET /leave': board, 'GET /leave/5': one() })
    open('/leave?open=5')
    expect(await screen.findByText('HR checks this first.')).toBeVisible()
    expect(screen.queryByRole('button', { name: /Write a leave|Send for approval/ })).toBeNull()
  })
  it('writes a leave for a guard', async () => {
    const sent = serve({ ...routes, 'GET /employees': list([GITA]), 'POST /employees/40/leave/preview': { days: 1, dates: [], plans: [{ kind: 'paid', days: { paid: 1, sick: 0, unpaid: 0 }, enough: true }], classes: 0, late: false, problem: null }, 'POST /leave': one(SENT) })
    open('/leave')
    await userEvent.click(await find('button', 'Write a leave'))
    await userEvent.click(await find('button', 'Gita Lama'))
    const box = within(await find('dialog', 'Write a leave for Gita Lama'))
    await userEvent.click(await box.findByRole('radio', { name: /^Paid leave/ }))
    await userEvent.type(box.getByLabelText('Reason'), 'Ill')
    await userEvent.type(box.getByLabelText('Reason'), ', called at 7')
    await userEvent.click(box.getByRole('button', { name: 'Send for approval' }))
    await waitFor(() => expect(posts(sent, '/leave')).toEqual([expect.objectContaining({ employee_id: 40, kind: 'paid', reason: 'Ill, called at 7', extra_reason: null, note: null })]))
  })
})

describe('answering leave', () => {
  const list_ = { ...LEAVE, ...SENT, may_answer: true }
  const routes = { ...base(FOUNDER), 'GET /approvals': [], 'GET /leave-approvals': [list_], 'GET /leave': { check: [], now: [], coming: [], sent: [] } }
  it('the founder switches to the leave of employees and approves', async () => {
    const sent = serve({ ...routes, 'GET /leave-approvals/5': one({ ...SENT, may_answer: true }), 'POST /leave-approvals/5/decision': one({ ...SENT, status: 'approved' }) })
    open('/approvals')
    await userEvent.click(await find('radio', 'Leave'))
    await userEvent.click(await find('button', /Open the leave of Tara Sen/))
    const panel = within(await find('complementary', 'One leave'))
    expect(await panel.findByText('Please say yes')).toBeVisible()
    expect(menu()).toContain('Approvals1')
    await userEvent.click(panel.getByRole('button', { name: 'Approve' }))
    const box = within(await find('dialog', 'Approve this leave?'))
    expect(box.getByText(/2 paid, 1 with deduction. The admin chooses a substitute for 1 class./)).toBeVisible()
    await userEvent.click(box.getByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(posts(sent, '/leave-approvals/5/decision')).toEqual([{ approve: true, answer: null }]))
    expect(await screen.findByText('Approved. Tara Sen gets a notification')).toBeVisible()
  })
  it('management with only this tick sees only leave; refusing needs a reason', async () => {
    serve({ ...routes, ...base(person('staff', { levels: ['management'], rights: ['decide_leave'] })), 'GET /leave-approvals/5': one({ ...SENT, may_answer: true }) })
    open('/approvals?open=5')
    await userEvent.click(await find('button', 'Refuse'))
    expect(screen.queryByRole('radio', { name: 'Students' })).toBeNull()
    expect(within(await find('dialog', 'Refuse this leave?')).getByLabelText('Why?')).toBeRequired()
    expect(menu()).toEqual(['Home', 'Notices', 'Today', 'Missing records', 'Approvals1', 'Change history', 'My times', 'My leave', 'My salary', 'Settings'])
  })
  it('says why somebody can’t answer', async () => {
    serve({ ...routes, 'GET /leave-approvals/5': one({ ...SENT, why_not_answer: 'You checked this leave yourself, so somebody else answers it' }) })
    open('/approvals?list=leave&open=5')
    expect(await screen.findByText(/You checked this leave yourself/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
  })
  it('takes the answer back, or corrects the days', async () => {
    const sent = serve({ ...routes, 'GET /leave-approvals/5': one({ ...SENT, status: 'approved', answered_by: 'Asha Rai', answered_at: '2026-12-30T07:00:00', may_undo_answer: true }), 'POST /leave-approvals/5/days': one(), 'POST /leave-approvals/5/undo': one() })
    open('/approvals?list=leave&show=answered&open=5')
    await userEvent.click(await find('button', 'Correct the days'))
    const box = within(await find('dialog', 'Correct the days'))
    await userEvent.clear(box.getByLabelText('Last day')); await userEvent.type(box.getByLabelText('Last day'), '2027-01-08')
    await userEvent.click(box.getByRole('button', { name: 'Save the days' }))
    await waitFor(() => expect(posts(sent, '/leave-approvals/5/days')).toEqual([{ first_day: '2027-01-07', last_day: '2027-01-08', part: 'day' }]))
    await userEvent.click(await find('button', 'Take the answer back'))
    await userEvent.click(within(await find('dialog', 'Take your answer back?')).getByRole('button', { name: 'Take back' }))
    await waitFor(() => expect(posts(sent, '/leave-approvals/5/undo')).toHaveLength(1))
  })
  it('stands on the home page of who approves', async () => {
    serve({ ...routes, 'GET /approvals/board': fail(404, 'x') })
    open('/')
    expect(await find('link', 'Answer')).toHaveAttribute('href', '/approvals?list=leave&open=5')
  })
})

describe('the classes of a teacher on leave', () => {
  it('one click chooses them in Class control, and “Another teacher” is chosen already', async () => {
    const m = { offering_id: 7, for_day: '2027-01-07', day: '2027-01-07', start: '10:30:00', end: '11:30:00', room: '204', state: 'usual' as const, holiday: null, reason: null, subject: CLASS.subject, program: 'BIT', section: CLASS.section, session_id: 5, session_status: 'current', teachers: CLASS.teachers, substitute: null, substitute_change_id: null, change_id: null, usual_start: '10:30:00', usual_end: '11:30:00', usual_room: '204', saved: false, leave: 'waiting' as const }
    const sent = serve({
      ...base(person('admin')), 'GET /class-control/leaves': [{ leave_id: 5, teacher: CLASS.teachers[0], first_day: '2027-01-07', last_day: '2027-01-07', part: 'day', confirmed: false, classes: [m] }],
      'GET /class-control': (s: { path: string }) => ({ day: s.path.includes('2027-01-07') ? '2027-01-07' : '2026-12-30', today: '2026-12-30', holiday: null, classes: s.path.includes('2027-01-07') ? [m] : [] }),
      'GET /class-control/record': { waiting: [], decisions: [], more: false }, 'GET /timetable/choices': fail(404, 'x'), 'POST /class-control/free-teachers': [],
    })
    open('/class-control')
    await userEvent.click(await find('button', 'Choose this class'))
    expect(await find('heading', '1 class chosen')).toBeVisible()
    expect(screen.getByRole('radio', { name: /^Another teacher takes it/ })).toBeChecked()
    expect(screen.getAllByText('Leave not confirmed')).toHaveLength(2)
    expect(posts(sent, '/me/notifications/opened')).toContainEqual({ page: 'class_control', ids: null })
  })
  it('says when the list did not load, and shows nothing when nobody is on leave', async () => {
    let down = true
    serve({
      ...base(person('admin')), 'GET /class-control/leaves': () => (down ? fail(400, 'The server is busy') : []), 'GET /class-control': { day: '2026-12-30', today: '2026-12-30', holiday: null, classes: [] },
      'GET /class-control/record': { waiting: [], decisions: [], more: false }, 'GET /timetable/choices': fail(404, 'x'),
    })
    open('/class-control')
    expect(await find('heading', 'Teachers on leave')).toBeVisible()
    expect(await screen.findByText('The server is busy')).toBeVisible()
    down = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Teachers on leave' })).toBeNull())
  })
})

describe('My profile of an employee', () => {
  const work: MyEmployeeOut = { details: details('334455'), may_change: ['phone', 'address', 'contact_name'], position: 'Lecturer', department: null, program: 'BIT', part_time: false, weekdays: [1, 2, 3, 4, 5], work_start: '10:00:00', work_end: '17:00:00', first_day: '2026-02-01', last_day: null }
  it('reads everything, and changes only address and emergency contact', async () => {
    const sent = serve({ ...base(person('teacher', { id: 41 })), 'GET /me/employee': work, 'PUT /me/employee': work })
    open('/profile')
    expect(await screen.findByText('334455')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Edit address and emergency contact' }))
    const box = within(await find('dialog', 'Address and emergency contact'))
    expect(box.queryByLabelText('PAN')).toBeNull()
    await userEvent.type(box.getByLabelText('Emergency contact'), 'Maya')
    await userEvent.click(box.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(posts(sent, '/me/employee', 'PUT')).toEqual([{ details: { contact_name: 'Maya' } }]))
  })
})
