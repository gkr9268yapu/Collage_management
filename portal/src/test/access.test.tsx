import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AccessOut, PersonAccess } from '../lib/types'
import { base, CLASS, fail, open, person, serve } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const SESSION_START = '2026-11-09'
const RIGHTS = ['see_reports', 'see_students', 'see_employees', 'see_salaries', 'see_ratings', 'decide_leave', 'decide_section', 'decide_salaries', 'decide_access']
const founder = person('staff', { full_name: 'Made Up', login_id: 'F1', levels: ['founder'], rights: RIGHTS })
const worker = (id: number, more: Partial<PersonAccess> = {}): PersonAccess => ({
  id, login_id: `E-${1000 + id}`, full_name: `Person ${id}`, role: 'staff', job_title: 'Front office', is_active: true, must_change_password: false,
  levels: [], rights: [], head: null, email_step: false, why_not_change: null, why_not_login: null, ...more,
})
const NAMES = { founder: 'Founder', management: 'Management', admin: 'Admin', head: 'Head of program', numbers: 'Level 1: numbers', records: 'Level 2: student records', inquiry: 'Inquiry department', admission: 'Admission department', enrollment: 'Enrollment department', reception: 'Reception', hr: 'HR department' }
const all = (people: PersonAccess[], more: Partial<AccessOut> = {}): AccessOut => ({
  people, levels: Object.entries(NAMES).map(([key, name]) => ({ key, name, why_not: null })), programs: [{ id: 1, code: 'BIT', name: 'Bachelor of IT' }, { id: 2, code: 'MBA', name: 'Master' }],
  answered_by: 'both', can_choose_answers: true, ...more,
})
const menu = async () => within(await find('navigation', 'Main menu')).getAllByRole('link').map((a) => a.textContent)
beforeEach(() => vi.unstubAllGlobals())

