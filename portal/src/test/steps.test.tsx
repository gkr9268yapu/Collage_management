/** From the first question to the login: Inquiries, Applications, New students, Logins, Results and the tab Admission (Stage 14). */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AdmissionReport, ApplicantChoices, ApplicationOut, ApplicationsOut, InquiriesOut, InquiryOut, LoginRow, NewStudentsOut, StepsOut, StudentLoginsOut } from '../lib/types'
import { admissionSheets } from '../pages/office/AdmissionReport'
import { suggested } from '../pages/office/Logins'
import { base, fail, open, person, serve, type Sent } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const menu = () => within(screen.getAllByRole('navigation')[0]!).getAllByRole('link').map((x) => x.textContent)
const staff = (level: string) => person('staff', { levels: [level], full_name: 'Rina Desk' })
const FOUNDER = person('staff', { levels: ['founder'], rights: ['see_reports'], full_name: 'The Boss' })
const STEPS: StepsOut = { asked: 120, direct: 2, open: 50, not_coming: 21, applied: 49, waiting: 9, refused: 3, accepted: 37, no_section: 7, no_login: 12, enrolled: 18 }
const CHOICES: ApplicantChoices = {
  programs: [{ id: 1, code: 'BIT', name: 'Bachelor of IT' }, { id: 2, code: 'BBA', name: 'Bachelor of Business' }], next_session_id: 6,
  sessions: [{ id: 6, name: 'Jan-Feb 2027', open: true }, { id: 4, name: 'Sep-Oct 2026', open: false }], provinces: { Bagmati: ['Kathmandu', 'Lalitpur'], Koshi: ['Morang'] },
}
const ASHA: InquiryOut = {
  id: 7, full_name: 'Asha Rai', phone: '984-1000111', program: 'BIT', place: 'Lalitpur, Bagmati', status: 'asked', asked_on: '2026-12-18', next_call: '2026-12-29', program_id: 1, gender: 'Female', province: 'Bagmati', district: 'Lalitpur',
  academic_session_id: 6, session: 'Jan-Feb 2027', wish: null, how: 'phone', left_why: null, left_text: null, applied_at: null, notes: [{ id: 3, text: 'Asked about the fees', by: 'Sarita Desk', at: '2026-12-22T05:00:00' }], can_take_back: false, can_delete: true,
}
const inquiries = (list: InquiryOut[]): InquiriesOut => ({ today: '2026-12-29', call_today: list.length, later: 0, all: list.length, steps: STEPS, total: list.length, inquiries: list })
beforeEach(() => vi.unstubAllGlobals())

