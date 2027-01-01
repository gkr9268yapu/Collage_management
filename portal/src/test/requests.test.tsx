import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AdminRequestOut, ApprovalsBoardOut, DayOut, MyRequestsOut, RequestOut, SectionMoves, StudentOut } from '../lib/types'
import { base, CLASS, fail, open, person, serve, SESSION } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const leave = (more: Partial<RequestOut> = {}): RequestOut => ({
  id: 12, kind: 'leave', status: 'waiting', reason: 'Family wedding', first_day: '2027-01-04', last_day: '2027-01-06', whole_days: true, classes: [],
  sent_at: '2026-12-28T04:00:00', sent_late: false, file: null, answer: null, answered_at: null, from_section: null, to_section: null, takes_effect: null, by_office: false, advice: null, started: false, ...more,
})
const waiting = (more: Partial<AdminRequestOut> = {}): AdminRequestOut => ({
  ...leave(), answered_by: null, change_id: null, asked_by: null, checked_by: null, checked_at: null, to_section_id: null, marks_rule: null, breaks: null, why_not: null,
  student: { id: 1, login_id: '115472', full_name: 'Asha Rai', photo_id: null, program: 'BIT', section: 'N', study_status: 'studying' }, ...more,
})
const student = (study_status: StudentOut['study_status']) => person('student', { student: { id: 1, study_status } as unknown as StudentOut })
const mine = (requests: RequestOut[], more: Partial<MyRequestsOut> = {}): MyRequestsOut => ({ requests, today: '2026-12-28', earliest: '2026-12-21', may_ask: ['leave', 'section_change', 'study_break'], sections: [{ id: 4, name: 'M', batch_year: null }], max_break_days: null, ...more })
const MOVES: SectionMoves = {
  to_section: 'BIT-M', also: ['Maths, Jan-Feb 2027'],
  classes: [
    { subject: 'Database', session: 'Nov-Dec 2026', planned: false, from_section: 'BIT-N', moves: true, attendance_days: 12, marks: [{ what: 'Week 1', old: 15, old_max: 20, new: 7.5, new_max: 10 }], left: ['Week 3: handed in, but not marked yet'], to_type: ['Week 2'] },
    { subject: 'Web Design', session: 'Nov-Dec 2026', planned: false, from_section: 'BIT-N', moves: false, attendance_days: 0, marks: [], left: [], to_type: [] },
    { subject: 'Python', session: 'Jan-Feb 2027', planned: true, from_section: 'BIT-N', moves: true, attendance_days: 0, marks: [], left: [], to_type: [] },
  ],
}
const change = (more: Partial<AdminRequestOut> = {}) => waiting({ kind: 'section_change', reason: 'The bus comes too late', from_section: 'BIT-N', to_section: 'BIT-M', to_section_id: 4, ...more })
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
    serve({ ...base(student('passed_out')), 'GET /me/requests': mine([], { may_ask: [] }) })
    open('/requests')
    expect(await screen.findByText('You have not asked for anything yet.', {}, { timeout: 5000 })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Ask for leave' })).toBeNull()
  })
})

