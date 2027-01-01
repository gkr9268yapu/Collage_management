import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AssignmentOut, DayOut, DetailField, DetailGroup, StudentOut } from '../lib/types'
import { base, CLASS, fail, open, person, RESULT, SCORE, serve, SESSION } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const work = (more: Partial<AssignmentOut> = {}): AssignmentOut => ({
  id: 30, offering_id: 7, kind: 'discussion', week_no: 7, title: 'Normal forms', description: null, max_marks: 10, due_at: '2099-01-01T00:00:00', end_at: '2099-01-04T00:00:00', published: true, questions: ['Why?'],
  now: '2026-12-21T00:00:00', open: true, penalty_per_day: 10, counts: null, mine: RESULT, ...more,
})
beforeEach(() => vi.unstubAllGlobals())

describe('login', () => {
  it('shows the server’s reason, then opens Home', async () => {
    let right = false
    const me = person('student')
    const sent = serve({ ...base(me), 'POST /auth/web/refresh': fail(401, 'x'), 'POST /auth/web/login': () => (right ? { access_token: 't', expires_in: 900, user: me } : fail(401, 'Wrong login ID or password')), 'GET /offerings/mine': [] })
    open('/')
    await userEvent.type(await screen.findByLabelText('Student or Staff ID'), '115472')
    await userEvent.type(screen.getByLabelText(/^Password/), 'secret-1')
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong login ID or password')
    right = true
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await find('heading', 'My courses')).toBeVisible()
    expect(sent.find((s) => s.path === '/auth/web/login')!.body).toMatchObject({ login_id: '115472', password: 'secret-1' })
  })
  it('a temporary password must be changed first', async () => {
    serve(base(person('student', { must_change_password: true })))
    open('/grades')
    expect(await find('heading', 'Choose your password')).toBeVisible()
    expect(screen.queryByRole('navigation')).toBeNull()
  })
})