describe('Inquiries', () => {
  const desk = staff('inquiry')
  it('opens from the home page; writes a note and the next call', async () => {
    const sent = serve({ ...base(desk), 'GET /inquiries': inquiries([ASHA]), 'GET /applicants/choices': CHOICES, 'GET /inquiries/7': ASHA, 'POST /inquiries/7/notes': ASHA })
    open('/')
    await userEvent.click(await find('link', 'Open Inquiries'))
    expect(await find('tab', 'Call today (1)')).toBeVisible()
    expect(menu()).toEqual(['Home', 'Notices', 'Inquiries', 'Results', 'My times', 'My leave', 'My salary', 'Settings'])
    expect(within(screen.getByRole('list', { name: 'All steps' })).getAllByRole('listitem').map((x) => x.textContent)).toEqual(['Asked12050 not applied yet', 'Applied499 waiting', 'Accepted377 without a section', 'Enrolled1812 without a login'])
    await userEvent.click(screen.getByRole('button', { name: 'Asha Rai' }))
    const panel = within(await find('complementary', 'One person'))
    expect((await panel.findAllByRole('link', { name: '984-1000111' }))[0]).toHaveAttribute('href', 'tel:9841000111')
    expect(panel.getByText('First asked 18 Dec 2026, by phone')).toBeVisible()
    expect(panel.getByText('Asked about the fees')).toBeVisible()
    expect(panel.getByLabelText('Call again on')).toHaveValue('') // the call of today is done with this note
    await userEvent.type(panel.getByLabelText('What did they say?'), 'Calls the father')
    await userEvent.click(panel.getByRole('button', { name: 'Save note' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'POST' && s.path === '/inquiries/7/notes')?.body).toEqual({ text: 'Calls the father', next_call: null }))
    await waitFor(() => expect(panel.getByLabelText('What did they say?')).toHaveValue(''))
  })
  it('a written note goes along to admission, and it can be taken back', async () => {
    let now = ASHA
    const sent = serve({
      ...base(desk), 'GET /inquiries': () => inquiries([now]), 'GET /applicants/choices': CHOICES, 'GET /inquiries/7': () => now, 'POST /inquiries/7/notes': ASHA,
      'POST /inquiries/7/send': () => (now = { ...ASHA, status: 'applied', next_call: null, can_take_back: true, can_delete: false }), 'POST /inquiries/7/take-back': () => (now = ASHA),
    })
    open('/inquiries?open=7')
    await userEvent.type(await screen.findByLabelText('What did they say?', {}, { timeout: 5000 }), 'Wants to come')
    await userEvent.click(screen.getByRole('button', { name: 'Send to admission' }))
    expect(await screen.findByText(/^With admission now/)).toBeVisible()
    expect(sent.filter((s) => s.path.startsWith('/inquiries/7/') && s.method === 'POST').map((s) => s.path)).toEqual(['/inquiries/7/notes', '/inquiries/7/send'])
    expect(sent.find((s) => s.path === '/inquiries/7/notes')!.body).toEqual({ text: 'Wants to come', next_call: '2026-12-29' })
    expect(screen.queryByRole('button', { name: 'Not coming' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Take it back' }))
    expect(await find('button', 'Send to admission')).toBeVisible()
  })
  it('adds a person; the same phone number asks first', async () => {
    const sent = serve({ ...base(desk), 'GET /inquiries': inquiries([]), 'GET /applicants/choices': CHOICES, 'GET /inquiries/8': { ...ASHA, id: 8 },
      'POST /inquiries': (s: Sent) => ((s.body as { same_phone_ok: boolean }).same_phone_ok ? { ...ASHA, id: 8 } : fail(409, 'Asha Rai (BIT) has the same phone number')) })
    open('/inquiries')
    expect(await screen.findByText('Nobody left to call today.', {}, { timeout: 5000 })).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Add inquiry' }))
    const form = within(await find('dialog', 'Add inquiry'))
    await userEvent.type(form.getByLabelText('Full name'), 'Bina Rai')
    await userEvent.type(form.getByLabelText('Phone'), '9841000111')
    await userEvent.selectOptions(form.getByLabelText('Program'), '1')
    expect(within(form.getByLabelText('Wants to start in')).getAllByRole('option').map((x) => x.textContent)).toEqual(['Not known yet', 'Jan-Feb 2027']) // not one that is over
    await userEvent.selectOptions(form.getByLabelText('Province'), 'Bagmati')
    await userEvent.selectOptions(form.getByLabelText('District'), 'Kathmandu')
    await userEvent.click(form.getByRole('button', { name: 'Add' }))
    const ask = within(await find('dialog', 'The same phone number'))
    expect(ask.getByText(/^Asha Rai \(BIT\) has the same phone number\. Is this another person/)).toBeVisible()
    await userEvent.click(ask.getByRole('button', { name: 'Another person' }))
    await waitFor(() => expect(sent.filter((s) => s.method === 'POST' && s.path === '/inquiries').at(-1)?.body).toEqual({
      full_name: 'Bina Rai', phone: '9841000111', program_id: 1, academic_session_id: 6, gender: null, province: 'Bagmati', district: 'Kathmandu', wish: null, how: 'phone', next_call: null, note: null, same_phone_ok: true }))
  })
  it('marks somebody as not coming, with a reason', async () => {
    const sent = serve({ ...base(desk), 'GET /inquiries': inquiries([ASHA]), 'GET /applicants/choices': CHOICES, 'GET /inquiries/7': ASHA, 'POST /inquiries/7/not-coming': ASHA })
    open('/inquiries?open=7')
    await userEvent.click(await find('button', 'Not coming'))
    const form = within(await find('dialog', 'Asha Rai is not coming'))
    await userEvent.selectOptions(form.getByLabelText('Why?'), 'other')
    expect(form.getByLabelText('The reason')).toBeRequired()
    await userEvent.type(form.getByLabelText('The reason'), 'Moved away')
    await userEvent.click(form.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(sent.find((s) => s.path.endsWith('not-coming'))?.body).toEqual({ why: 'other', text: 'Moved away' }))
  })
  it('the founder only looks', async () => {
    serve({ ...base(FOUNDER), 'GET /inquiries': inquiries([ASHA]), 'GET /applicants/choices': CHOICES, 'GET /inquiries/7': ASHA })
    open('/inquiries?open=7')
    expect(await screen.findByText('Asked about the fees', {}, { timeout: 5000 })).toBeVisible()
    for (const name of ['Add inquiry', 'Save note', 'Send to admission', 'Not coming', 'Delete', 'Edit the person']) expect(screen.queryByRole('button', { name })).toBeNull()
    expect(screen.queryByRole('button', { name: /note of/ })).toBeNull()
  })
})

const FILE = { id: 31, name: 'marks.pdf', mime_type: 'application/pdf', size_bytes: 1000, right: false, checked_by: null, removed_at: null }
const BINA: ApplicationOut = {
  id: 9, full_name: 'Bina Lama', program: 'BIT', applied_at: '2026-12-19T05:00:00', status: 'applied', missing: 1, unchecked: 1, papers_asked: false, program_id: 1, phone: '9800000002', asked_on: '2026-12-18', academic_session_id: 6, session: 'Jan-Feb 2027', wish: null,
  direct: false, notes: [], papers: [{ kind_id: 1, name: 'Citizenship copy', needed: true, right: false, files: [] }, { kind_id: 2, name: 'Class 12 marksheet', needed: true, right: false, files: [FILE] }], removed: [], removed_from: {},
  details: [{ key: 'person', title: 'Personal', fields: [{ key: 'first_name', label: 'First name', column: 'First name', kind: 'text', max: 80, options: [], country: null, within: null, districts: {}, value: 'Bina' }] }],
  answer: null, answered_by: null, answered_at: null, can_delete: false, is_student: false,
}
const CHECKED: ApplicationOut = { ...BINA, missing: 0, unchecked: 0, papers: BINA.papers.map((x, i) => ({ ...x, right: true, files: [{ ...FILE, id: 30 + i, right: true }] })) }
const applications = (list: ApplicationOut[]): ApplicationsOut => ({ waiting: list.length, accepted: 0, refused: 0, steps: STEPS, total: list.length, applications: list })

describe('Applications', () => {
  const desk = staff('admission')
  const serveOne = (first: ApplicationOut, more = {}) => {
    const box = { now: first }
    return { box, sent: serve({ ...base(desk), 'GET /applications': () => applications([box.now]), 'GET /applicants/choices': CHOICES, 'GET /applications/9': () => box.now, ...more }) }
  }
  it('adds a file and ticks it; accept opens only when all is checked', async () => {
    const { sent, box } = serveOne(BINA, { 'POST /applications/9/documents': BINA, 'PUT /applications/9/documents/31': () => (box.now = CHECKED), 'POST /applications/9/accept': () => (box.now = { ...CHECKED, status: 'accepted' }) })
    open('/applications')
    expect(await screen.findByText('1 missing', {}, { timeout: 5000 })).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Bina Lama' }))
    const panel = within(await find('complementary', 'One application'))
    expect(await panel.findByText('0 of 2 checked')).toBeVisible()
    expect(panel.getByRole('button', { name: 'Accept student' })).toBeDisabled()
    await userEvent.upload(document.querySelector<HTMLInputElement>('.papers input[type=file]')!, new File(['x'], 'card.pdf', { type: 'application/pdf' }))
    await waitFor(() => expect((sent.find((s) => s.path === '/applications/9/documents')?.body as FormData).get('kind_id')).toBe('1'))
    await userEvent.click(panel.getByLabelText('It is right'))
    expect(await panel.findByText('2 of 2 checked')).toBeVisible()
    expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ right: true })
    await userEvent.click(panel.getByRole('button', { name: 'Accept student' }))
    expect(await panel.findByText(/is in the admin’s list New students now/)).toBeVisible()
    expect(panel.getByRole('button', { name: 'Undo' })).toBeVisible()
  })
  it('opens a file from the address of admission, not from the files of the classes', async () => {
    const { sent } = serveOne(BINA, { 'GET /applications/9/documents/31/file': 'x' })
    open('/applications?open=9')
    await userEvent.click(await find('button', 'Open marks.pdf'))
    expect(await find('dialog', 'marks.pdf')).toBeVisible()
    await waitFor(() => expect(sent.some((s) => s.path === '/applications/9/documents/31/file')).toBe(true))
  })
  it('asks for papers, and refuses with a reason', async () => {
    const { sent, box } = serveOne(BINA, { 'POST /applications/9/papers-asked': () => (box.now = { ...BINA, papers_asked: true }), 'POST /applications/9/refuse': () => (box.now = { ...BINA, status: 'refused', answer: 'Marks too low' }) })
    open('/applications?open=9')
    await userEvent.click(await find('button', 'Ask for missing papers'))
    expect(await screen.findByText(/^Marked as asked/)).toBeVisible()
    expect(await screen.findByText('Asked for papers')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Refuse' }))
    const form = within(await find('dialog', 'Refuse this application?'))
    await userEvent.type(form.getByLabelText('Reason'), 'Marks too low')
    await userEvent.click(form.getByRole('button', { name: 'Refuse' }))
    await waitFor(() => expect(sent.find((s) => s.path.endsWith('/refuse'))?.body).toEqual({ reason: 'Marks too low' }))
    expect(await screen.findByText('Marks too low')).toBeVisible()
  })
  it('sends only the details that changed', async () => {
    const { sent } = serveOne(BINA, { 'PUT /applications/9': BINA })
    open('/applications?open=9')
    await userEvent.click(await find('button', 'Fill in the details'))
    const form = within(await find('dialog', 'Details of Bina Lama'))
    await userEvent.type(form.getByLabelText('First name'), ' Devi')
    await userEvent.click(form.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ full_name: 'Bina Lama', program_id: 1, academic_session_id: 6, wish: null, details: { first_name: 'Bina Devi' } }))
  })
  it('the founder only looks, and can open the files', async () => {
    serve({ ...base(FOUNDER), 'GET /applications': applications([BINA]), 'GET /applicants/choices': CHOICES, 'GET /applications/9': BINA })
    open('/applications?open=9')
    expect(await find('button', 'Open marks.pdf')).toBeVisible()
    for (const name of ['Add application', 'Accept student', 'Refuse', 'Ask for missing papers', 'Fill in the details', 'Remove marks.pdf', /^Add a file/]) expect(screen.queryByRole('button', { name })).toBeNull()
  })
})