describe('People and access', () => {
  it('gives a person of management their ticks, and never lets one person make and agree', async () => {
    const sent = serve({ ...base(founder), 'GET /access': all([worker(2)]), 'PUT /access/people/2/levels': worker(2, { levels: ['management', 'hr'] }) })
    open('/access')
    expect(await menu()).toEqual(['Home', 'Timetable', 'Class control', 'Notices', 'Students', 'Inquiries', 'Applications', 'New students', 'Logins', 'Employees', 'Today', 'Missing records', 'Leave', 'Salary', 'QR screen', 'Reports', 'Approvals', 'People and access', 'Change history', 'Settings'])
    await userEvent.click(await find('button', /Person 2/))
    const save = await find('button', 'Save access')
    expect(save).toBeDisabled()
    expect(screen.queryByText('May decide')).toBeNull()
    expect(screen.getByText('Works at once')).toBeVisible()
    await userEvent.click(screen.getByRole('checkbox', { name: /^Management/ }))
    expect(screen.getByText('After saving this person logs in again, with a code by email')).toBeVisible()
    const decide = within(screen.getByRole('group', { name: 'May decide' }))
    const see = within(screen.getByRole('group', { name: 'May see' }))
    await userEvent.click(decide.getByRole('checkbox', { name: 'Salaries' }))
    expect(see.getByRole('checkbox', { name: 'Salaries' })).toBeChecked() // who decides them sees them
    await userEvent.click(decide.getByRole('checkbox', { name: 'Access and new logins' }))
    expect(within(screen.getByRole('region', { name: 'Access of Person 2' })).getByText('People and access')).toBeVisible() // the menu of that person
    await userEvent.click(screen.getByRole('checkbox', { name: /^HR department/ }))
    const own = decide.getByRole('checkbox', { name: /^Salaries/ })
    expect(own).toBeDisabled()
    expect(own).not.toBeChecked()
    await userEvent.click(save)
    const put = sent.find((s) => s.method === 'PUT')!.body as { levels: string[]; rights: string[]; head: unknown }
    expect({ ...put, levels: [...put.levels].sort(), rights: [...put.rights].sort() }).toEqual({ levels: ['hr', 'management'], rights: ['decide_access', 'see_salaries'], head: null })
  })
  it('a head of program needs a program, and correcting brings seeing', async () => {
    const sent = serve({ ...base(founder), 'GET /access': all([worker(3, { role: 'teacher', job_title: null }), worker(4)]), 'PUT /access/people/3/levels': worker(3) })
    open('/access?person=3')
    await userEvent.click(await find('checkbox', /^Head of program/))
    const save = screen.getByRole('button', { name: 'Save access' })
    expect(save).toBeDisabled()
    await userEvent.click(screen.getByRole('radio', { name: /^BIT/ }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'See all classes and students' }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'Correct marks and attendance' }))
    await userEvent.click(save)
    expect(sent.find((s) => s.method === 'PUT')!.body).toEqual({ levels: ['head'], rights: [], head: { program_id: 1, may: ['see', 'correct'] } })
  })
  it('a person who is not a teacher can’t be the head of a program', async () => {
    serve({ ...base(founder), 'GET /access': all([worker(4)]) })
    open('/access?person=4')
    expect(await find('checkbox', /^Head of program/)).toBeDisabled()
    expect(screen.getByText('Only for a teacher')).toBeVisible()
  })
  it('makes a login and shows the first password once', async () => {
    let people = [worker(2)]
    const added = worker(9, { full_name: 'New Person' })
    const sent = serve({ ...base(founder), 'GET /access': () => all(people), 'POST /access/people': () => { people = [...people, added]; return { person: added, temporary_password: 'abcd-1234', temporary_password_expires_at: '2027-01-01T00:00:00' } } })
    open('/access')
    await userEvent.click(await find('button', 'Add person'))
    await userEvent.type(screen.getByLabelText(/^Full name/), 'New Person')
    await userEvent.type(screen.getByLabelText(/^Position/), 'Front office')
    await userEvent.click(screen.getByRole('button', { name: 'Make the login' }))
    expect(await screen.findByText('abcd-1234')).toBeVisible()
    expect(sent.find((s) => s.method === 'POST' && s.path === '/access/people')!.body).toEqual({ full_name: 'New Person', job_title: 'Front office' })
    await userEvent.click(screen.getByRole('button', { name: 'Done' }))
    expect(screen.queryByText('abcd-1234')).toBeNull()
    expect(await screen.findByRole('region', { name: 'Access of New Person' })).toBeVisible()
  })
  it('management sees why it can’t give a level or change somebody', async () => {
    const me = person('staff', { levels: ['management'], rights: ['decide_access'] })
    const levels = Object.entries(NAMES).map(([key, name]) => ({ key, name, why_not: key === 'founder' ? 'Only the founder gives this level' : null }))
    const boss = worker(5, { levels: ['founder'], why_not_change: 'Only the founder changes the access of this person', why_not_login: 'Only the founder' })
    serve({ ...base(me), 'GET /access': all([boss, worker(2)], { levels, can_choose_answers: false }) })
    open('/access')
    expect(await find('radio', 'Only management')).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: /Person 2/ }))
    expect(await find('checkbox', /^Founder/)).toBeDisabled()
    expect(screen.getByRole('checkbox', { name: /^Admission department/ })).toBeEnabled()
    await userEvent.click(screen.getByRole('button', { name: /Person 5/ }))
    expect(await screen.findByText('Only the founder changes the access of this person.')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Save access' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'New password' })).toBeNull()
  })
  it('lists the people whose login is off, teachers too', async () => {
    serve({ ...base(founder), 'GET /access': all([worker(2), worker(3, { is_active: false, levels: ['hr'] }), worker(4, { role: 'teacher', is_active: false })]) })
    open('/access')
    await find('button', /Person 2/)
    await userEvent.selectOptions(screen.getByLabelText('Show'), 'Inactive (login is off)')
    expect(screen.getAllByRole('button', { name: /Person [34]/ })).toHaveLength(2)
    expect(screen.queryByRole('button', { name: /Person 2/ })).toBeNull()
    expect(screen.getAllByText('Login is off')).toHaveLength(2)
  })
  it('asks before a changed person is left without saving', async () => {
    serve({ ...base(founder), 'GET /access': all([worker(2), worker(4)]) })
    open('/access?person=2')
    await userEvent.click(await find('checkbox', /^Reception/))
    await userEvent.click(screen.getByRole('button', { name: /Person 4/ }))
    expect(await find('dialog', 'Leave without saving?')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Leave' }))
    expect(await screen.findByRole('region', { name: 'Access of Person 4' })).toBeVisible()
  })
})