describe('student', () => {
  const me = person('student')
  it('sees a card for each course with what is due and the attendance', async () => {
    serve({ ...base(me), 'GET /offerings/mine': [CLASS], 'GET /offerings/7/assignments': [work(), work({ id: 31, title: 'Joins', kind: 'assignment', open: false, mine: { ...RESULT, status: 'graded', marks: 9, final_marks: 9 } })], 'GET /me/attendance': [{ offering: CLASS, score: SCORE }] })
    open('/')
    expect(await screen.findByText('Normal forms', {}, { timeout: 5000 })).toBeVisible()
    expect(await screen.findByText('Present 19 of 20 days taken so far. The session has 40 class days.')).toBeVisible()
    expect(await find('link', 'Assignment 7, 9/10')).toHaveAttribute('href', '/work/31')
  })
  it('has the upcoming activities above the courses, DQs and assignments apart', async () => {
    const row = (id: number, kind: string, title: string, more = {}) => ({ assignment_id: id, offering_id: 7, subject_code: 'CSE 105', section_name: 'N', title, kind, due_at: '2099-01-01T00:00:00', end_at: '2099-01-04T00:00:00', late: false, ...more })
    const work = [...[1, 2, 3, 4, 5].map((n) => row(n, 'discussion', `Question ${n}`)), row(9, 'assignment', 'Essay', { due_at: '2020-01-01T00:00:00', late: true })]
    serve({ ...base(me), 'GET /offerings/mine': [], 'GET /me/home': { work, classes_today: [], classes_total: 0, classes_taken: 0 } })
    open('/')
    const card = within(await find('region', 'Upcoming activities'))
    const essay = within((await card.findByText('Essay', {}, { timeout: 5000 })).closest('li')!)
    expect(essay.getByText(/^Late, closes/)).toBeVisible()
    expect(essay.getByRole('link', { name: 'Submit' })).toHaveAttribute('href', '/work/9')
    expect(card.queryByText('Question 5')).toBeNull() // four, then a link to all
    expect(card.getByRole('link', { name: 'See all 5' })).toHaveAttribute('href', '/work')
    expect(screen.getAllByRole('heading').map((h) => h.textContent).slice(0, 5)).toEqual(['Dashboard', 'Upcoming activities', 'DQs', 'Assignments', 'My courses'])
  })
  it('shows a new chat message by itself, within about 2 seconds', async () => {
    const message = (id: number, body: string) => ({ id, offering_id: 7, sender: { id: 9, login_id: 'T1', full_name: 'Hari Thapa', role: 'teacher', photo_id: null }, type: 'text', body, file: null, poll: null, created_at: `2026-12-23T05:0${id}:00`, removed: false, removed_by: null, can_delete: false })
    const all = [message(1, 'Exam on Friday')]
    serve({ ...base(me), 'GET /announcements': [{ offering: CLASS, unread: 0, last_message: null, can_post: true }], 'POST /offerings/7/messages/read': {}, 'GET /offerings/7/messages': () => ({ messages: [...all], has_more: false, can_post: true, can_poll: false, read_only_reason: null }) })
    open('/classes/7/chat')
    expect(await screen.findByText('Exam on Friday', {}, { timeout: 4000 })).toBeVisible()
    all.push(message(2, 'In room 4'))
    expect(await screen.findByText('In room 4', {}, { timeout: 3000 })).toBeVisible()
  }, 10_000)
  it('reading a chat takes its notification off the bell', async () => {
    let unread = 1
    let arrived = false
    const message = { id: 1, offering_id: 7, sender: { id: 9, login_id: 'T1', full_name: 'Hari Thapa', role: 'teacher', photo_id: null }, type: 'text', body: 'Exam on Friday', file: null, poll: null, created_at: '2026-12-23T05:01:00', removed: false, removed_by: null, can_delete: false }
    serve({ ...base(me), 'GET /me/notifications/unread': () => ({ unread }), 'GET /announcements': [{ offering: CLASS, unread: 1, last_message: null, can_post: true }], 'POST /offerings/7/messages/read': () => { unread = 0; return {} }, 'GET /offerings/7/messages': () => ({ messages: arrived ? [message] : [], has_more: false, can_post: true, can_poll: false, read_only_reason: null }) })
    open('/classes/7/chat')
    expect(await find('button', 'Notifications, 1 new')).toBeVisible()
    arrived = true
    await screen.findByText('Exam on Friday', {}, { timeout: 4000 })
    expect(await find('button', 'Notifications')).toBeVisible()
  }, 15_000)
  it.each([
    ['/work/30', { page: 'work', ids: [30] }], ['/classes/7/resources', { page: 'resources', ids: [7] }], ['/classes/7/grades', { page: 'grades', ids: [7] }],
    ['/requests', { page: 'requests', ids: null }], ['/grades', { page: 'grades', ids: [7] }],
  ])('opening %s directly takes its notifications off the bell', async (path, body) => {
    const sent = serve({ ...base(me), 'GET /me/notifications/unread': { unread: 2 }, 'POST /me/notifications/opened': { unread: 0 }, 'GET /me/grades': [{ offering: CLASS, grade: null, so_far: { total: 5, max_total: 100 } }] })
    open(path)
    await waitFor(() => expect(sent.filter((s) => s.path === '/me/notifications/opened').map((s) => s.body)).toEqual([body]), { timeout: 4000 })
    expect(await find('button', 'Notifications')).toBeVisible()
  })
  it('a document in a message shows its first page and opens on a click; a Word file downloads', async () => {
    const message = (id: number, name: string, mime_type: string) => ({ id, offering_id: 7, sender: { id: 9, login_id: 'T1', full_name: 'Hari Thapa', role: 'teacher', photo_id: null }, type: 'file', body: null, file: { id: 40 + id, name, mime_type, size_bytes: 204800 }, poll: null, created_at: `2026-12-23T05:0${id}:00`, removed: false, removed_by: null, can_delete: false })
    const messages = [message(1, 'Week 4.pdf', 'application/pdf'), message(2, 'Locked.pdf', 'application/pdf'), message(3, 'Essay.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')]
    const sent = serve({ ...base(me), 'GET /announcements': [{ offering: CLASS, unread: 0, last_message: null, can_post: true }], 'POST /offerings/7/messages/read': {}, 'GET /files/41/preview': 'picture', 'GET /files/41': 'the pdf', 'GET /offerings/7/messages': { messages, has_more: false, can_post: true, can_poll: false, read_only_reason: null } })
    open('/classes/7/chat')
    const card = await find('button', 'Open Week 4.pdf, PDF, 200 KB')
    await waitFor(() => expect(card.querySelector('img')).toBeInTheDocument())
    const locked = await find('button', 'Open Locked.pdf, PDF, 200 KB')
    await waitFor(() => expect(locked.querySelector('.doc-page')).toBeNull()) // no picture: no empty white box
    expect(await find('button', 'Download Essay.docx, Word, 200 KB')).toBeVisible()
    expect(sent.some((s) => s.path === '/files/43/preview')).toBe(false)
    expect(sent.some((s) => s.path === '/files/41')).toBe(false) // the whole file only when somebody opens it
    await userEvent.click(card)
    expect(await screen.findByTitle('Week 4.pdf')).toBeInTheDocument()
  })
  it('removes a message for me or for everyone, like in WhatsApp', async () => {
    const message = (id: number, body: string, can_delete: boolean) => ({ id, offering_id: 7, sender: { id: can_delete ? 1 : 9, login_id: 'x', full_name: can_delete ? 'Asha Rai' : 'Hari Thapa', role: can_delete ? 'student' : 'teacher', photo_id: null }, type: 'text', body, file: null, poll: null, created_at: `2026-12-23T05:0${id}:00`, removed: false, removed_by: null, can_delete })
    const all = [message(1, 'From the teacher', false), message(2, 'My own', true)]
    const sent = serve({ ...base(me), 'GET /announcements': [{ offering: CLASS, unread: 0, last_message: null, can_post: true }], 'POST /offerings/7/messages/read': {}, 'DELETE /messages/1': undefined, 'DELETE /messages/2': undefined, 'GET /offerings/7/messages': { messages: all, has_more: false, can_post: true, can_poll: false, read_only_reason: null } })
    open('/classes/7/chat')
    await screen.findByText('From the teacher', {}, { timeout: 4000 })
    await userEvent.click(screen.getAllByRole('button', { name: 'Remove message' })[0]!)
    expect(screen.queryByRole('button', { name: 'Remove for everyone' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Remove for me' }))
    await waitFor(() => expect(screen.queryByText('From the teacher')).toBeNull())
    await userEvent.click(screen.getByRole('button', { name: 'Remove message' }))
    await userEvent.click(screen.getByRole('button', { name: 'Remove for everyone' }))
    await waitFor(() => expect(sent.filter((s) => s.method === 'DELETE').map((s) => s.path)).toEqual(['/messages/1?for_me=true', '/messages/2']))
  })
  it('sees why work was given back, and puts an earlier version back', async () => {
    const result = { ...RESULT, status: 'submitted' as const, submitted_at: '2026-12-21T05:00:00', returned: true, return_note: 'This is the wrong file' }
    const old = { id: 4, answer_text: 'My first words', answer_format: null, files: [], submitted_at: '2026-12-20T05:00:00' }
    const mine = { id: 50, assignment_id: 30, student: { id: 1, login_id: '115472', full_name: 'Asha Rai', photo_id: null }, answer_text: 'My second words', answer_format: null, files: [], result, replies: [], replies_written: [], can_change: true, versions: [old] }
    const sent = serve({ ...base(me), 'GET /assignments/30': work({ kind: 'assignment', mine: result }), 'GET /offerings/7': CLASS, 'GET /assignments/30/submission/mine': mine, 'POST /assignments/30/submission/versions/4/restore': mine })
    open('/work/30')
    expect(await screen.findByText('This is the wrong file', {}, { timeout: 5000 })).toBeVisible()
    expect(screen.getByText('Given back')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Hand in again' })).toBeVisible()
    await userEvent.click(screen.getByText(/^Handed in .*20 Dec/, { selector: 'summary' }))
    await userEvent.click(screen.getByRole('button', { name: 'Put this version back' }))
    await userEvent.click(screen.getByRole('button', { name: 'Put back' }))
    await waitFor(() => expect(sent.some((s) => s.method === 'POST' && s.path.endsWith('/versions/4/restore'))).toBe(true))
  })
  it('puts a removed reply back', async () => {
    const student = { id: 1, login_id: '115472', full_name: 'Asha Rai', photo_id: null }
    const reply = { id: 8, author: { ...student, role: 'student' }, body: 'I agree', created_at: '2026-12-21T05:00:00', removed: true }
    const post = { id: 50, assignment_id: 30, student, answer_text: 'My view', answer_format: null, files: [], result: { ...RESULT, status: 'submitted' as const, submitted_at: '2026-12-21T05:00:00' }, replies: [reply], replies_written: [], can_change: true, versions: [] }
    const sent = serve({ ...base(me), 'GET /assignments/30': work(), 'GET /offerings/7': CLASS, 'GET /assignments/30/submission/mine': post, 'GET /assignments/30/discussion': [post], 'POST /replies/8/restore': { ...reply, removed: false } })
    open('/work/30')
    expect(await screen.findByText(/You removed this reply/, {}, { timeout: 5000 })).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Put back' }))
    await waitFor(() => expect(sent.some((s) => s.path === '/replies/8/restore')).toBe(true))
  })
  it('says so when there is nothing to hand in', async () => {
    serve({ ...base(me), 'GET /offerings/mine': [] })
    open('/')
    expect(await screen.findByText('No upcoming activity', {}, { timeout: 5000 })).toBeVisible()
  })
  it('must post an answer before reading the class discussion', async () => {
    const sent = serve({ ...base(me), 'GET /assignments/30': work(), 'GET /offerings/7': CLASS, 'GET /assignments/30/submission/mine': null })
    open('/work/30')
    expect(await screen.findByText(/Post your own answer first/, {}, { timeout: 5000 })).toBeVisible()
    expect(sent.some((s) => s.path.includes('/discussion'))).toBe(false)
  })
  it('sees every week of the session, also a week without questions', async () => {
    serve({ ...base(me), 'GET /academic-sessions': [{ ...CLASS.academic_session, start_date: '2026-12-07', end_date: '2027-01-29', weeks: 8, class_weekdays: [1, 2, 3, 4, 5], holidays: [], class_days: 40 }], 'GET /offerings/7': CLASS, 'GET /offerings/7/assignments': [work({ week_no: 2 })] })
    open('/classes/7')
    expect(await screen.findByText('Week 8', {}, { timeout: 5000 })).toBeVisible()
    expect(screen.getAllByText('Not added yet')).toHaveLength(7)
    expect(await screen.findByText('Mon 7 Dec to Sun 13 Dec')).toBeVisible()
    await userEvent.click(screen.getByText('Week 1'))
    expect(within(screen.getByText('Week 1').closest('details')!).getByText(/has not added any questions for this week/)).toBeVisible()
    await userEvent.click(screen.getByText('Week 2'))
    expect(screen.getByRole('link', { name: 'Normal forms' })).toBeVisible()
  })
  it('has no way to the teacher’s or admin’s pages', async () => {
    serve(base(me))
    open('/settings/college')
    expect(await screen.findByText(/does not exist, or it is not for your account/, {}, { timeout: 5000 })).toBeVisible()
  })
})

describe('settings and the look', () => {
  const html = document.documentElement
  it('the button by the bell changes light and dark, and the browser remembers it', async () => {
    serve({ ...base(person('student')), 'GET /offerings/mine': [] })
    open('/')
    await userEvent.click(await find('button', 'Switch to dark mode'))
    expect(html.dataset.theme).toBe('dark')
    expect(localStorage.getItem('theme')).toBe('dark')
    await userEvent.click(screen.getByRole('button', { name: 'Switch to light mode' }))
    expect(html.dataset.theme).toBeUndefined()
  })
  it('Settings has the look and the account; only the admin has the college’s rules', async () => {
    serve({ ...base(person('admin')), 'GET /admin/settings': [], 'GET /admin/grade-scale': [] })
    open('/')
    await userEvent.click(await find('link', 'Settings'))
    await userEvent.click(await find('radio', /^Dark/))
    expect(html.dataset.theme).toBe('dark')
    await userEvent.click(screen.getByRole('radio', { name: /^Light/ }))
    expect(html.dataset.theme).toBeUndefined()
    expect(screen.getByRole('link', { name: /Change password/ })).toHaveAttribute('href', '/profile/password')
    expect(screen.getByRole('link', { name: 'College settings' })).toHaveAttribute('href', '/settings/college')
  })
})

describe('teacher', () => {
  const me = person('teacher', { full_name: 'Sita Sharma' })
  const day: DayOut = {
    offering_id: 7, subject: 'Database Management Systems', section: 'BIT-N', date: '2026-12-21', for_day: '2026-12-21', start: null, end: null, room: null, substitute: null, classes: [], today: '2026-12-21', session_start: '2026-11-09', session_end: '2027-01-01', saved: false, taken_by: null, updated_at: null, can_edit: true, reason: null, counts: { P: 0, LP: 0, A: 0 },
    students: [{ student_id: 11, student_no: '1', full_name: 'Asha Rai', status: null, study_status: 'studying', enrolled: true, correction: null, on_leave: false }, { student_id: 12, student_no: '2', full_name: 'Bikash Lama', status: null, study_status: 'studying', enrolled: true, correction: null, on_leave: false }],
  }
  it('takes attendance: everyone present, one late, save', async () => {
    const sent = serve({ ...base(me), 'GET /offerings/7': CLASS, 'GET /offerings/7/attendance/day': day, 'GET /offerings/7/attendance': [], 'GET /offerings/7/attendance/summary': { offering_id: 7, total_days: 0, rule: {}, students: [] }, 'PUT /offerings/7/attendance/day': day })
    open('/classes/7/attendance')
    const save = await find('button', 'Save attendance')
    expect(save).toBeDisabled() // nobody is marked yet
    await userEvent.click(screen.getByRole('button', { name: 'Mark everyone present' }))
    await userEvent.click(within(screen.getByRole('radiogroup', { name: 'Bikash Lama' })).getByRole('radio', { name: 'Late' }))
    await userEvent.click(save)
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ date: '2026-12-21', for_day: '2026-12-21', records: [{ student_id: 11, status: 'P' }, { student_id: 12, status: 'LP' }] }))
  })
  it('leaves alone what the admin corrected, and marks the others', async () => {
    const fixed = { ...day, saved: true, students: [{ ...day.students[0], status: 'A' as const, correction: { by: 'College Office', locked: true } }, day.students[1]] }
    const sent = serve({ ...base(me), 'GET /offerings/7': CLASS, 'GET /offerings/7/attendance/day': fixed, 'GET /offerings/7/attendance': [], 'GET /offerings/7/attendance/summary': { offering_id: 7, total_days: 0, rule: {}, students: [] }, 'PUT /offerings/7/attendance/day': fixed })
    open('/classes/7/attendance')
    await userEvent.click(await find('button', 'Mark everyone present'))
    expect(screen.getByText('Set by College Office')).toBeVisible()
    expect(screen.queryByRole('radiogroup', { name: 'Asha Rai' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Save attendance' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ date: '2026-12-21', for_day: '2026-12-21', records: [{ student_id: 11, status: 'A' }, { student_id: 12, status: 'P' }] }))
  })
  it('types marks past a corrected one, which has no box', async () => {
    const part = { id: 5, name: 'Project', type: 'other', max_marks: 10, typed: true, class_only: true }
    const row = (id: number, by: string | null) => ({ student: { id, student_no: String(id), full_name: `Student ${id}` }, parts: [4], corrections: [by && { by, locked: true }], so_far: { total: 4, max_total: 10 }, grade: null })
    const book = { offering: CLASS, parts: [part], students: [row(11, 'College Office'), row(12, null), row(13, 'College Office'), row(14, null)], can_edit: true, can_change_parts: true, session_ended: false, published: false, published_at: null, can_publish: false }
    const sent = serve({ ...base(me), 'GET /offerings/7/grades': book, 'PUT /offerings/7/grades': {} })
    open('/classes/7/grades')
    await userEvent.click(await find('button', 'Type marks'))
    expect(screen.getAllByText('Set by College Office')).toHaveLength(2)
    expect(screen.getAllByRole('textbox')).toHaveLength(2)
    expect(screen.getByRole('textbox', { name: 'Project, Student 12' })).toHaveFocus()
    await userEvent.keyboard('7{Enter}8')
    await userEvent.click(screen.getByRole('button', { name: 'Save Project' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ component_id: 5, marks: [{ student_id: 12, marks: '7' }, { student_id: 14, marks: '8' }] }))
  })
  it('gives work back to a student, with a message', async () => {
    const student = { id: 11, login_id: '1', full_name: 'Bikash Lama', photo_id: null }
    const result = { ...RESULT, status: 'submitted' as const, submitted_at: '2026-12-21T05:00:00' }
    const answer = { id: 50, assignment_id: 30, student, answer_text: 'Hello', answer_format: null, files: [], result, replies: [], replies_written: [], can_change: false, versions: [] }
    const roster = { student, submission_id: 50, enrolled: true, result }
    const sent = serve({ ...base(me), 'GET /assignments/30': work({ kind: 'assignment', mine: null, counts: { students: 1, submitted: 1, late: 0, graded: 0 } }), 'GET /offerings/7': CLASS, 'GET /assignments/30/submissions': [roster], 'GET /submissions/50': answer, 'POST /submissions/50/give-back': answer })
    open('/work/30?student=11')
    await userEvent.click(await find('button', 'Give back'))
    await userEvent.type(screen.getByLabelText(/^Message to the student/), 'Wrong file')
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Give back' }))
    await waitFor(() => expect(sent.find((s) => s.path === '/submissions/50/give-back')?.body).toEqual({ note: 'Wrong file' }))
  })
  it('has all weeks ready, and fills in a DQ without choosing the week', async () => {
    const list: AssignmentOut[] = []
    const counts = { students: 2, submitted: 0, late: 0, graded: 0 }
    const sent = serve({
      ...base(me), 'GET /academic-sessions': [{ ...CLASS.academic_session, start_date: '2026-12-07', end_date: '2027-01-29', weeks: 8, class_weekdays: [1, 2, 3, 4, 5], holidays: [], class_days: 40 }], 'GET /offerings/7': CLASS, 'GET /offerings/7/assignments': () => [...list],
      'POST /offerings/7/assignments': () => { const a = work({ week_no: 3, title: 'Week 3 DQ 1', counts, mine: null }); list.push(a); return a },
    })
    open('/classes/7/work')
    await waitFor(() => expect(screen.getAllByText('Not added yet')).toHaveLength(8), { timeout: 5000 })
    await userEvent.click(within(screen.getByRole('region', { name: 'Week 3' })).getByRole('link', { name: 'Add questions' }))
    expect(await screen.findByLabelText(/^Question 1/)).toBeVisible()
    await userEvent.click(screen.getByRole('tab', { name: 'DQs (0)' }))
    await userEvent.type(await screen.findByLabelText(/^DQ 1/), 'Why?')
    await userEvent.click(screen.getByRole('button', { name: 'Publish' }))
    expect(await find('button', 'Add another DQ')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Week 3 DQ 1' })).toBeVisible()
    expect(sent.find((s) => s.method === 'POST' && s.path === '/offerings/7/assignments')!.body).toMatchObject({ kind: 'discussion', week_no: 3, title: 'Week 3 DQ 1', questions: ['Why?'], due_at: null, publish: true })
  })
  it('shows days instead of a percent, who joined late, and warns before the session has started', async () => {
    const who = (id: number, more: object) => ({ student_id: id, student_no: String(id), full_name: `Student ${id}`, enrolled: true, photo_id: null, present: 1, late: 0, absent: 0, late_as_absent: 0, points: 1, percent: 2.5, marks: null, days: 1, ...more })
    const summary = { offering_id: 7, total_days: 1, session_start: '2026-12-07', session_days: 40, rule: { lp_weight: 1, max_marks: 68, late_streak: 3 }, students: [who(11, { joined_on: '2026-12-07', class_days: 40 }), who(12, { joined_on: '2026-12-21', class_days: 28 })] }
    const planned = { ...CLASS, academic_session: { ...CLASS.academic_session, name: 'Dec-Jan', status: 'planned' } }
    serve({ ...base(person('admin')), 'GET /offerings/7': planned, 'GET /offerings/7/attendance/day': day, 'GET /offerings/7/attendance': [], 'GET /offerings/7/attendance/summary': summary })
    open('/classes/7/attendance')
    expect(await screen.findByText('Dec-Jan has not started yet.', {}, { timeout: 5000 })).toBeVisible()
    expect(await screen.findAllByText('1 of 1')).toHaveLength(2)
    expect(screen.getAllByText(/^Joined/)).toHaveLength(1) // only the one who came late
    await userEvent.click(screen.getByRole('link', { name: 'Summary' }))
    expect(await screen.findByText('Mon 7 Dec')).toBeVisible()
    expect(screen.getByText('40 class days')).toBeVisible()
    expect(screen.getByText('28 class days')).toBeVisible()
  })
  it('shows a corrected mark, without boxes to change it', async () => {
    const student = { id: 11, login_id: '1', full_name: 'Asha Rai', role: 'student', photo_id: null }
    const result = { ...RESULT, status: 'graded' as const, marks: 6, final_marks: 6, outside_app: true, correction: { by: 'College Office', locked: true } }
    serve({ ...base(me), 'GET /assignments/30': work({ kind: 'assignment', counts: { students: 1, submitted: 1, late: 0, graded: 1 }, mine: null }), 'GET /offerings/7': CLASS, 'GET /assignments/30/submissions': [{ student, enrolled: true, submission_id: 40, result }] })
    open('/work/30')
    await userEvent.click(await find('button', /Asha Rai/))
    expect(await screen.findByText(/College Office set this mark, so it stays/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Save marks' })).toBeNull()
  })
  it('leaves the marking page without a crash, also where scrolling returns a promise', async () => {
    const student = { id: 11, login_id: '1', full_name: 'Asha Rai', role: 'student', photo_id: null }
    const old = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = () => Promise.resolve() as unknown as void // new Chrome does this
    try {
      serve({ ...base(me), 'GET /assignments/30': work({ kind: 'assignment', counts: { students: 1, submitted: 0, late: 0, graded: 0 }, mine: null }), 'GET /offerings/7': CLASS, 'GET /assignments/30/submissions': [{ student, enrolled: true, submission_id: null, result: RESULT }] })
      open('/work/30?student=11')
      expect(await screen.findByLabelText('Marks out of 10', {}, { timeout: 5000 })).toBeVisible()
      await userEvent.click(screen.getByRole('tab', { name: 'The task' }))
      expect(screen.queryByLabelText('Marks out of 10')).toBeNull()
      expect(screen.getByRole('tab', { name: 'The task' })).toBeVisible()
    } finally { Element.prototype.scrollIntoView = old }
  })
  it('marks an answer, and must give a reason to remove the late cut', async () => {
    const student = { id: 11, login_id: '1', full_name: 'Asha Rai', role: 'student', photo_id: null }
    const result = { ...RESULT, status: 'late' as const, submitted_at: '2026-12-20T00:00:00', late_days: 2, penalty_percent: 20 }
    const sent = serve({
      ...base(me), 'GET /assignments/30': work({ kind: 'assignment', counts: { students: 1, submitted: 1, late: 1, graded: 0 }, mine: null }), 'GET /offerings/7': CLASS,
      'GET /assignments/30/submissions': [{ student, enrolled: true, submission_id: 40, result }], 'GET /submissions/40': { id: 40, assignment_id: 30, student, answer_text: 'My answer', answer_format: null, files: [], result, replies: [], replies_written: [] }, 'PUT /submissions/40/grade': {},
    })
    open('/work/30')
    await userEvent.click(await find('button', /Asha Rai/))
    expect(await screen.findByText('My answer')).toBeVisible()
    await userEvent.type(screen.getByLabelText('Marks out of 10'), '10')
    expect(screen.getByText('8 after 20% is cut for being late')).toBeVisible()
    await userEvent.click(screen.getByLabelText('Don’t cut marks for being late'))
    await userEvent.type(screen.getByLabelText('Reason'), 'was ill')
    await userEvent.click(screen.getByRole('button', { name: 'Save marks' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ marks: '10', feedback: null, waive_penalty: true, waive_reason: 'was ill' }))
  })
})

describe('admin', () => {
  const me = person('admin', { full_name: 'College Office' })
  const student: StudentOut = {
    id: 11, login_id: '115472', student_no: '115472', full_name: 'Asha Rai', email: null, phone: null, program: CLASS.program, section: CLASS.section, batch_year: 2025, date_of_birth: null, guardian_name: null, guardian_phone: null, address: null, is_active: true, study_status: 'studying', must_change_password: true, no_login: false, coming_back: false, photo_id: null,
  }
  const routes = { ...base(me), 'GET /admin/programs': [{ ...CLASS.program, total_credits: null, is_active: true }], 'GET /admin/students': [student], 'GET /admin/programs/1/sections': [], 'GET /admin/students/11': student }
  it('finds students, and resets a password only after a yes', async () => {
    const sent = serve({ ...page, 'POST /admin/users/11/reset-password': { temporary_password: 'Kite-River-42', temporary_password_expires_at: '2026-12-28T00:00:00' } })
    open('/students')
    expect(await screen.findByText('1 student', {}, { timeout: 5000 })).toBeVisible()
    await userEvent.click(await find('button', 'Asha Rai'))
    await userEvent.click(await find('button', 'More'))
    await userEvent.click(await find('button', 'Reset password'))
    expect(sent.some((s) => s.method === 'POST' && s.path.includes('reset'))).toBe(false)
    await userEvent.click(within(await find('dialog', 'Reset password?')).getByRole('button', { name: 'Reset' }))
    expect(await screen.findByText('Kite-River-42')).toBeVisible()
  })
  it('shows students by status: studying, dropped out, passed out, login off or all', async () => {
    const off = { ...student, id: 12, full_name: 'Bina Karki', is_active: false }
    const left = { ...student, id: 13, full_name: 'Chet Lama', study_status: 'dropped_out' as const }
    const by: Record<string, StudentOut[]> = { studying: [student, off], dropped_out: [left], passed_out: [], login_off: [off], all: [student, off, left] }
    serve({ ...routes, 'GET /admin/students': (s: { path: string }) => by[new URLSearchParams(s.path.split('?')[1]).get('show')!] })
    open('/students')
    await find('button', 'Asha Rai')
    expect(within(screen.getByRole('table')).getByText('Login off')).toBeVisible() // still studies
    await userEvent.selectOptions(screen.getByLabelText('Status'), 'Dropped out')
    expect(await find('button', 'Chet Lama')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Asha Rai' })).toBeNull()
    expect(within(screen.getByRole('table')).getByText('Dropped out')).toBeVisible()
    await userEvent.selectOptions(screen.getByLabelText('Status'), 'Passed out')
    expect(await screen.findByText('Nobody has passed out yet.')).toBeVisible()
    await userEvent.selectOptions(screen.getByLabelText('Status'), 'All')
    expect(await screen.findByText('3 students')).toBeVisible()
  })
  const classes = ['Information Technology, BIT-N (Nov-Dec 2026)']
  const status = (n: number) => ({ 'POST /admin/students/status': (s: { body: unknown }) => (s.body as { student_ids: number[] }).student_ids.slice(0, n).map((id) => ({ id, login_id: String(id), full_name: id === 11 ? 'Asha Rai' : 'Bina Karki', classes: id === 11 ? classes : [] })) })
  it('marks a student as dropped out, after showing the classes they leave', async () => {
    const sent = serve({ ...page, ...status(1) })
    open('/students/11')
    await userEvent.click(await find('button', 'More'))
    await userEvent.click(screen.getByRole('button', { name: 'Mark as dropped out' }))
    const form = within(await find('dialog', 'Mark Asha Rai as dropped out'))
    expect(form.getByText(classes[0]!)).toBeVisible()
    await userEvent.click(form.getByRole('button', { name: 'Mark as dropped out' }))
    expect(sent.filter((s) => s.method === 'POST' && s.path.startsWith('/admin')).map((s) => s.path)).toEqual(['/admin/students/status?preview=true']) // the reason is missing
    await userEvent.type(form.getByLabelText(/^Reason/), 'Moved to Pokhara')
    await userEvent.click(form.getByRole('button', { name: 'Mark as dropped out' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'POST' && s.path === '/admin/students/status')?.body).toEqual({ student_ids: [11], status: 'dropped_out', on_date: expect.stringMatching(/^\d{4}-\d\d-\d\d$/), reason: 'Moved to Pokhara' }))
  })
  it('marks several students as passed out together', async () => {
    const sent = serve({ ...page, ...status(2), 'GET /admin/students': [student, { ...student, id: 12, full_name: 'Bina Karki' }] })
    open('/students')
    await userEvent.click(await screen.findByLabelText('Select everyone on this page', {}, { timeout: 5000 }))
    await userEvent.click(screen.getByRole('button', { name: 'Mark as passed out' }))
    const form = within(await find('dialog', 'Mark 2 students as passed out'))
    expect(form.getByText(`${classes[0]} (1 student)`)).toBeVisible()
    await userEvent.click(form.getByRole('button', { name: 'Mark as passed out' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'POST' && s.path === '/admin/students/status')?.body).toMatchObject({ student_ids: [11, 12], status: 'passed_out', reason: null }))
    await waitFor(() => expect(screen.queryByText('2 selected')).toBeNull())
  })
  it('brings a dropped out student back to New students, and shows every change of the status', async () => {
    const left = { ...student, study_status: 'dropped_out' as const }
    const change = { status: 'dropped_out', on_date: '2026-12-01', reason: 'Moved to Pokhara', session: 'Nov-Dec 2026', made_by: 'College Office', made_at: '2026-12-02T05:00:00' }
    const sent = serve({ ...page, 'GET /admin/students/11': left, 'GET /students/11': { ...detail, student: { ...profile, ...left, status_on: '2026-12-01', private: { ...profile.private, statuses: [change] } } }, 'GET /admin/programs/1/sections': [{ id: 3, program_id: 1, name: 'M', batch_year: null, is_active: true }], 'POST /admin/students/11/bring-back': student })
    open('/students/11')
    expect(await screen.findByText('Dropped out on 1 Dec 2026', {}, { timeout: 5000 })).toBeVisible()
    expect(screen.getByText('Moved to Pokhara')).toBeVisible()
    expect(screen.getByText('Nov-Dec 2026, by College Office')).toBeVisible()
    for (const name of ['More', 'Mark as dropped out', 'Reset password', 'Turn login off', 'Delete']) expect(screen.queryByRole('button', { name })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Bring back' }))
    const form = within(await find('dialog', 'Bring Asha Rai back'))
    expect(form.queryByLabelText(/^Section/)).toBeNull() // it is chosen on the page New students
    await userEvent.type(form.getByLabelText(/^Reason/), 'Came back')
    await userEvent.click(form.getByRole('button', { name: 'Bring back' }))
    await waitFor(() => expect(sent.find((s) => s.path.endsWith('bring-back'))?.body).toEqual({ reason: 'Came back' }))
  })
  it('imports only after the check, and lists every wrong row', async () => {
    let good = false
    const sent = serve({ ...routes, 'POST /admin/students/import': () => (good ? { created: [{ id: null, login_id: '1', full_name: 'New One', temporary_password: null, temporary_password_expires_at: null }], preview: true, columns: { student_no: 'Roll No' } } : fail(422, { message: 'Nothing was imported', errors: [{ line: 2, error: 'No program XYZ' }] })) })
    open('/students')
    await userEvent.click(await find('button', 'Import Excel'))
    const upload = async () => userEvent.upload(document.querySelector<HTMLInputElement>('dialog input[type=file]')!, new File(['x'], 'list.csv', { type: 'text/csv' }))
    await upload()
    expect(await screen.findByText('Row 2: No program XYZ')).toBeVisible()
    good = true
    await upload()
    expect(await screen.findByText('1 student will be added')).toBeVisible()
    expect(sent.filter((s) => s.method === 'POST' && s.path.includes('import')).every((s) => s.path.endsWith('preview=true'))).toBe(true)
  })
  const item = (id: number, kind: 'discussion' | 'assignment', week_no: number, marks: number | null, more: object = {}) => ({ assignment_id: id, kind, label: `W${week_no}`, week_no, title: `Work ${id}`, max_marks: kind === 'assignment' ? 20 : 10, marks, status: marks === null ? 'missing' : 'graded', outside_app: false, counted: marks !== null, ...more })
  const days = Array.from({ length: 13 }, (_, i) => `2026-12-${String(i + 7).padStart(2, '0')}`).map((date, i) => ({ date, for_day: date, status: ['P', 'P', 'P', 'LP', 'A'][i], on_leave: false })).filter((d) => d.status)
  const calendar = { session_start: '2026-12-07', session_end: '2026-12-18', today: '2026-12-15', class_weekdays: [1, 2, 3, 4, 5], holidays: [{ date: '2026-12-16', name: 'Sports day' }], joined_on: '2026-12-07', changes: [], days }
  const work = (id: number, status: string, due_at: string) => ({ assignment_id: id, kind: 'assignment', week_no: 1, title: `Essay ${id}`, max_marks: 20, due_at, submission_id: null, result: { ...RESULT, status, final_marks: status === 'graded' ? 18 : null } })
  const parts = [{ component_id: null, name: 'Attendance', type: 'attendance', max_marks: 68, earned: 6.8, note: null }, { component_id: 1, name: 'Assignments', type: 'assignment', max_marks: 40, earned: 18, note: null }]
  const classOf = { offering: CLASS, enrolled: true, attendance: { score: { ...SCORE, days: 5, present: 3, late: 1, absent: 1, points: 4, percent: 10, class_days: 40 }, ...calendar }, work: [work(1, 'graded', '2020-01-01T00:00:00'), work(2, 'missing', '2020-01-01T00:00:00'), work(3, 'missing', '2099-01-01T00:00:00')], parts, so_far: { total: 24.8, max_total: 108 }, grade: null }
  const field = (key: string, label: string, value: string | null = null, more: Partial<DetailField> = {}): DetailField => ({ key, label, column: label, kind: 'text', max: 80, options: [], value, country: null, within: null, districts: {}, ...more })
  const details: DetailGroup[] = [
    { key: 'identity', title: 'Identity', fields: [field('date_of_birth', 'Date of birth', '2005-05-01', { kind: 'date' }), field('gender', 'Gender', null, { kind: 'choice', options: ['Female', 'Male', 'Other'] }), field('national_id', 'National ID number')] },
    { key: 'contact', title: 'Contact', fields: [field('phone', 'Phone', null, { kind: 'phone', max: 30 }), field('second_email', 'Second email', null, { kind: 'email' })] },
    { key: 'present', title: 'Present address', fields: [field('address', 'Address line 1', 'Pokhara'), field('address_city', 'City', null, { column: 'Present address: City' })] },
  ]
  const profile = { ...student, status_on: null, private: { statuses: [], details, date_of_birth: '2005-05-01', guardian_name: 'Ram Rai', guardian_phone: '98', address: 'Pokhara' } }
  const detail = { student: profile, sessions: [SESSION, { ...SESSION, id: 4, name: 'Sep-Oct 2026', status: 'completed' }], academic_session_id: 5, classes: [classOf] }
  const course = (code: string, letter: string | null) => ({ code, name: `Course ${code}`, credits: 3, earned: letter ? 3 : 0, letter, points: letter ? 4 : null, status: letter ? 'completed' : 'enrolled' })
  const history = {
    student: { id: 11, student_no: '115472', full_name: 'Asha Rai' }, program: { code: 'BIT', name: 'BIT', total_credits: 120, started: '2026-07-06', active: true, status: 'studying', status_on: null }, gpa: 3.5, letter: 'B', credits: 6, credits_missing: false,
    sessions: [
      { name: 'Sep-Oct 2026', start_date: '2026-09-07', end_date: '2026-10-30', running: false, courses: [course('C1', 'A')], credits: 6, gpa: 4, letter: 'A', gpa_in_all: 3.5 },
      { name: 'Nov-Dec 2026', start_date: '2026-11-09', end_date: '2027-01-01', running: true, courses: [course('C2', null)], credits: 0, gpa: null, letter: null, gpa_in_all: 3.5 },
    ],
  }
  const page = { ...routes, 'GET /students/11': detail, 'GET /admin/students/11/history': history }
  const figure = (name: string) => screen.getByText(name, { selector: 'dt' }).nextElementSibling!.textContent
  it('shows a student on a full page: numbers, subjects, details and the history by session', async () => {
    serve(page)
    open('/students/11')
    expect(await find('heading', 'Asha Rai')).toBeVisible()
    await screen.findByText('GPA in all 3.50', { exact: false })
    expect([figure('GPA'), figure('Credits'), figure('Attendance now'), figure('Work not handed in')]).toEqual(['3.50', '6 of 120', '80%', '1']) // work that is not due yet is not counted
    const row = screen.getAllByRole('button', { name: CLASS.subject.name })[0]!.closest('tr')!
    expect(within(row).getAllByRole('cell').map((c) => c.textContent).slice(1, 5)).toEqual(['4 of 580%', '18 / 40', '–', '24.8 / 108'])
    expect(screen.queryByText('Essay 1')).toBeNull()
    await userEvent.click(row)
    expect(screen.getByRole('link', { name: 'Essay 1' })).toHaveAttribute('href', '/work/1?student=11')
    for (const text of ['Ram Rai', 'Pokhara', '1 May 2005', '6 Jul 2026']) expect(screen.getByText(text)).toBeVisible()
    expect(figure('Email')).toBe('–') // a detail without a value keeps its line
    const sessions = [...document.querySelectorAll('.timeline > li')].map((x) => x.querySelector('header')!.textContent!.replace('Sept', 'Sep'))
    expect(sessions).toEqual(['Nov-Dec 20269 Nov to 1 JanRunning nowgrades come at the end', 'Sep-Oct 20267 Sep to 30 OctGPA 4.006 credits, GPA in all 3.50'])
  })
  it('shows all details in groups, with a dash where nothing is known', async () => {
    serve(page)
    open('/students/11')
    const group = await screen.findByRole('region', { name: 'Identity' }, { timeout: 5000 })
    expect([...group.querySelectorAll('dl > div')].map((x) => x.textContent)).toEqual(['Date of birth1 May 2005', 'Gender–', 'National ID number–'])
    expect(within(screen.getByRole('region', { name: 'Present address' })).getByText('City').nextElementSibling).toHaveTextContent('–')
  })
  it('edits the details in groups and sends only what changed', async () => {
    const sent = serve({ ...page, 'GET /admin/students/11': { ...student, details }, 'PUT /admin/students/11': { ...student, details } })
    open('/students/11')
    await userEvent.click(await find('button', 'Edit'))
    const form = within(await find('dialog', 'Edit Asha Rai'))
    const group = (name: string) => form.getByText(name, { selector: 'summary b' }).closest('details')!
    expect(group('Identity').querySelector('summary')).toHaveTextContent('1 of 3 filled in')
    expect(group('Contact').querySelector('summary')).toHaveTextContent('empty')
    expect([...document.querySelectorAll('.form-group')].some((d) => (d as HTMLDetailsElement).open)).toBe(false)
    await userEvent.type(within(group('Contact')).getByLabelText('Second email'), 'wrong')
    group('Contact').open = false
    await userEvent.click(form.getByRole('button', { name: 'Save' }))
    expect(group('Contact').open).toBe(true) // the wrong box can be seen
    expect(sent.some((s) => s.method === 'PUT')).toBe(false)
    await userEvent.type(within(group('Contact')).getByLabelText('Second email'), '@example.com')
    await userEvent.selectOptions(within(group('Identity')).getByLabelText('Gender'), 'Female')
    await userEvent.clear(within(group('Present address')).getByLabelText('Address line 1'))
    await userEvent.click(form.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ student_no: '115472', full_name: 'Asha Rai', program_id: 1, section_id: CLASS.section.id, batch_year: 2025, details: { second_email: 'wrong@example.com', gender: 'Female', address: null } }))
  })
  it('adds a student with an empty form of all details', async () => {
    const empty = details.map((g) => ({ ...g, fields: g.fields.map((f) => ({ ...f, value: null })) }))
    const sent = serve({ ...page, 'GET /admin/student-details': empty, 'POST /admin/students': { student, temporary_password: 'Kite-River-42', temporary_password_expires_at: '2026-12-28T00:00:00' } })
    open('/students')
    await userEvent.click(await find('button', 'Add student'))
    const form = within(await find('dialog', 'Add student'))
    await userEvent.selectOptions(await form.findByLabelText('Program'), '1')
    await userEvent.type(form.getByLabelText(/^Student ID/), '115999')
    await userEvent.type(form.getByLabelText(/^Full name/), 'New One')
    await userEvent.type(form.getByLabelText('National ID number'), '12-34')
    await userEvent.click(form.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'POST' && s.path === '/admin/students')?.body).toMatchObject({ student_no: '115999', full_name: 'New One', program_id: 1, details: { national_id: '12-34' } }))
    expect(await screen.findByText('Kite-River-42')).toBeVisible()
  })
  it('shows a student their own details, only to read', async () => {
    const mine = person('student', { student: { student_no: '115472', program: CLASS.program, section: CLASS.section, batch_year: 2025, study_status: 'studying', date_of_birth: null, guardian_name: null, guardian_phone: null, address: null } })
    const sent = serve({ ...base(mine), 'GET /me/details': details })
    open('/profile')
    expect(await screen.findByText('1 May 2005', {}, { timeout: 5000 })).toBeVisible()
    const contact = screen.getByRole('region', { name: 'Contact' })
    expect([...contact.querySelectorAll('dt')].map((x) => x.textContent)).toEqual(['Second email']) // phone and email stand above
    expect(screen.getByText('Is your phone or email wrong? The college office changes it.')).toBeVisible()
    expect(screen.queryByRole('button', { name: /^Edit/ })).toBeNull()
    expect(sent.some((s) => s.path.startsWith('/admin'))).toBe(false)
  })
  it('shows every day of the session in the attendance of a student', async () => {
    serve(page)
    open('/students/11')
    const table = await screen.findByRole('table', { name: `Attendance in ${CLASS.subject.name}` }, { timeout: 5000 })
    expect(within(table).getAllByRole('cell').map((c) => c.textContent)).toEqual([
      '7 Dec P', '8 Dec P', '9 Dec P', '10 Dec LP', '11 Dec A', '14 Dec not taken', '15 Dec not taken', '16 Dec H', '17 Dec –', '18 Dec –'])
    expect(screen.getByText('Absent', { selector: 'dt' }).nextElementSibling).toHaveTextContent('Fri 11 Dec')
    expect(screen.getByText('Holiday', { selector: 'dt' }).nextElementSibling).toHaveTextContent('Wed 16 Dec (Sports day)')
    expect(screen.getByText(/Of the whole session: 10% \(4 of 40 class days\)/)).toBeVisible()
    await userEvent.click(screen.getAllByRole('button', { name: CLASS.subject.name })[1]!)
    expect(screen.queryByRole('table', { name: /^Attendance in/ })).toBeNull()
  })
  it('asks for another session, and has the account tools under More', async () => {
    const sent = serve({ ...page, 'PATCH /admin/users/11/active': { is_active: false } })
    open('/students/11')
    await userEvent.selectOptions(await screen.findByLabelText('Session', {}, { timeout: 5000 }), 'Sep-Oct 2026')
    await waitFor(() => expect(sent.at(-1)!.path).toBe('/students/11?academic_session=4'))
    await userEvent.click(await find('button', 'More'))
    await userEvent.click(screen.getByRole('button', { name: 'Turn login off' }))
    expect(sent.some((s) => s.method === 'PATCH')).toBe(false)
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Turn off' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PATCH')?.body).toEqual({ is_active: false }))
  })
  it('goes back to the same list, with its search and filters', async () => {
    serve(page)
    open('/students?find=asha&show=all')
    await userEvent.click(await find('button', 'Asha Rai'))
    await userEvent.click((await screen.findAllByRole('link', { name: 'Students' })).find((x) => x.className === 'back')!)
    expect(await screen.findByPlaceholderText('Name or ID')).toHaveValue('asha')
    expect(screen.getByLabelText('Status')).toHaveValue('all')
  })
  it('shows a teacher no GPA, history, private details or account tools', async () => {
    const sent = serve({ ...base(person('teacher')), 'GET /students/11': { ...detail, student: { ...profile, private: null } } })
    open('/students/11')
    expect(await find('heading', 'Asha Rai')).toBeVisible()
    expect(figure('Attendance now')).toBe('80%')
    for (const text of ['GPA', 'Credits', 'Academic history', 'Guardian', 'Date of birth', 'Address', 'More', 'Edit']) expect(screen.queryByText(text)).toBeNull()
    expect(sent.some((s) => s.path.startsWith('/admin'))).toBe(false)
  })
  it('shows a student’s marks week by week, a dash without a mark, and the total so far', async () => {
    const parts = [{ component_id: null, name: 'Attendance', type: 'attendance', max_marks: 50, earned: null, note: null }, { component_id: null, name: 'DQs', type: 'discussion', max_marks: 20, earned: 9, note: '1 of 2 marked' }]
    serve({ ...routes, 'GET /offerings/7/grades/students/11': { offering: CLASS, student: { id: 11, student_no: '115472', full_name: 'Asha Rai' }, dqs: [item(1, 'discussion', 1, 9), item(2, 'discussion', 1, null)], assignments: [item(3, 'assignment', 1, null, { counted: true }), item(4, 'assignment', 2, null, { counted: true, status: 'submitted' })], parts, attendance: SCORE, so_far: { total: 9, max_total: 110 }, grade: null, session_ended: false, published: false } })
    open('/classes/7/grades/11')
    await screen.findByText('Work 1', {}, { timeout: 5000 })
    const row = (text: string) => within(screen.getByText(text).closest('tr')!).getAllByRole('cell').slice(-2).map((c) => c.textContent)
    expect(row('Work 2')).toEqual(['20', '9']) // both DQs of week 1 in one row
    expect(screen.getByText('Work 2').closest('small')).toHaveTextContent('Work 2, – of 10')
    expect(row('Work 3')).toEqual(['20', '0']) // never handed in, closed
    expect(row('Work 4')).toEqual(['20', '–']) // handed in, waits for its mark
    expect(screen.getByText('Week 8')).toBeVisible()
    expect(row('Total so far')).toEqual(['9', '110'])
  })
  it('adds an extra part to one class, and asks before it removes one with marks', async () => {
    const part = { id: 5, name: 'Class participation', type: 'other', max_marks: 10, typed: true, class_only: true }
    const book = { offering: CLASS, parts: [{ id: null, name: 'Attendance', type: 'attendance', max_marks: 50, typed: false, class_only: false }, part], students: [{ student: { id: 11, student_no: '1', full_name: 'Asha Rai' }, parts: [null, 8], corrections: [null, null], so_far: { total: 8, max_total: 60 }, grade: null }], can_edit: true, can_change_parts: true, session_ended: false, published: false, published_at: null, can_publish: false }
    const sent = serve({ ...routes, 'GET /offerings/7/grades': book, 'PUT /offerings/7/grade-parts': {} })
    open('/classes/7/grades')
    await userEvent.click(await find('button', 'Extra parts'))
    await userEvent.click(await find('button', 'Remove Class participation'))
    await userEvent.click(screen.getByRole('button', { name: 'Add a part' }))
    await userEvent.type(screen.getByLabelText('Name of part 1'), 'Project')
    await userEvent.type(screen.getByLabelText('Full marks of part 1'), '15')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText(/already has marks for 1 student/)).toBeVisible()
    expect(sent.some((s) => s.method === 'PUT')).toBe(false)
    await userEvent.click(within(await find('dialog', /^Remove Class participation/)).getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ remove_marks: true, parts: [{ id: null, name: 'Project', max_marks: '15' }] }))
  })
  it('makes new passwords only for the people who are ticked, and downloads the file', async () => {
    const save = vi.fn(() => 'blob:x')
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: save, revokeObjectURL: vi.fn() }))
    const waiting = [11, 12].map((id) => ({ id, login_id: `S${id}`, full_name: `Student ${id}`, temporary_password_expires_at: '2026-12-30T00:00:00' }))
    const sent = serve({ ...routes, 'GET /admin/users/temporary-passwords': waiting, 'POST /admin/users/temporary-passwords': [{ ...waiting[0], temporary_password: 'Kite-42' }] })
    open('/students')
    await userEvent.click(await find('button', 'Passwords'))
    await userEvent.click(await screen.findByLabelText('Student 12'))
    await userEvent.click(screen.getByRole('button', { name: 'Make new and download' }))
    expect(await screen.findByText(/1 new password made/)).toBeVisible()
    expect(sent.find((s) => s.method === 'POST' && s.path.includes('temporary'))!.body).toEqual({ user_ids: [11] })
    expect(save).toHaveBeenCalledTimes(1)
  })
  it('imports sessions, and shows the dates before saving', async () => {
    const row = { name: 'Dec-Jan', start_date: '2026-12-07', end_date: '2027-01-29', weeks: 8, class_weekdays: [1, 2, 3, 4, 5], holidays: [{ date: '2026-12-25', name: 'Christmas' }], class_days: 39 }
    const sent = serve({ ...routes, 'GET /admin/academic-sessions': [], 'POST /admin/academic-sessions/import': { created: [row], preview: true, columns: { session: 'session' } } })
    open('/courses?tab=sessions')
    await userEvent.click(await find('button', 'Import sessions'))
    await userEvent.upload(document.querySelector<HTMLInputElement>('dialog input[type=file]')!, new File(['x'], 's.csv', { type: 'text/csv' }))
    expect(await screen.findByText('Mon, Tue, Wed, Thu, Fri')).toBeVisible()
    expect(screen.getByText('Christmas, Fri 25 Dec')).toBeVisible()
    expect(sent.some((s) => s.path.endsWith('preview=false'))).toBe(false)
    await userEvent.click(await find('button', 'Import'))
    expect(await screen.findByText('1 session added as “Planned”.')).toBeVisible()
  })
  it('imports the subjects of a program', async () => {
    const sent = serve({ ...routes, 'GET /admin/programs/1': { ...CLASS.program, total_credits: null, is_active: true }, 'GET /admin/programs/1/subjects': [], 'POST /admin/programs/1/subjects/import': { created: [{ code: 'CSE101', name: 'Python', credits: 3 }], preview: true, columns: { subject_code: 'Code' } } })
    open('/courses/programs/1')
    await userEvent.click(await find('button', 'Import subjects'))
    await userEvent.upload(document.querySelector<HTMLInputElement>('dialog input[type=file]')!, new File(['x'], 's.csv', { type: 'text/csv' }))
    await userEvent.click(await find('button', 'Import'))
    expect(await screen.findByText(/^1 subject added/)).toBeVisible()
    expect(sent.filter((s) => s.path.includes('import')).map((s) => s.path.split('=')[1])).toEqual(['true', 'false'])
  })
})