describe('Section change and study break of a student', () => {
  it('asks for another section, or leaves it to the college', async () => {
    const sent = serve({ ...base(student('studying')), 'GET /me/requests': mine([]), 'POST /me/requests/section-change': mine([]) })
    open('/requests')
    await userEvent.click(await find('button', 'Section change'))
    const box = within(await find('dialog', 'Ask for a section change'))
    expect(box.getByLabelText('New section')).toHaveDisplayValue('The college chooses')
    await userEvent.selectOptions(box.getByLabelText('New section'), 'Section M')
    await userEvent.type(box.getByLabelText('Reason'), 'Bus')
    await userEvent.click(box.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(sent.find((s) => s.path === '/me/requests/section-change')?.body).toEqual({ section_id: 4, reason: 'Bus' }))
  })
  it('asks for a study break, and the server’s reason is shown', async () => {
    const sent = serve({ ...base(student('studying')), 'GET /me/requests': mine([], { max_break_days: 180 }), 'POST /me/requests/study-break': fail(422, 'A study break can be at most 180 days') })
    open('/requests')
    await userEvent.click(await find('button', 'Study break'))
    const box = within(await find('dialog', 'Ask for a study break'))
    expect(box.getByText('At most 180 days')).toBeVisible()
    fireEvent.change(box.getByLabelText('Day you want to come back'), { target: { value: '2027-12-01' } })
    await userEvent.type(box.getByLabelText('Reason'), 'Work')
    await userEvent.click(box.getByRole('button', { name: 'Send' }))
    expect(await box.findByRole('alert')).toHaveTextContent('at most 180 days')
    expect(sent.find((s) => s.method === 'POST' && s.path.endsWith('study-break'))!.body).toEqual({ first_day: '2026-12-28', back_on: '2027-12-01', reason: 'Work' })
  })
  it('reads what to do while the office looks at it; what the college asked for can’t be taken back', async () => {
    const r = leave({ kind: 'study_break', status: 'with_office', last_day: '2027-06-01', advice: 'Bring your ID card' })
    serve({ ...base(student('studying')), 'GET /me/requests': mine([r, leave({ id: 13, kind: 'section_change', from_section: 'BIT-N', to_section: 'BIT-M', status: 'with_office', by_office: true })]) })
    open('/requests')
    expect(await find('heading', 'Study break, 4 Jan 2027 to 1 Jun 2027')).toBeVisible()
    expect(screen.getByText('Bring your ID card')).toBeVisible()
    expect(screen.getByRole('heading', { name: 'Section change, BIT-N to BIT-M' })).toBeVisible()
    expect(screen.getAllByRole('button', { name: 'Take back' })).toHaveLength(1)
  })
  it('during a break only asks to come back', async () => {
    const sent = serve({ ...base(student('on_break')), 'GET /me/requests': mine([], { may_ask: ['come_back'], sections: [] }), 'POST /me/requests/come-back': mine([]) })
    open('/requests')
    await userEvent.click(await find('button', 'Ask to come back'))
    expect(screen.queryByRole('button', { name: 'Ask for leave' })).toBeNull()
    await userEvent.type(screen.getByLabelText('Reason'), 'Ready')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(sent.find((s) => s.path === '/me/requests/come-back')?.body).toEqual({ back_on: '2026-12-28', reason: 'Ready' }))
  })
})