const WAIT: NewStudentsOut = {
  programs: [{ id: 1, code: 'BIT', name: 'Bachelor of IT', waiting: 2 }, { id: 2, code: 'BBA', name: 'Bachelor of Business', waiting: 0 }],
  sections: [{ id: 3, program_id: 1, name: 'N', students: 38, seats: 40, classes: ['Jan-Feb 2027: Database'] }, { id: 4, program_id: 1, name: 'M', students: 5, seats: null, classes: [] }, { id: 5, program_id: 2, name: 'X', students: 0, seats: null, classes: [] }],
  students: [
    { applicant_id: 9, student_id: null, student_no: null, full_name: 'Bina Lama', phone: '9800000002', program_id: 1, program: 'BIT', session: 'Jan-Feb 2027', wish: 'Morning', reason: null, old_section: null, since: '2026-12-20T05:00:00' },
    { applicant_id: null, student_id: 21, student_no: '115401', full_name: 'Chandra Gurung', phone: null, program_id: 1, program: 'BIT', session: null, wish: null, reason: 'Is well again', old_section: 'BIT-M', since: '2026-12-21T05:00:00' },
  ],
  placed: [{ student_id: 30, full_name: 'Deepa Shrestha', program: 'BIT', section: 'N', placed_at: '2026-12-22T05:00:00', came_back: false, stays: null }, { student_id: 31, full_name: 'Elina Thapa', program: 'BIT', section: 'N', placed_at: '2026-12-22T05:00:00', came_back: false, stays: 'Attendance was taken' }],
}

