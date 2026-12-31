/** Stage 17: arrival times. The screen at the door, Today, Missing records, the tab Times and My times. */
import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { EmployeeFull, EmployeeTimesOut, MissingOut, MyTimesOut, ScreensOut, StaffDayOut, TodayOut, TodayPerson } from '../lib/types'
import { base, fail, open, person, serve } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const bodies = (sent: ReturnType<typeof serve>, method: string, path: string) => sent.filter((s) => s.method === method && s.path === path).map((s) => s.body)
const HR = person('staff', { id: 30, levels: ['hr'] }), FOUNDER = person('staff', { id: 31, levels: ['founder'], rights: ['see_employees', 'decide_leave'] })
const TARA = { id: 41, login_id: 'T-1001', full_name: 'Tara Sen', photo_id: null }
const DAY: StaffDayOut = { day: '2026-12-22', state: 'here', arrived: '2026-12-22T10:25:00', left: '2026-12-22T17:02:00', starts: '10:00:00', ends: '17:00:00', late: 25, leave: null, holiday: null, classes: 1, typed_by: null, typed_at: null, reason: null, scans: ['2026-12-22T10:25:00', '2026-12-22T17:02:00'], other_phone: false, request: null, may_ask: false, may_correct: true }
const NONE: StaffDayOut = { ...DAY, day: '2026-12-21', state: 'missing', arrived: null, left: null, late: null, scans: [] }
const REQUEST = { id: 9, day: '2026-12-21', arrived: '2026-12-21T10:05:00', left: null, reason: 'The phone was empty', status: 'waiting' as const, asked_at: '2026-12-22T04:00:00', answer: null }
const MONTH: EmployeeTimesOut = { month: '2026-12-01', days: [DAY, NONE, { ...NONE, day: '2026-12-20', state: 'free' }], total: { here: 1, late: 1, late_minutes: 25, missing: 1, absent: 0, leave: 0.5 }, starts: '10:00:00', ends: '17:00:00', part_time: false, allowed: 10, since: '2026-12-10', phone: { name: 'App on Android', since: '2026-12-10' }, why_not_correct: null }
beforeEach(() => { window.scrollTo = vi.fn(); localStorage.clear(); location.hash = '' })
afterEach(() => vi.useRealTimers())

describe('The screen at the door', () => {
  const CODE = { name: 'Main door', college: 'My College', code: 'MITC:1:900:abc', now: '2027-01-20T09:41:07', next_in: 1500 }
  it('opens its link once, keeps the key, and needs no login', async () => {
    location.hash = 'link-of-hr-link-of-hr'
    const sent = serve({ 'POST /door/open': { key: 'k1', name: 'Main door' }, 'GET /door/code': CODE })
    open('/door')
    expect(await find('img', 'QR code for arriving and leaving')).toBeVisible()
    expect(screen.getByRole('heading', { name: '09:41' })).toBeVisible()
    expect(bodies(sent, 'POST', '/door/open')).toEqual([{ link: 'link-of-hr-link-of-hr' }])
    expect([localStorage.getItem('door-key'), location.hash]).toEqual(['k1', ''])
  })
  it('asks again for each new code, and says when there is none', async () => {
    localStorage.setItem('door-key', 'k1')
    let off = false
    const sent = serve({ 'GET /door/code': () => (off ? fail(403, 'HR has switched this screen off') : { ...CODE, next_in: 10 }) })
    open('/door')
    await find('img', 'QR code for arriving and leaving')
    await waitFor(() => expect(sent.filter((s) => s.path === '/door/code').length).toBeGreaterThan(2))
    off = true
    expect(await screen.findByRole('alert')).toHaveTextContent('HR has switched this screen off')
    expect(screen.queryByRole('img', { name: /QR code/ })).toBeNull()
  })
  it('without a link it says what is needed', async () => {
    serve({})
    open('/door')
    expect(await screen.findByRole('alert')).toHaveTextContent('Open the link that HR made for this screen')
  })
})

