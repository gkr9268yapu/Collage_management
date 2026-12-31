/** Stage 15: the timetable, class control, and the attendance of moved classes. */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fromText, goneText, schoolWeeks } from '../lib/weeks'
import type { ClassTimesOut, ControlDayOut, DayOut, DecisionOut, MeetingOut, PreviewOut, RecordOut, TimetableChoices, WeekOut } from '../lib/types'
import { base, CLASS, fail, open, person, serve, SESSION } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const HARI = CLASS.teachers[0]!, MAYA = { id: 12, login_id: 'T3', full_name: 'Maya Gurung', photo_id: null }
const meet = (for_day: string, more: Partial<MeetingOut> = {}): MeetingOut => ({
  offering_id: 7, for_day, day: for_day, start: '10:30:00', end: '11:30:00', room: '204', state: 'usual', holiday: null, reason: null, subject: CLASS.subject, program: 'BIT', section: { id: 3, name: 'N', batch_year: null },
  session_id: 5, session_status: 'current', teachers: [HARI], substitute: null, substitute_change_id: null, change_id: null, usual_start: '10:30:00', usual_end: '11:30:00', usual_room: '204', saved: false, leave: null, ...more,
})
const DAYS = ['2026-12-27', '2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02']
const week = (classes: MeetingOut[], more: Partial<WeekOut> = {}): WeekOut => ({ first: DAYS[0]!, last: DAYS[6]!, today: '2026-12-30', days: DAYS.map((date) => ({ date, holiday: null })), classes, no_time: [], ...more })
const moved = meet('2026-12-31', { day: '2027-01-02', state: 'moved', start: '14:00:00', end: '15:00:00', room: 'Lab 1', reason: 'Festival', change_id: 3 })
const CHOICES: TimetableChoices = {
  sections: [{ id: 3, name: 'BIT-N' }, { id: 4, name: 'BIT-M' }], teachers: [HARI, MAYA], rooms: ['204', 'Lab 1'], start_day: '2026-12-30',
  hours: [{ id: 1, shift: 'Day', number: 1, start: '10:30:00', end: '11:30:00', used: 1 }, { id: 2, shift: 'Day', number: 2, start: '11:35:00', end: '12:35:00', used: 0 }],
}
const column = async (name: string) => within(await screen.findByRole('region', { name }, { timeout: 5000 }))
beforeEach(() => { window.scrollTo = vi.fn() })

describe('weeks with moved classes', () => {
  const session = { session_start: '2026-12-07', session_end: '2026-12-18', today: '2026-12-14', joined_on: '2026-12-07', class_weekdays: [1, 2, 3, 4, 5], holidays: [], changes: [] }
  it('a Saturday gets a column only when a class moved there', () => {
    expect(schoolWeeks({ ...session, days: [] }).columns).toEqual([1, 2, 3, 4, 5])
    const { columns, weeks } = schoolWeeks({ ...session, days: [{ date: '2026-12-12', for_day: '2026-12-11', status: 'P', on_leave: false }], changes: [{ day: '2026-12-11', state: 'moved', to_day: '2026-12-12' }] })
    expect(columns).toEqual([1, 2, 3, 4, 5, 6])
    const [friday, saturday] = weeks[0]!.slice(4)
    expect([goneText(friday!.gone!), friday!.marks]).toEqual(['Moved to 12 Dec', []])
    expect([saturday!.inSession, saturday!.marks, saturday!.comes.map(fromText)]).toEqual([true, [{ mark: 'P', leave: false, from: '2026-12-11' }], ['Class of 11 Dec']])
    expect(weeks[1]![5]!.inSession).toBe(false) // the next Saturday is free
  })
  it('two classes on one day keep their two marks', () => {
    const { weeks } = schoolWeeks({ ...session, days: [{ date: '2026-12-10', for_day: '2026-12-10', status: 'P', on_leave: false }, { date: '2026-12-10', for_day: '2026-12-11', status: 'A', on_leave: false }], changes: [{ day: '2026-12-11', state: 'moved', to_day: '2026-12-10' }] })
    expect(weeks[0]![3]!.marks.map((m) => m.mark)).toEqual(['P', 'A'])
  })
})