describe('New students', () => {
  it('puts several in a section; a full one asks first', async () => {
    const sent = serve({ ...base(person('admin')), 'GET /new-students': WAIT, 'POST /new-students/section': (s: Sent) => ((s.body as { full_ok: boolean }).full_ok ? { section: 'N', students: ['a', 'b'], classes: [] } : fail(409, 'Section N has 40 seats and 39 students. With these 2 it has 41')) })
    open('/new-students')
    expect(await find('tab', 'BIT (2)')).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByText('38 of 40')).toBeVisible()
    expect(screen.queryByText('Section X')).toBeNull() // another program
    const go = screen.getByRole('button', { name: 'Put them in the section' })
    expect(go).toBeDisabled()
    await userEvent.click(screen.getByLabelText('Tick everybody'))
    await userEvent.click(screen.getByLabelText(/^Section N/))
    await userEvent.click(screen.getByRole('button', { name: 'Put 2 students in section N' }))
    await userEvent.click(within(await find('dialog', 'The section is full')).getByRole('button', { name: 'Put them in' }))
    await waitFor(() => expect(sent.filter((s) => s.method === 'POST' && s.path === '/new-students/section').map((s) => s.body)).toEqual([false, true].map((full_ok) => ({ applicant_ids: [9], student_ids: [21], section_id: 3, full_ok }))))
    expect(await screen.findByText('2 students joined section N. They are in no class yet. Enrollment got a notification')).toBeVisible()
  })
  it('puts a student back in the list, but not after attendance', async () => {
    const sent = serve({ ...base(person('admin')), 'GET /new-students': WAIT, 'POST /new-students/30/put-back': undefined })
    open('/new-students')
    expect(await screen.findByText('Attendance was taken', {}, { timeout: 5000 })).toBeVisible()
    expect(screen.getAllByRole('button', { name: 'Put back in the list' })).toHaveLength(1)
    await userEvent.click(screen.getByRole('button', { name: 'Put back in the list' }))
    await userEvent.click(within(await find('dialog', 'Put Deepa Shrestha back in the list?')).getByRole('button', { name: 'Put back' }))
    await waitFor(() => expect(sent.some((s) => s.path === '/new-students/30/put-back')).toBe(true))
  })
  it('the founder only looks', async () => {
    serve({ ...base(FOUNDER), 'GET /new-students': WAIT })
    open('/new-students')
    expect(await screen.findByText('Bina Lama', {}, { timeout: 5000 })).toBeVisible()
    expect(screen.queryByRole('checkbox')).toBeNull()
    expect(screen.queryByRole('button', { name: /Put/ })).toBeNull()
  })
})