describe('QR screen', () => {
  const screens: ScreensOut = { screens: [{ id: 1, name: 'Main door', is_active: true, state: 'on', opened_at: '2026-12-10T04:00:00', last_seen_at: '2026-12-22T04:00:00', network: '202.51.74.10' }], networks: [], may_change: true }
  it('HR adds a screen and sees its link once', async () => {
    const sent = serve({ ...base(HR), 'GET /qr-screens': screens, 'POST /qr-screens': { screen: { ...screens.screens[0], id: 2, name: 'Back door', state: 'link' }, link: 'abc123' } })
    open('/screens')
    await userEvent.click(await find('button', 'Add a screen'))
    await userEvent.type(screen.getByLabelText('Where does it stand?'), 'Back door')
    await userEvent.click(screen.getByRole('button', { name: 'Add' }))
    const box = within(await find('dialog', 'Link for Back door'))
    expect(box.getByText(/\/door#abc123$/)).toBeVisible()
    expect(box.getByRole('img', { name: 'The link as a QR code' })).toBeVisible()
    expect(bodies(sent, 'POST', '/qr-screens')).toEqual([{ name: 'Back door' }])
  })
  it('a new link stops the old tablet, so it asks first; a network is added', async () => {
    const sent = serve({ ...base(HR), 'GET /qr-screens': screens, 'POST /qr-screens/1/link': { screen: screens.screens[0], link: 'new1' }, 'PUT /qr-screens/networks': screens })
    open('/screens')
    await userEvent.click(await find('button', 'New link'))
    expect(await screen.findByText(/stops at once/)).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Make a new link' }))
    await userEvent.click(within(await find('dialog', 'Link for Main door')).getByRole('button', { name: 'Done' }))
    await userEvent.click(screen.getByRole('button', { name: 'Add a network' }))
    await userEvent.type(screen.getByLabelText('Network 1'), '110.44.1.0/24')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(bodies(sent, 'PUT', '/qr-screens/networks')).toEqual([{ networks: ['110.44.1.0/24'] }]))
  })
  it('the founder only looks', async () => {
    serve({ ...base(FOUNDER), 'GET /qr-screens': { ...screens, may_change: false } })
    open('/screens')
    expect(await find('heading', 'Main door')).toBeVisible()
    expect(screen.queryByRole('button', { name: /New link|Switch off|Add/ })).toBeNull()
  })
})

describe('Today', () => {
  const one = (id: number, full_name: string, more: Partial<TodayPerson>): TodayPerson => ({ employee: { id, login_id: `T${id}`, full_name, photo_id: null }, kind: 'teacher', position: null, department_id: null, department: null, part_time: false, state: 'not_yet', arrived: null, left: null, starts: '10:00:00', late: null, leave: null, other_phone: false, may_correct: true, ...more })
  const TODAY: TodayOut = { day: '2027-01-20', now: '2027-01-20T10:40:00', since: '2026-12-10', people: [
    one(1, 'Asha Rai', { state: 'here', arrived: '2027-01-20T10:25:00', late: 25, other_phone: true }), one(2, 'Bir Lama', { state: 'late', kind: 'other', department_id: 3, department: 'Security' }), one(3, 'Chet Sen', { state: 'leave', leave: 'day' }), one(4, 'Dev Rai', { state: 'left', arrived: '2027-01-20T09:50:00', left: '2027-01-20T10:30:00' })] }
  it('shows who is here, late and on leave, and filters', async () => {
    serve({ ...base(HR), 'GET /times/today': TODAY })
    open('/today')
    const row = (await find('link', 'Asha Rai')).closest('tr')!
    expect(row).toHaveTextContent('10:25'); expect(row).toHaveTextContent('25 min late'); expect(row).toHaveTextContent('Other phone')
    expect(screen.getByRole('link', { name: 'Asha Rai' })).toHaveAttribute('href', '/employees/1?tab=times')
    await userEvent.click(screen.getByRole('tab', { name: 'Late, not here 1' }))
    expect(screen.queryByRole('link', { name: 'Asha Rai' })).toBeNull()
    expect(screen.getByText('Not here yet')).toBeVisible()
    await userEvent.click(screen.getByRole('tab', { name: 'All 4' }))
    await userEvent.selectOptions(screen.getByLabelText('Department'), 'Security')
    expect(screen.getByText('1 person')).toBeVisible()
  })
})

describe('Missing records', () => {
  const cls = { offering_id: 7, for_day: '2026-12-08', day: '2026-12-08', start: '10:30:00', end: '11:30:00', subject: 'Database', section: 'BIT-N' }
  const MISSING: MissingOut = {
    month: '2026-12-01', since: '2026-12-01', before: 2, asked: [{ employee: TARA, request: REQUEST, scans: [], may_correct: true, why_not: null }],
    no_scan: [{ employee: { ...TARA, id: 30, full_name: 'Hira Rai' }, kind: 'other', day: '2026-12-18', starts: '10:00:00', classes: [], may_correct: false, why_not: 'Nobody corrects the own times' }],
    taken: [{ employee: TARA, kind: 'teacher', day: '2026-12-17', starts: '10:00:00', classes: [cls], may_correct: true, why_not: null }],
    classes: [{ ...cls, teachers: [TARA, { ...TARA, id: 42, full_name: 'Bir Lama' }], until: '2026-12-15', taught: null, may_confirm: true, may_undo: false, why_not: null }],
  }
  it('confirms, refuses with a reason, and writes another time', async () => {
    const sent = serve({ ...base(HR), 'GET /times/missing': MISSING, 'POST /time-requests/9/answer': undefined, 'PUT /employees/41/times/2026-12-21': undefined, 'PUT /employees/41/times/2026-12-17': undefined })
    open('/missing')
    await userEvent.click(await find('button', 'Confirm'))
    await waitFor(() => expect(bodies(sent, 'POST', '/time-requests/9/answer')).toEqual([{ accept: true, answer: null }]))
    await userEvent.click(screen.getByRole('button', { name: 'Refuse' }))
    const no = within(await find('dialog', 'Refuse the time of Tara Sen?'))
    await userEvent.type(no.getByLabelText('Reason'), 'You were not here')
    await userEvent.click(no.getByRole('button', { name: 'Refuse' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/time-requests/9/answer')[1]).toEqual({ accept: false, answer: 'You were not here' }))
    await userEvent.click(screen.getByRole('button', { name: 'Other time' }))
    const box = within(await find('dialog', 'Tara Sen, Mon 21 Dec'))
    expect(box.getByLabelText('Arrived')).toHaveValue('10:05')
    await userEvent.type(box.getByLabelText('Reason'), 'Seen at 9:55')
    await userEvent.click(box.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(bodies(sent, 'PUT', '/employees/41/times/2026-12-21')).toEqual([{ arrived: '10:05', left: null, reason: 'Seen at 9:55' }]))
  })
  it('marks that somebody was not here, and nobody corrects the own times', async () => {
    const sent = serve({ ...base(HR), 'GET /times/missing': MISSING, 'PUT /employees/41/times/2026-12-17': undefined })
    open('/missing')
    expect(await screen.findByText('Nobody corrects the own times')).toBeVisible()
    expect(screen.getByText(/2 records are still open in the month before/)).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Write the time' }))
    const box = within(await find('dialog', 'Tara Sen, Thu 17 Dec'))
    await userEvent.click(box.getByLabelText('This person was not here'))
    expect(box.queryByLabelText('Arrived')).toBeNull()
    await userEvent.type(box.getByLabelText('Reason'), 'Was ill')
    await userEvent.click(box.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(bodies(sent, 'PUT', '/employees/41/times/2026-12-17')).toEqual([{ absent: true, reason: 'Was ill' }]))
  })
  it('management with only the tick "Leave" gets no link to a page it may not open', async () => {
    serve({ ...base(person('staff', { id: 33, levels: ['management'], rights: ['decide_leave'] })), 'GET /times/missing': MISSING })
    open('/missing')
    expect((await screen.findAllByText('Tara Sen'))[0]).toBeVisible()
    expect(screen.queryByRole('link', { name: /Tara Sen/ })).toBeNull()
  })
  it('confirms that a class was taught, and by whom', async () => {
    const sent = serve({ ...base(HR), 'GET /times/missing': MISSING, 'POST /classes-taught': undefined })
    open('/missing')
    await userEvent.click(await find('button', 'It was taught'))
    const box = within(await find('dialog', 'This class was taught'))
    await userEvent.selectOptions(box.getByLabelText('Who taught it?'), 'Bir Lama')
    await userEvent.type(box.getByLabelText('Reason'), 'The students confirm it')
    await userEvent.click(box.getByRole('button', { name: 'Confirm' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/classes-taught')).toEqual([{ offering_id: 7, for_day: '2026-12-08', teacher_id: 42, reason: 'The students confirm it' }]))
  })
})

describe('The times of one person', () => {
  const EMPLOYEE = { ...TARA, kind: 'teacher', position: 'Lecturer', department: null, program: 'BIT', part_time: false, phone: null, email: null, state: 'working', last_day: null, is_active: true, waits_for_login: false, missing: [], details: [], department_id: null, program_id: null, weekdays: null, usual_weekdays: [1, 2, 3, 4, 5], work_start: '07:00:00', work_end: '12:00:00', usual_start: '10:00:00', usual_end: '17:00:00', first_day: null, paid_days: null, college_paid_days: 12, left_reason: null, classes: [], tabs: ['overview', 'times', 'leave'], may_change: false, why_not_leave: null, may_give_password: false } satisfies EmployeeFull
  it('HR sees the month, takes a correction back, and remembers a new phone', async () => {
    const typed = { ...DAY, typed_by: 'Hira Rai', reason: 'Seen at the door' }
    const sent = serve({ ...base(HR), 'GET /employees/41': EMPLOYEE, 'GET /employees/41/times': { ...MONTH, days: [typed, NONE] }, 'POST /employees/41/times/2026-12-22/undo': undefined, 'DELETE /employees/41/phone': undefined })
    open('/employees/41')
    expect(await screen.findByText('07:00 to 12:00')).toBeVisible()
    await userEvent.click(screen.getByRole('tab', { name: 'Times' }))
    expect(await screen.findByText('Written by Hira Rai: Seen at the door (scanned 10:25, 17:02)')).toBeVisible()
    expect(screen.getByText('25 min late')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Take back' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/employees/41/times/2026-12-22/undo')).toHaveLength(1))
    await userEvent.click(screen.getByRole('button', { name: 'New phone' }))
    await userEvent.click(await find('button', 'Yes, a new phone'))
    await waitFor(() => expect(bodies(sent, 'DELETE', '/employees/41/phone')).toHaveLength(1))
    await userEvent.click(screen.getByRole('button', { name: 'The month before' }))
    await waitFor(() => expect(sent.at(-1)!.path).toBe('/employees/41/times?month=2026-11-01'))
  })
  it('an answer "no" can be opened again', async () => {
    const no = { ...NONE, request: { ...REQUEST, status: 'refused' as const, answer: 'You were not here' } }
    const sent = serve({ ...base(HR), 'GET /employees/41': EMPLOYEE, 'GET /employees/41/times': { ...MONTH, days: [no] }, 'POST /time-requests/9/reopen': undefined })
    open('/employees/41?tab=times')
    await userEvent.click(await find('button', 'Answer again'))
    await waitFor(() => expect(bodies(sent, 'POST', '/time-requests/9/reopen')).toHaveLength(1))
  })
  it('My times: I forgot to scan, and taking it back', async () => {
    const mine: MyTimesOut = { ...MONTH, days: [{ ...DAY, may_correct: false }, { ...NONE, may_ask: true, may_correct: false }, { ...NONE, day: '2026-12-18', request: { ...REQUEST, day: '2026-12-18', arrived: '2026-12-18T10:05:00' } }], today: { ...NONE, day: '2027-01-20', state: 'open' }, why_not_scan: null }
    const sent = serve({ ...base(person('teacher', { id: 41 })), 'GET /me/times': mine, 'POST /me/times/requests': mine, 'POST /me/times/requests/9/take-back': undefined })
    open('/my-times')
    expect(await screen.findByText('Not scanned yet')).toBeVisible()
    expect(screen.getByText('Asked for 10:05: The phone was empty')).toBeVisible()
    expect(screen.queryByText('Sun 20 Dec')).toBeNull() // a free day without anything
    await userEvent.click(screen.getByRole('button', { name: 'Correct' }))
    const box = within(await find('dialog', 'I forgot to scan'))
    expect(box.getByLabelText('Arrived')).toHaveValue('10:00')
    await userEvent.type(box.getByLabelText('Reason'), 'Forgot it at home')
    await userEvent.click(box.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/me/times/requests')).toEqual([{ day: '2026-12-21', arrived: '10:00', left: null, reason: 'Forgot it at home' }]))
    await userEvent.click(screen.getByRole('button', { name: 'Take back' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/me/times/requests/9/take-back')).toHaveLength(1))
  })
  it('the founder has no own times', async () => {
    serve({ ...base(FOUNDER) })
    await act(async () => { open('/my-times') })
    expect(await screen.findByText(/This page does not exist/)).toBeVisible()
  })
})