describe('Checking and answering', () => {
  const ROUTES = { 'GET /admin/students/1': { id: 1, full_name: 'Asha Rai', program: { id: 1, code: 'BIT', name: 'BIT' }, section: { id: 3, name: 'N', batch_year: null } }, 'GET /admin/programs/1/sections': [{ id: 3, name: 'N', batch_year: null, is_active: true }, { id: 4, name: 'M', batch_year: null, is_active: true }], 'GET /admin/students/1/section-moves': MOVES }
  it('the admin sees every class before sending on, and can’t agree alone', async () => {
    const sent = serve({ ...base(person('admin')), ...ROUTES, 'GET /admin/requests': [change()], 'GET /admin/requests/12': change(), 'POST /admin/requests/12/send-on': change({ status: 'with_office' }) })
    open('/requests?open=12')
    await userEvent.click(await find('button', 'Check and send on'))
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
    const box = within(await find('dialog', 'Send on the section change of Asha Rai'))
    expect(await box.findByText('Stays in BIT-N until the session ends.')).toBeVisible() // the normal way
    expect(box.getByLabelText('New section')).toHaveDisplayValue('BIT-M')
    expect(box.queryByRole('option', { name: 'BIT-N' })).toBeNull()
    await userEvent.click(box.getByRole('radio', { name: /^Now/ }))
    expect(box.getByText('Goes to BIT-M, with 12 days of attendance and 1 mark.')).toBeVisible()
    expect(box.getByText('7.5 / 10')).toBeVisible()
    expect(box.getByText('Stays in BIT-N: BIT-M does not have this subject.')).toBeVisible()
    expect(box.getByText('The new teacher types: Week 2.')).toBeVisible()
    await userEvent.click(box.getByRole('radio', { name: /^Only the attendance/ }))
    expect(box.getByText('The new teacher types: Week 1, Week 2.')).toBeVisible()
    await userEvent.click(box.getByRole('button', { name: 'Send on' }))
    await waitFor(() => expect(sent.find((s) => s.path.endsWith('/send-on'))?.body).toEqual({ advice: null, section_id: 4, takes_effect: 'now', marks_rule: 'attendance_only' }))
  })
  it('the admin chooses the section of a student who comes back', async () => {
    const r = waiting({ kind: 'come_back', student: { ...waiting().student, study_status: 'on_break' } })
    const sent = serve({ ...base(person('admin')), ...ROUTES, 'GET /admin/requests': [r], 'GET /admin/requests/12': r, 'POST /admin/requests/12/decision': waiting({ status: 'approved' }) })
    open('/requests?open=12')
    await userEvent.click(await find('button', 'Approve'))
    await userEvent.selectOptions(await screen.findByLabelText('Section'), 'BIT-M')
    await userEvent.click(within(await find('dialog', 'Approve this request?')).getByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(sent.find((s) => s.path.endsWith('/decision'))?.body).toEqual({ approve: true, answer: null, section_id: 4 }))
  })
  it('management answers on the page Approvals, and has no other page of the admin', async () => {
    const r = change({ status: 'with_office', checked_by: 'Sita', checked_at: '2026-12-28T05:00:00', takes_effect: 'now', marks_rule: 'by_week' })
    const sent = serve({ ...base(person('staff', { levels: ['management'], rights: ['decide_section'] })), 'GET /approvals': [r], 'GET /approvals/12': r, 'GET /approvals/12/section-moves': MOVES, 'POST /approvals/12/decision': change({ status: 'approved' }) })
    open('/approvals?open=12')
    const panel = within(await find('complementary', 'One request'))
    expect(await panel.findByText('Goes to BIT-M, with 12 days of attendance and 1 mark.')).toBeVisible()
    expect(within(screen.getByRole('navigation', { name: 'Main menu' })).getAllByRole('link').map((x) => x.textContent)).toEqual(['Home', 'Notices', 'Approvals1', 'Change history', 'My times', 'My leave', 'My salary', 'Settings'])
    await userEvent.click(panel.getByRole('button', { name: 'Agree' }))
    await userEvent.click(within(await find('dialog', 'Agree to this request?')).getByRole('button', { name: 'Agree' }))
    await waitFor(() => expect(sent.find((s) => s.path.endsWith('/decision'))?.body).toEqual({ approve: true, answer: null }))
  })
  it('says why somebody can’t answer, and shows the earlier study breaks', async () => {
    const r = waiting({ kind: 'study_break', last_day: '2027-06-01', status: 'with_office', checked_by: 'Made Up', checked_at: '2026-12-28T05:00:00', why_not: 'You checked this request yourself, so somebody else must answer it', breaks: { days: 20, breaks: [{ first_day: '2026-01-01', back_on: null, ended_on: '2026-01-21', came_back: true, days: 20 }] } })
    serve({ ...base(person('staff', { levels: ['founder'], rights: ['decide_section', 'decide_access'] })), 'GET /approvals': [r], 'GET /approvals/12': r })
    open('/approvals?open=12')
    expect(await screen.findByText(/You checked this request yourself/, {}, { timeout: 5000 })).toBeVisible()
    expect(screen.getByText('1 study break, 20 days in all')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Agree' })).toBeNull()
  })
})

describe('The dashboard on Home', () => {
  const board = (more: Partial<ApprovalsBoardOut> = {}): ApprovalsBoardOut => ({ waiting: [], waiting_total: 0, for_others: 0, with_admin: [], with_admin_total: 0, answered: [], ...more })
  const coming = { id: 13, kind: 'study_break' as const, student: { ...waiting().student, full_name: 'Bikash Thapa' }, sent_at: '2026-12-28T04:00:00', first_day: '2027-01-04', last_day: '2027-06-01', from_section: null, to_section: null }
  const founder = person('staff', { levels: ['founder'], rights: ['decide_section', 'decide_access', 'see_reports'] })

  it('has one blue button: the first request to answer, and none on the pages to open', async () => {
    const r = (id: number) => change({ id, status: 'with_office', checked_by: 'Sita', checked_at: '2026-12-28T05:00:00' })
    serve({ ...base(founder), 'GET /approvals': [], 'GET /approvals/board': board({ waiting: [r(11), r(12)], waiting_total: 2 }) })
    open('/')
    await find('heading', 'Waiting for your approval 2')
    expect(screen.getAllByRole('link', { name: 'Answer' }).map((x) => x.classList.contains('main'))).toEqual([true, false])
    expect(await find('link', 'Open Reports')).not.toHaveClass('main')
  })
  it('without anything to answer, the first page to open is the blue button', async () => {
    serve(base(person('staff', { levels: ['inquiry'] })))
    open('/')
    expect(await find('link', 'Open Inquiries')).toHaveClass('main')
    expect(await find('link', 'Open My leave')).not.toHaveClass('main')
  })
  it('shows what waits for the founder, what is with the admin, and the last answers', async () => {
    const done = change({ id: 11, status: 'approved', checked_by: 'Sita', checked_at: '2026-12-27T05:00:00', answered_by: 'Hari', answered_at: '2026-12-28T05:00:00', student: { ...waiting().student, full_name: 'Chandra Rai' } })
    serve({ ...base(founder), 'GET /approvals': [], 'GET /approvals/board': board({ waiting: [change({ status: 'with_office', checked_by: 'Sita', checked_at: '2026-12-28T05:00:00' })], waiting_total: 7, for_others: 1, with_admin: [coming], with_admin_total: 1, answered: [done] }) })
    open('/')
    expect(await find('heading', 'Waiting for your approval 7')).toBeVisible()
    expect(screen.getByText('BIT-N to BIT-M', { selector: 'tr:has(.btn) small' })).toBeVisible()
    expect(screen.getByRole('link', { name: 'Answer' })).toHaveAttribute('href', '/approvals?open=12')
    expect(screen.getByRole('link', { name: 'See all 7' })).toHaveAttribute('href', '/approvals')
    expect(screen.getByText(/1 more request waits for somebody else/)).toBeVisible()
    expect(screen.getByRole('heading', { name: 'New, still with the admin 1' })).toBeVisible()
    expect(screen.queryByRole('link', { name: 'Bikash Thapa' })).toBeNull() // only the admin opens it now
    expect(screen.getByRole('link', { name: 'Chandra Rai' })).toHaveAttribute('href', '/approvals?show=answered&open=11')
    expect(screen.getByRole('link', { name: 'Open Reports' })).toBeVisible()
  })
  it('says when nothing waits, and a founder who is also an admin opens the new ones', async () => {
    serve({ ...base(person('admin', { levels: ['founder', 'admin'], rights: ['decide_section', 'decide_access'] })), 'GET /approvals': [], 'GET /admin/requests': [], 'GET /approvals/board': board({ with_admin: [coming], with_admin_total: 1 }) })
    open('/')
    expect(await screen.findByText('Nothing waits for your approval now.', {}, { timeout: 5000 })).toBeVisible()
    expect(screen.getByRole('link', { name: 'Bikash Thapa' })).toHaveAttribute('href', '/requests?open=13')
    expect(await find('heading', 'Attendance today')).toBeVisible()
  })
  it('is not asked for people who do not answer requests', async () => {
    const sent = serve(base(person('admin')))
    open('/')
    expect(await find('heading', 'Attendance today')).toBeVisible()
    expect(sent.some((s) => s.path === '/approvals/board')).toBe(false)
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
    const day: DayOut = { offering_id: 7, date: '2026-12-28', for_day: '2026-12-28', classes: [], today: '2026-12-28', saved: false, taken_by: null, updated_at: null, can_edit: true, reason: null, students: [row(1, 'Asha Rai', true), row(2, 'Bina Rai', false)] } as unknown as DayOut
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
    expect(sent.find((s) => s.method === 'PUT')!.body).toEqual({ date: '2026-12-28', for_day: '2026-12-28', records: [{ student_id: 1, status: 'LP' }, { student_id: 2, status: 'P' }] })
  })
})