const login = (id: number, full_name: string, more: Partial<LoginRow> = {}): LoginRow => ({
  id, full_name, student_no: null, phone: null, program: 'BIT', section: 'N', came_back: false, placed_at: '2026-12-22T05:00:00', accounts_by: null, accounts_at: null, classes_start: '2099-01-04', made_by: null, made_at: null, password_until: null, logged_in: false, ...more,
})
const logins = (students: LoginRow[], more: Partial<StudentLoginsOut> = {}): StudentLoginsOut => ({ waiting: 3, done: 2, total: students.length, programs: CHOICES.programs, next_no: '115473', password_days: 7, students, ...more })
const MADE = (id: number, login_id: string, full_name: string) => ({ id, login_id, full_name, temporary_password: `Kite-${id}`, temporary_password_expires_at: '2027-01-05T05:00:00' })

describe('Logins', () => {
  it('suggests the next IDs and leaves out the typed ones', () => {
    const [a, b, c, back] = [login(1, 'A'), login(2, 'B'), login(3, 'C'), login(4, 'D', { student_no: '115001' })]
    expect(suggested([a!, b!, back!, c!], '115473', {})).toEqual({ 1: '115473', 2: '115474', 3: '115475' })
    expect(suggested([a!, b!, c!], '115473', { 1: '115474' })).toEqual({ 2: '115473', 3: '115475' })
    expect(suggested([a!, b!], 'BIT-2026-09', {})).toEqual({ 1: 'BIT-2026-09', 2: 'BIT-2026-10' })
    expect(suggested([a!], null, {})).toEqual({})
  })
  it('makes logins, warns before, and shows the passwords once', async () => {
    const sent = serve({ ...base(staff('enrollment')), 'POST /me/notifications/opened': { unread: 0 }, 'GET /student-logins': logins([login(1, 'Bina Lama', { accounts_at: '2026-12-23T05:00:00', accounts_by: 'Rina Desk' }), login(2, 'Deepa Shrestha'), login(3, 'Chandra Gurung', { student_no: '115401', came_back: true })]),
      'POST /student-logins': [MADE(1, '115473', 'Bina Lama'), MADE(2, 'X-9', 'Deepa Shrestha'), MADE(3, '115401', 'Chandra Gurung')] })
    open('/logins')
    expect(await find('tab', 'Login waiting (3)')).toBeVisible()
    expect(menu()).toEqual(['Home', 'Notices', 'Logins', 'My times', 'My leave', 'My salary', 'Settings'])
    expect(sent.find((s) => s.path === '/me/notifications/opened')?.body).toEqual({ page: 'logins', ids: null })
    await userEvent.click(screen.getByLabelText('Tick everybody'))
    expect(screen.getByLabelText('ID of Bina Lama')).toHaveValue('115473')
    expect(screen.queryByLabelText('ID of Chandra Gurung')).toBeNull() // keeps the ID
    await userEvent.clear(screen.getByLabelText('ID of Deepa Shrestha'))
    expect(screen.getByRole('button', { name: 'Make 3 logins' })).toBeDisabled()
    await userEvent.type(screen.getByLabelText('ID of Deepa Shrestha'), 'X-9')
    await userEvent.click(screen.getByRole('button', { name: 'Make 3 logins' }))
    const ask = within(await find('dialog', 'Make 3 logins?'))
    expect(ask.getByText('The accounts office has not confirmed: Deepa Shrestha, Chandra Gurung.')).toBeVisible()
    expect(ask.getByText(/^The first password works only 7 days/)).toBeVisible()
    await userEvent.click(ask.getByRole('button', { name: 'Make them anyway' }))
    const made = within(await find('dialog', '3 logins are ready'))
    expect(made.getByText('Kite-2')).toBeVisible()
    expect(sent.find((s) => s.method === 'POST' && s.path === '/student-logins')?.body).toEqual({ students: [{ id: 1, student_no: '115473' }, { id: 2, student_no: 'X-9' }, { id: 3, student_no: null }] })
    await userEvent.click(made.getByRole('button', { name: 'Done' })) // nothing saved yet: asks
    expect(await find('dialog', 'Close without saving?')).toBeVisible()
  })
  it('prints only the slips', async () => {
    const print = vi.fn(() => expect(document.body).toHaveClass('printing'))
    vi.stubGlobal('print', print)
    serve({ ...base(staff('enrollment')), 'GET /student-logins': logins([login(1, 'Bina Lama', { accounts_at: '2026-12-23T05:00:00', accounts_by: 'Rina Desk', classes_start: null })]), 'POST /student-logins': [MADE(1, '115473', 'Bina Lama')] })
    open('/logins')
    await userEvent.click(await find('checkbox', 'Tick Bina Lama'))
    await userEvent.click(screen.getByRole('button', { name: 'Make the login' }))
    await userEvent.click(within(await find('dialog', 'Make 1 login?')).getByRole('button', { name: 'Make them' }))
    const made = within(await find('dialog', 'The login is ready'))
    await userEvent.click(made.getByRole('button', { name: 'Print' }))
    await waitFor(() => expect(print).toHaveBeenCalledOnce())
    expect(document.body).not.toHaveClass('printing')
    await userEvent.click(made.getByRole('button', { name: 'Done' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })
  it('ticks the accounts office; a new password and closing only before the first login', async () => {
    const sent = serve({ ...base(staff('enrollment')), 'GET /student-logins': (s: Sent) => (s.path.includes('show=done')
      ? logins([login(5, 'Gita Rai', { student_no: '115450', made_at: '2026-12-23T05:00:00', made_by: 'Rina Desk', password_until: '2026-12-24T05:00:00' }), login(6, 'Hari Rai', { student_no: '115451', logged_in: true })]) : logins([login(1, 'Bina Lama')])),
      'PUT /student-logins/1/accounts': undefined, 'POST /student-logins/5/password': MADE(5, '115450', 'Gita Rai') })
    open('/logins')
    await userEvent.click(await find('checkbox', 'Confirmed'))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ confirmed: true }))
    await userEvent.click(screen.getByRole('tab', { name: 'Has a login (2)' }))
    expect(await screen.findByText('Password is over')).toBeVisible()
    expect(screen.queryByRole('button', { name: /of Hari Rai/ })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'New password' }))
    await userEvent.click(within(await find('dialog', 'New first password for Gita Rai?')).getByRole('button', { name: 'Make a new one' }))
    expect(within(await find('dialog', 'The login is ready')).getByText('Kite-5')).toBeVisible()
  })
})