describe('menus follow the levels', () => {
  it('somebody without a level has only the own leave, and no class page', async () => {
    const sent = serve(base(person('staff', { job_title: 'Guard' })))
    open('/')
    expect(await screen.findByRole('link', { name: 'Open My leave' }, { timeout: 5000 })).toBeVisible()
    expect(await menu()).toEqual(['Home', 'Notices', 'My times', 'My leave', 'My salary', 'Settings'])
    expect(sent.some((s) => s.path.startsWith('/announcements'))).toBe(false)
  })
  it('a teacher or an admin does not see People and access', async () => {
    serve({ ...base(person('admin')), 'GET /access': fail(403, 'no') })
    open('/access')
    expect(await screen.findByText(/This page does not exist/, {}, { timeout: 5000 })).toBeVisible()
    expect(await menu()).not.toContain('People and access')
  })
  it('a founder with the level Admin has both menus', async () => {
    serve(base(person('admin', { levels: ['founder', 'admin'], rights: RIGHTS })))
    open('/')
    expect(await menu()).toEqual(['Home', 'Students', 'Teachers', 'Courses', 'Timetable', 'Class control', 'Attendance', 'Assignments', 'Grades', 'Announcements', 'Requests', 'Inquiries', 'Applications', 'New students', 'Logins', 'Absent today', 'Employees', 'Today', 'Missing records', 'Leave', 'Salary', 'QR screen', 'Reports', 'Approvals', 'People and access', 'Change history', 'Settings'])
    expect(screen.getByText('Founder, Admin')).toBeVisible()
  })
})

describe('a head of program', () => {
  const head = (...may: string[]) => person('teacher', { id: 50, levels: ['head'], head: { program: CLASS.program, may } })
  const other = { ...CLASS, id: 8, teachers: [{ id: 50, login_id: 'T5', full_name: 'Asha Rai', photo_id: null }] }
  const page = { 'GET /offerings/7': CLASS, 'GET /offerings/7/attendance/summary': { offering: CLASS, students: [], session_start: SESSION_START }, 'GET /offerings/7/grade-parts': { parts: [], total_max: 0 } }
  it('starts with the own classes, and opens all of the program', async () => {
    const sent = serve({ ...base(head('see')), 'GET /offerings/mine': (s: { path: string }) => (s.path.includes('everything=true') ? [other, CLASS] : [other]) })
    open('/grades')
    expect(await screen.findAllByRole('row', {}, { timeout: 5000 })).toHaveLength(2)
    await userEvent.click(screen.getByRole('tab', { name: 'All of BIT' }))
    await waitFor(() => expect(screen.getAllByRole('row')).toHaveLength(3))
    expect(sent.some((s) => s.path === '/academic-sessions?everything=true')).toBe(true)
    expect(screen.getByText('Teacher, Head of BIT')).toBeVisible()
  })
  it('sees in a class of somebody else only what was ticked', async () => {
    serve({ ...base(head('see')), ...page })
    open('/classes/7')
    expect(await find('link', 'Attendance')).toBeVisible()
    const main = within(screen.getByRole('main'))
    expect(await main.findByRole('heading', { name: 'Marks' })).toBeVisible()
    expect(main.queryByRole('link', { name: 'Announcements' })).toBeNull()
    expect(main.queryByRole('button', { name: 'Add teacher' })).toBeNull()
    expect(main.queryByRole('button', { name: 'Add or change parts' })).toBeNull()
  })
  it('with the tick chooses the teachers', async () => {
    const sent = serve({ ...base(head('see', 'teachers')), ...page, 'GET /offerings/7/teacher-choices': [{ id: 9, login_id: 'T1', full_name: 'Hari Thapa' }, { id: 50, login_id: 'T5', full_name: 'Asha Rai' }], 'POST /offerings/7/teachers': CLASS })
    open('/classes/7')
    await userEvent.click(await find('button', 'Add teacher'))
    const list = within(await find('dialog', 'Add teacher'))
    expect(await list.findByText('In the class')).toBeVisible()
    await userEvent.click(list.getByRole('button', { name: 'Add' }))
    expect(sent.find((s) => s.method === 'POST' && s.path === '/offerings/7/teachers')!.body).toEqual({ teacher_id: 50 })
  })
})