describe('resources', () => {
  const doc = { id: 1, offering_id: 7, title: 'Week 1 slides', description: 'Read pages 1 to 10', file: { id: 50, name: 'week1.pptx', mime_type: 'application/vnd.ms-powerpoint', size_bytes: 2_097_152 }, url: null, created_at: '2026-12-20T05:00:00', i_opened: null, opened: null, students: null, reactions: { counts: {}, mine: null }, questions: 0, open_questions: 0 }
  const link = { ...doc, id: 2, title: 'C compiler', description: null, file: null, url: 'https://www.programiz.com/c' }
  const page = (more = {}) => ({ documents: [doc], links: [link], can_edit: true, can_react: false, other_classes: [{ id: 8, section: 'M' }], max_file_mb: 50, ...more })
  it('a student opens documents and links, and can change nothing', async () => {
    serve({ ...base(person('student')), 'GET /offerings/7': CLASS, 'GET /offerings/7/resources': page({ can_edit: false, other_classes: [] }) })
    open('/classes/7/resources')
    const row = within((await find('button', 'Week 1 slides')).closest('tr')!)
    expect(row.getByText('PPTX')).toBeVisible()
    expect(row.getByRole('button', { name: 'Download Week 1 slides' })).toBeVisible()
    const a = screen.getByRole('link', { name: 'C compiler' })
    expect(a).toHaveAttribute('href', 'https://www.programiz.com/c')
    expect(a).toHaveAttribute('rel', 'noopener noreferrer') // the other website learns nothing about the portal
    expect(screen.getByRole('link', { name: 'Resources' })).toHaveAttribute('href', '/classes/7/resources')
    expect(screen.queryByRole('button', { name: /^(Add|Change|Remove)/ })).toBeNull()
  })
  it('a teacher adds a document to two sections at once', async () => {
    const sent = serve({ ...base(person('teacher')), 'GET /offerings/7': CLASS, 'GET /offerings/7/resources': page({ documents: [], links: [] }), 'POST /offerings/7/resources': doc })
    open('/classes/7/resources')
    await userEvent.click(await find('button', 'Add a document'))
    const dialog = within(screen.getByRole('dialog', { hidden: true }))
    const input = document.querySelector<HTMLInputElement>('dialog input[type=file]')!
    await userEvent.upload(input, new File(['MZ'], 'game.exe'), { applyAccept: false })
    expect(dialog.getByText(/this kind of file is not allowed/)).toBeInTheDocument()
    await userEvent.upload(input, new File(['%PDF'], 'Chapter 1.pdf', { type: 'application/pdf' }))
    expect(dialog.getByLabelText('Name')).toHaveValue('Chapter 1')
    await userEvent.click(dialog.getByLabelText('Section M'))
    await userEvent.click(dialog.getByRole('button', { name: 'Add', hidden: true }))
    await waitFor(() => expect(sent.some((s) => s.method === 'POST' && s.path === '/offerings/7/resources')).toBe(true))
    const form = sent.find((s) => s.path === '/offerings/7/resources' && s.method === 'POST')!.body as FormData
    expect([form.get('title'), (form.get('file') as File).name, form.get('also_in'), form.get('url')]).toEqual(['Chapter 1', 'Chapter 1.pdf', '8', null])
    expect(await screen.findByText('Document added')).toBeVisible()
  })
  it('a wrong web address shows the server’s reason and keeps what was typed', async () => {
    serve({ ...base(person('admin')), 'GET /offerings/7': CLASS, 'GET /offerings/7/resources': page(), 'POST /offerings/7/resources': fail(422, 'Write a full web address') })
    open('/classes/7/resources')
    await userEvent.click(await find('button', 'Add a link'))
    const dialog = within(screen.getByRole('dialog', { hidden: true }))
    await userEvent.type(dialog.getByLabelText('Name'), 'Video')
    await userEvent.type(dialog.getByLabelText('Web address'), 'hello')
    await userEvent.click(dialog.getByRole('button', { name: 'Add', hidden: true }))
    expect(await dialog.findByText('Write a full web address')).toBeInTheDocument()
    expect(dialog.getByLabelText('Web address')).toHaveValue('hello')
  })
  it('asks before removing', async () => {
    const sent = serve({ ...base(person('teacher')), 'GET /offerings/7': CLASS, 'GET /offerings/7/resources': page(), 'DELETE /resources/1': undefined })
    open('/classes/7/resources')
    await userEvent.click(await find('button', 'Remove Week 1 slides'))
    expect(sent.some((s) => s.method === 'DELETE')).toBe(false)
    await userEvent.click(within(screen.getByRole('dialog', { hidden: true })).getByRole('button', { name: 'Remove', hidden: true }))
    await waitFor(() => expect(sent.some((s) => s.method === 'DELETE' && s.path === '/resources/1')).toBe(true))
  })
  it('a notification about a new resource opens the page', async () => {
    serve({ ...base(person('student')), 'GET /me/notifications': { items: [{ id: 1, kind: 'work', title: 'New resource in CSE 105', body: 'Week 1 slides', data: { type: 'resource', offering_id: '7' }, created_at: '2026-12-20T05:00:00', read: false }], more: false }, 'POST /me/notifications/read-all': undefined })
    open('/notifications')
    expect(await find('link', /New resource in CSE 105/)).toHaveAttribute('href', '/classes/7/resources')
  })
})