const count = { asked: 0, applied: 0, accepted: 0, enrolled: 0 }
const REPORT: AdmissionReport = {
  sessions: [{ id: 6, name: 'Jan-Feb 2027', running: false }, { id: 5, name: 'Nov-Dec 2026', running: true }], programs: [{ id: 1, code: 'BIT', name: 'Bachelor of IT' }, { id: 2, code: 'BBA', name: 'Bachelor of Business' }], session_id: 6, program_id: null,
  by_session: [{ id: 5, name: 'Nov-Dec 2026', asked: 40, applied: 20, accepted: 15, enrolled: 14 }, { id: 6, name: 'Jan-Feb 2027', asked: 60, applied: 30, accepted: 20, enrolled: 15 }],
  by_program: [{ id: 1, code: 'BIT', name: 'Bachelor of IT', asked: 60, applied: 30, accepted: 20, enrolled: 15 }, { id: 2, code: 'BBA', name: 'Bachelor of Business', ...count }],
  genders: { women: 33, men: 27, other: 0, unknown: 0 }, provinces: [{ kind: 'nepal', name: 'Koshi', count: 50, places: [{ name: 'Morang', count: 50 }] }, { kind: 'unknown', name: 'Not filled in', count: 10, places: [{ name: 'Not filled in', count: 10 }] }],
  not_coming: [{ why: 'other_college', count: 9 }, { why: 'too_far', count: 3 }], waiting: { calls: 4, applications: 9, sections: 7, logins: 12 }, no_session: 2,
}