describe('my own week', () => {
  it('a student sees the classes, and what was moved, on both days', async () => {
    const sent = serve({ ...base(person('student')), 'GET /me/timetable': week([meet('2026-12-28'), moved]), 'POST /me/notifications/opened': { unread: 0 } })
    open('/timetable')
    const monday = await column('Monday 28 December')
    expect(monday.getByRole('link')).toHaveAttribute('href', '/classes/7')
    expect(monday.getByText('10:30 to 11:30')).toBeVisible()
    expect(monday.getByText('Room 204, BIT-N')).toBeVisible()
    const thursday = await column('Thursday 31 December') // its old time, crossed out
    expect(thursday.getByRole('link')).toHaveClass('off')
    expect(thursday.getByText('Moved to Sat 2 Jan')).toBeVisible()
    expect(thursday.getByText('10:30 to 11:30')).toBeVisible()
    const saturday = await column('Saturday 2 January')
    expect(saturday.getByText('14:00 to 15:00')).toBeVisible()
    expect(saturday.getByText('Moved from Thu 31 Dec')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'The week after' }))
    await waitFor(() => expect(sent.at(-1)!.path).toBe('/me/timetable?day=2027-01-03'))
    expect(sent.find((s) => s.path === '/me/notifications/opened')!.body).toEqual({ page: 'timetable', ids: null })
  })
  it('a substitute opens the class only on that day', async () => {
    const mine = { teachers: [HARI], substitute: MAYA }
    serve({ ...base(person('teacher', { id: 12 })), 'GET /me/timetable': week([meet('2026-12-30', mine), meet('2026-12-31', mine)]) })
    open('/timetable')
    expect((await column('Wednesday 30 December')).getByRole('link')).toHaveAttribute('href', '/cover/7?for=2026-12-30')
    expect((await column('Thursday 31 December')).queryByRole('link')).toBeNull()
  })
})

describe('taking the attendance of a moved class', () => {
  const day = (more: Partial<DayOut>): DayOut => ({
    offering_id: 7, subject: CLASS.subject.name, section: 'BIT-N', date: '2026-12-30', for_day: '2026-12-30', start: '10:30:00', end: '11:30:00', room: '204', substitute: null, today: '2026-12-30', session_start: SESSION.start_date, session_end: SESSION.end_date,
    classes: [{ for_day: '2026-12-30', start: '10:30:00', end: '11:30:00', room: '204', saved: true }, { for_day: '2026-12-31', start: '14:00:00', end: '15:00:00', room: '204', saved: false }],
    saved: false, taken_by: null, updated_at: null, can_edit: true, reason: null, counts: { P: 0, LP: 0, A: 0 }, students: [{ student_id: 11, student_no: '1', full_name: 'Asha Rai', status: null, study_status: 'studying', enrolled: true, correction: null, on_leave: false }], ...more,
  })
  it('two classes on one day: each has its own sheet', async () => {
    const second = day({ for_day: '2026-12-31', start: '14:00:00', end: '15:00:00' })
    const sent = serve({ ...base(person('teacher')), 'GET /offerings/7': CLASS, 'GET /offerings/7/attendance/day': day({ saved: true }), 'GET /offerings/7/attendance/day?date=2026-12-30&for_day=2026-12-31': second, 'PUT /offerings/7/attendance/day': second, 'GET /offerings/7/attendance': [], 'GET /offerings/7/attendance/summary': fail(404, 'x') })
    open('/classes/7/attendance')
    await userEvent.click(await find('tab', '14:00 to 15:00'))
    expect(await screen.findByText(/This is the class of Thursday 31 December/)).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Mark everyone present' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save attendance' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ date: '2026-12-30', for_day: '2026-12-31', records: [{ student_id: 11, status: 'P' }] }))
  })
  it('a substitute gets the names and nothing else of the class', async () => {
    const sent = serve({ ...base(person('teacher', { id: 12 })), 'GET /offerings/7/attendance/day': day({ substitute: MAYA.full_name }) })
    open('/cover/7?for=2026-12-30')
    expect(await find('heading', 'Database Management Systems, BIT-N')).toBeVisible()
    expect(await find('radiogroup', 'Asha Rai')).toBeVisible()
    expect(sent.filter((s) => s.path.startsWith('/offerings/7')).map((s) => s.path)).toEqual(['/offerings/7/attendance/day?for_day=2026-12-30'])
  })
})