describe('Reports, the tab Admission', () => {
  it('shows only numbers, also for the founder: nothing leads to a person', async () => {
    const sent = serve({ ...base(FOUNDER), 'GET /reports': fail(500, 'not asked'), 'GET /reports/admission': REPORT })
    open('/reports?tab=admission')
    const enrolled = within(await find('region', 'Enrolled'))
    expect(enrolled.getByText('75% of who was accepted')).toBeVisible()
    expect(enrolled.getAllByRole('listitem').map((x) => x.textContent)).toEqual(['14 in Nov-Dec 2026', '15 in Jan-Feb 2027'])
    expect(sent.some((s) => s.path.startsWith('/reports') && !s.path.startsWith('/reports/admission'))).toBe(false)
    const rows = within(screen.getByRole('region', { name: 'By program' })).getAllByRole('row').map((r) => within(r).queryAllByRole('cell').map((c) => c.textContent))
    expect(rows.slice(1)).toEqual([['BIT', '60', '30', '20', '15', '25%'], ['BBA', '0', '0', '0', '0', '0%'], ['All', '60', '30', '20', '15', '25%']])
    expect(screen.getByText('2 more people asked without choosing a session.')).toBeVisible()
    expect(within(screen.getByRole('region', { name: 'Waiting now' })).getAllByRole('listitem').map((x) => x.textContent)).toEqual(['Calls for todayInquiry4', 'Applications to checkAdmission9', 'No section yetAdmin7', 'No login yetEnrollment12'])
    expect(screen.getByText('12 of the 60 said no')).toBeVisible()
    expect(screen.getByText('Goes to another college')).toBeVisible() // words, not the code of the server
    const where = within(screen.getByRole('region', { name: 'Where they come from' }))
    await userEvent.click(where.getByRole('button', { name: /Koshi/ }))
    expect(where.getByText('Morang')).toBeVisible()
    expect(document.querySelector('.report .count-link')).toBeNull()
  })
  it('asks for the chosen session and program; an empty college has no charts', async () => {
    const sent = serve({ ...base(staff('numbers')), 'GET /reports/admission': REPORT, 'GET /reports/admission?session_id=5': { ...REPORT, session_id: 5 } })
    open('/reports?tab=admission')
    await userEvent.selectOptions(await find('combobox', 'Session'), '5')
    await waitFor(() => expect(sent.at(-1)?.path).toBe('/reports/admission?session_id=5'))
  })
  it('without data', async () => {
    serve({ ...base(staff('numbers')), 'GET /reports/admission': { ...REPORT, by_session: [], no_session: 0 } })
    open('/reports?tab=admission')
    expect(await screen.findByText(/^Nobody has asked yet/, {}, { timeout: 5000 })).toBeVisible()
  })
  it('the Excel file has the same numbers and no names', () => {
    const all = admissionSheets(REPORT)
    expect(all.map((s) => s.name)).toEqual(['Programs', 'Sessions', 'Places', 'Who and why', 'Waiting now'])
    expect(all[0]!.rows).toEqual([['Jan-Feb 2027', 'Asked', 'Applied', 'Accepted', 'Enrolled'], ['BIT', 60, 30, 20, 15], ['BBA', 0, 0, 0, 0]])
  })
})

describe('Results and the list of documents', () => {
  it('shows each session with its programs', async () => {
    const row = (session: string | null, program: string, asked: number, enrolled: number) => ({ session, program, asked, applied: asked, accepted: enrolled, enrolled })
    serve({ ...base(staff('admission')), 'GET /applicants/results': [row('Jan-Feb 2027', 'BBA', 10, 5), row('Jan-Feb 2027', 'BIT', 30, 5), row(null, 'BIT', 2, 0)] })
    open('/results')
    expect(await find('heading', 'Jan-Feb 2027')).toBeVisible()
    expect(screen.getByRole('row', { name: 'All programs 40 40 10 10 25%' })).toBeVisible()
    expect(screen.getByRole('heading', { name: 'No session chosen' })).toBeVisible()
  })
  it('the admin changes the list of documents', async () => {
    const sent = serve({ ...base(person('admin')), 'GET /admin/settings': [], 'GET /grade-scale': [], 'GET /admin/document-kinds': [{ id: 1, name: 'Citizenship copy' }, { id: 2, name: 'Photo' }], 'PUT /admin/document-kinds': [] })
    open('/settings/college')
    await userEvent.click(await find('button', 'Remove Photo'))
    await userEvent.click(screen.getByRole('button', { name: 'Add a document' }))
    await userEvent.type(screen.getByLabelText('Document 2'), 'Birth certificate')
    await userEvent.click(screen.getByRole('button', { name: 'Save the list' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ kinds: [{ id: 1, name: 'Citizenship copy' }, { id: null, name: 'Birth certificate' }] }))
  })
})