describe('the page Timetable of the office', () => {
  const times: ClassTimesOut = { offering_id: 7, class_weekdays: [1, 2, 3, 4, 5], usual: { hour_id: 1, start: '10:30:00', end: '11:30:00', room: '204' }, days: [] }
  const routes = { ...base(person('admin')), 'GET /timetable/choices': CHOICES, 'GET /timetable/week': week([meet('2026-12-28')], { no_time: [{ offering_id: 8, subject: { id: 9, code: 'PY', name: 'Python' }, program: 'BIT', section: CLASS.section, teachers: [] }] }), 'GET /offerings/7': CLASS, 'GET /admin/offerings/7/times': times }
  it('changes the time of a class, and a clash warns first', async () => {
    const sent = serve({ ...routes, 'PUT /admin/offerings/7/times': (s: { body: unknown }) => ((s.body as { anyway: boolean }).anyway ? times : fail(409, { message: 'Please check', warnings: ['Room Lab 1 is used by Python'] })) })
    open('/timetable')
    await userEvent.click((await column('Monday 28 December')).getByRole('button'))
    const box = within(await screen.findByRole('dialog', { name: 'Database Management Systems, BIT-N' }))
    expect(await box.findByRole('link', { name: 'Move or cancel this day' })).toHaveAttribute('href', '/class-control?day=2026-12-28&pick=7%3A2026-12-28')
    await userEvent.selectOptions(await box.findByLabelText('Class hour'), 'Day 2, 11:35 to 12:35')
    await userEvent.clear(box.getByLabelText('Room'))
    await userEvent.type(box.getByLabelText('Room'), 'Lab 1')
    await userEvent.selectOptions(box.getByLabelText('Another time on one weekday'), 'Friday')
    const friday = box.getAllByLabelText('Class hour')[1]!
    await userEvent.selectOptions(friday, 'Write the time')
    await userEvent.clear(box.getByLabelText('Start')); await userEvent.type(box.getByLabelText('Start'), '13:00')
    await userEvent.clear(box.getByLabelText('End')); await userEvent.type(box.getByLabelText('End'), '14:00')
    await userEvent.click(box.getByRole('button', { name: 'Save' }))
    expect(await box.findByText('Room Lab 1 is used by Python')).toBeVisible()
    await userEvent.click(box.getByRole('button', { name: 'Save anyway' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    const body = { usual: { hour_id: 2, room: 'Lab 1' }, days: [{ weekday: 5, start: '13:00', end: '14:00', room: 'Lab 1' }] }
    expect(sent.filter((s) => s.method === 'PUT').map((s) => s.body)).toEqual([{ ...body, anyway: false }, { ...body, anyway: true }])
  })
  it('shows a teacher or a room, and the classes without a time', async () => {
    const sent = serve(routes)
    open('/timetable')
    expect(await find('button', 'Add the time')).toBeVisible()
    await userEvent.click(screen.getByRole('radio', { name: 'Room' }))
    await userEvent.selectOptions(await screen.findByLabelText('Room'), 'Lab 1')
    await waitFor(() => expect(sent.at(-1)!.path).toBe('/timetable/week?room=Lab+1&day=2026-12-30'))
  })
  it('the founder and a head of program only look; a head who teaches starts with the own week', async () => {
    serve({ ...routes, ...base(person('staff', { levels: ['founder'], rights: [] })) })
    const page = open('/timetable')
    expect((await column('Monday 28 December')).queryByRole('button')).toBeNull()
    expect(screen.queryByRole('button', { name: /Add class time|Import/ })).toBeNull()
    page.unmount()
    serve({ ...routes, ...base(person('teacher', { levels: ['head'], head: { program: { id: 1, code: 'BIT', name: 'BIT' }, may: ['see'] } })), 'GET /me/timetable': week([]) })
    open('/timetable')
    expect(await screen.findByText('No classes in this week.')).toBeVisible()
    await userEvent.click(screen.getByRole('tab', { name: 'BIT' }))
    expect((await column('Monday 28 December')).queryByRole('button')).toBeNull()
  })
})

describe('Class control', () => {
  const python = { offering_id: 8, subject: { id: 9, code: 'PY', name: 'Python' }, start: '11:35:00', end: '12:35:00', usual_start: '11:35:00', usual_end: '12:35:00' }
  const day: ControlDayOut = { day: '2026-12-31', today: '2026-12-30', holiday: null, classes: [meet('2026-12-31'), meet('2026-12-31', python), meet('2026-12-31', { offering_id: 9, section: { id: 4, name: 'M', batch_year: null } })] }
  const preview: PreviewOut = { classes: 2, warnings: [], notes: ['The number of classes stays the same'], message: 'Notice from the college office', messages: 2, needs_reason: true }
  const decision: DecisionOut = {
    id: 3, kind: 'move', day: '2026-12-31', reason: 'Festival', made_by: 'College Office', made_at: '2026-12-30T05:00:00', warned: false, can_take_back: true,
    classes: [7, 8].map((id) => ({ change_id: id, offering_id: id, for_day: '2026-12-31', subject: id === 7 ? 'Database' : 'Python', section: 'BIT-N', to_day: '2027-01-02', start: null, end: null, room: null, teacher: null, open: true, ended_by: null, end_reason: null })),
  }
  const record: RecordOut = { waiting: [{ day: '2026-12-25', holiday: 'Christmas', reason: null, classes: [meet('2026-12-25', { day: null, state: 'holiday', holiday: 'Christmas' })] }], decisions: [decision], more: false }
  const free = [{ date: '2026-12-30', clashes: 2, holiday: null }, { date: '2027-01-01', clashes: 0, holiday: 'New Year' }, { date: '2027-01-02', clashes: 0, holiday: null }]
  const routes = { ...base(person('admin')), 'GET /class-control': day, 'GET /class-control/record': record, 'GET /timetable/choices': CHOICES, 'POST /class-control/free-days': free, 'POST /class-control/preview': preview, 'POST /class-control': { classes: 2, told: 28 } }
  const keys = [{ offering_id: 7, for_day: '2026-12-31' }, { offering_id: 8, for_day: '2026-12-31' }]
  const posts = (sent: ReturnType<typeof serve>, path: string) => sent.filter((s) => s.method === 'POST' && s.path === path).map((s) => s.body)

  it('moves a whole section to the first free day, after showing the message', async () => {
    const sent = serve(routes)
    open('/class-control?day=2026-12-31')
    await userEvent.click(await find('button', 'Choose BIT-N'))
    expect(await find('heading', '2 classes chosen')).toBeVisible()
    await waitFor(() => expect(screen.getByLabelText('New day')).toHaveValue('2027-01-02')) // no clash and no holiday
    expect(screen.getByRole('option', { name: 'Wednesday 30 December, 2 clashes' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Reason'), 'Festival')
    expect(await screen.findByText('Messages to 2 classes')).toBeVisible()
    const save = screen.getByRole('button', { name: 'Save' })
    await waitFor(() => expect(save).toBeEnabled())
    await userEvent.click(save)
    await waitFor(() => expect(posts(sent, '/class-control')).toEqual([{ classes: keys, kind: 'move', to_day: '2027-01-02', reason: 'Festival', anyway: false }]))
    expect(await screen.findByText('Saved. 28 people got a notification')).toBeVisible()
    expect(await screen.findByText(/^Choose classes first/)).toBeVisible()
  })
  it('chooses by subject, by time and all; a warning needs “Save anyway”', async () => {
    const sent = serve({ ...routes, 'POST /class-control/preview': { ...preview, warnings: ['39 and not 40'] } })
    open('/class-control?day=2026-12-31')
    await userEvent.click(await find('button', 'All classes'))
    expect(await find('heading', '3 classes chosen')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Python' }))
    expect(await find('heading', '2 classes chosen')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Choose 10:30 to 11:30' }))
    expect(await screen.findByText(/^Choose classes first/)).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Python' }))
    await userEvent.click(await find('radio', /^No class, no new day/))
    await userEvent.type(screen.getByLabelText('Reason'), 'Festival')
    expect(await screen.findByText('39 and not 40')).toBeVisible()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Save anyway' })).toBeEnabled())
    await userEvent.click(screen.getByRole('button', { name: 'Save anyway' }))
    await waitFor(() => expect(posts(sent, '/class-control')).toEqual([{ classes: [keys[1]], kind: 'cancel', reason: 'Festival', anyway: true }]))
  })
  it('gives a class to another teacher, free teachers first', async () => {
    const sent = serve({ ...routes, 'POST /class-control/free-teachers': [{ teacher: MAYA, busy: null }, { teacher: { ...HARI, id: 13 }, busy: 'Python, BIT-M, 10:30 to 11:30' }], 'POST /class-control/preview': { ...preview, needs_reason: false } })
    open('/class-control?day=2026-12-31&pick=7:2026-12-31')
    await userEvent.click(await find('radio', /^Another teacher takes it/))
    await userEvent.selectOptions(await screen.findByLabelText('Teacher'), await find('option', 'Maya Gurung (T3), free'))
    expect(await screen.findByLabelText('Reason (not needed)')).toBeVisible()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled())
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(posts(sent, '/class-control')).toEqual([{ classes: [keys[0]], kind: 'substitute', teacher_id: 12, reason: null, anyway: false }]))
  })
  it('lists what waits for a new day, and takes one class out of a decision', async () => {
    const sent = serve({ ...routes, 'POST /class-control/3/preview-back': preview, 'POST /class-control/3/take-back': { classes: 1, told: 14 } })
    open('/class-control?day=2026-12-31')
    await userEvent.click(await find('button', 'Take back'))
    const box = within(await screen.findByRole('dialog'))
    await userEvent.click(box.getByRole('checkbox', { name: /^Python/ }))
    await userEvent.type(box.getByLabelText('Reason'), 'The teacher can come')
    await waitFor(() => expect(box.getByRole('button', { name: 'Take back' })).toBeEnabled())
    await userEvent.click(box.getByRole('button', { name: 'Take back' }))
    await waitFor(() => expect(posts(sent, '/class-control/3/take-back')).toEqual([{ changes: [7], reason: 'The teacher can come', anyway: false }]))
    await userEvent.click(screen.getByRole('button', { name: 'Decide' }))
    await waitFor(() => expect(sent.some((s) => s.path === '/class-control?day=2026-12-25')).toBe(true))
  })
  it('the founder only looks', async () => {
    serve({ ...routes, ...base(person('staff', { levels: ['founder'], rights: [] })) })
    open('/class-control?day=2026-12-31')
    expect(await screen.findByText('Record of changes')).toBeVisible()
    expect(screen.queryByRole('button', { name: /Take back|Decide|Choose BIT-N|All classes/ })).toBeNull()
    expect(screen.queryByText('What happens?')).toBeNull()
  })
  it('nobody else has the page', async () => {
    serve(base(person('teacher')))
    open('/class-control')
    expect(await screen.findByText(/This page does not exist/, {}, { timeout: 5000 })).toBeVisible()
  })
})
