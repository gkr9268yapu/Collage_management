/** Stage 18: salary. The list of HR, the approvals, the tab of an employee and My salary. */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { EmployeeFull, EmployeeSalaryOut, MySalaryOut, SalaryMonthOut, SalaryPerson } from '../lib/types'
import { money } from '../pages/shared/salary'
import { base, fail, open, person, serve } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const bodies = (sent: ReturnType<typeof serve>, method: string, path: string) => sent.filter((s) => s.method === method && s.path === path).map((s) => s.body)
const HR = person('staff', { id: 30, levels: ['hr'] }), FOUNDER = person('staff', { id: 31, levels: ['founder'], rights: ['see_employees', 'see_salaries', 'decide_salaries'] })
const who = (id: number, full_name: string) => ({ id, login_id: `T-${id}`, full_name, photo_id: null })
const P: SalaryPerson = {
  employee: who(41, 'Tara Sen'), kind: 'teacher', position: 'Lecturer', department: null, slip_id: null, month: '2026-11-01', state: 'ready', pay_kind: 'month',
  lines: [
    { key: 'base', kind: 'base', name: 'Monthly salary', amount: 40000, note: null, details: [] },
    { key: 'leave', kind: 'leave', name: 'Leave with deduction', amount: -1333.33, note: '1 day', details: [{ day: '2026-11-12', text: 'Leave with deduction' }] },
  ],
  tax: 0, total: 38666.67, carry: 0, open: [], special: ['First salary in the system'], choices: [], questions: [], sent_by: null, sent_at: null, agreed_by: null, agreed_at: null, paid_on: null,
  may_send: true, may_take_back: false, may_pay: false, may_undo_paid: false, may_agree: false, why_not_agree: null, may_undo_agree: false,
}
const RAM: SalaryPerson = { ...P, employee: who(42, 'Ram Rai'), total: 0.1, special: [] }
const OPEN: SalaryPerson = { ...P, employee: who(43, 'Gita Lama'), state: 'open', open: [{ kind: 'scan', text: '2 days without a scan', days: ['2026-11-03', '2026-11-04'], must: false }] }
const MONTH: SalaryMonthOut = { month: '2026-11-01', over: true, people: [P, RAM, OPEN], may_prepare: true, may_download: true }
const ASKED = { employee: who(41, 'Tara Sen'), month: '2026-10-01', may_answer: true, question: { id: 7, of_employee: true, question: 'Why no transport?', asked_by: 'Tara Sen', asked_at: '2026-12-01T04:00:00', answer: null, answered_by: null, answered_at: null } }
const hr = (m: SalaryMonthOut = MONTH) => ({ ...base(HR), 'GET /salaries': m, 'GET /salaries/questions': [ASKED] })
beforeEach(() => { window.scrollTo = vi.fn(); localStorage.clear() })

it('writes money as in Nepal', () => expect([money(150000), money(-1333.33), money(0)]).toEqual(['1,50,000.00', '-1,333.33', '0.00']))

describe('The page Salary', () => {
  it('HR sends who is ready, and can take somebody out', async () => {
    const sent = serve({ ...hr(), 'POST /salaries/send': null })
    open('/salary?show=ready')
    expect(await screen.findByText('2 people, Rs 38,666.77')).toBeVisible()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Ram Rai' }))
    await userEvent.click(screen.getByRole('button', { name: 'Send to be agreed' }))
    await userEvent.click(within(await find('dialog', /Send the salary of 1 person/)).getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/salaries/send')).toEqual([{ month: '2026-11-01', user_ids: [41], total: 38666.67 }]))
  })
  it('shows the open questions, where to answer them, and sends anyway only after a question', async () => {
    const sent = serve({ ...hr(), 'POST /salaries/send': null })
    open('/salary?open=43')
    const box = within(await find('complementary', 'One salary'))
    expect(box.getByRole('link', { name: 'Missing records' })).toHaveAttribute('href', expect.stringContaining('/missing?month=2026-11-01'))
    await userEvent.click(box.getByRole('button', { name: 'Send anyway' }))
    expect(bodies(sent, 'POST', '/salaries/send')).toEqual([])
    await userEvent.click(within(await find('dialog', 'Send it with open questions?')).getByRole('button', { name: 'Send anyway' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/salaries/send')).toEqual([{ month: '2026-11-01', user_ids: [43], total: 38666.67, anyway: true }]))
  })
  it('writes what was paid, and the server says why when it does not work', async () => {
    const agreed = { ...P, slip_id: 5, state: 'agreed' as const, may_send: false, may_pay: true }
    const sent = serve({ ...hr({ ...MONTH, people: [agreed] }), 'POST /salaries/paid': fail(422, 'This day is too long ago. Please check it') })
    open('/salary?show=agreed')
    await userEvent.click(await find('button', 'Mark as paid'))
    const box = within(await find('dialog', 'Mark as paid'))
    await userEvent.click(box.getByRole('button', { name: 'Mark as paid' }))
    expect(await box.findByRole('alert')).toHaveTextContent('too long ago')
    expect(bodies(sent, 'POST', '/salaries/paid')).toEqual([{ slip_ids: [5], paid_on: expect.stringMatching(/^\d{4}-\d\d-\d\d$/) }])
  })
  it('adds a line for many people at once', async () => {
    const sent = serve({ ...hr(), 'POST /salaries/lines': null })
    open('/salary')
    await userEvent.click(await find('button', 'Add a line for many'))
    const box = within(await find('dialog', 'Add a line for many people'))
    await userEvent.type(box.getByLabelText('Amount in Rs'), '5000')
    await userEvent.type(box.getByLabelText('Name'), 'Dashain')
    await userEvent.click(box.getByRole('checkbox', { name: /Ram Rai/ }))
    await userEvent.click(box.getByRole('button', { name: 'Add for 2 people' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/salaries/lines')).toEqual([{ user_ids: [41, 43], kind: 'add', name: 'Dashain', amount: 5000, first_month: '2026-11-01', last_month: '2026-11-01' }]))
  })
  it('answers what employees ask', async () => {
    const sent = serve({ ...hr(), 'POST /salaries/questions/7/answer': null })
    open('/salary?show=questions')
    expect(await screen.findByText('Why no transport?')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Answer' }))
    await userEvent.type(within(await find('dialog', 'Your answer')).getByLabelText('Answer'), 'It starts in December')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/salaries/questions/7/answer')).toEqual([{ answer: 'It starts in December' }]))
  })
  it('management with the tick only looks', async () => {
    const m = person('staff', { id: 32, levels: ['management'], rights: ['see_salaries'] })
    const sent = serve({ ...base(m), 'GET /salaries': { ...MONTH, may_prepare: false, may_download: false, people: [{ ...P, may_send: false }] } })
    open('/salary?show=ready')
    expect(await screen.findByText('Tara Sen')).toBeVisible()
    for (const name of ['Send to be agreed', 'Add a line for many', 'Excel list']) expect(screen.queryByRole('button', { name })).toBeNull()
    expect(screen.queryByRole('tab', { name: /From employees/ })).toBeNull()
    expect(sent.some((s) => s.path === '/salaries/questions')).toBe(false)
  })
})

describe('Approvals of salaries', () => {
  const waits = { ...P, slip_id: 5, state: 'sent' as const, may_send: false, may_agree: true, sent_by: 'Hira Rai', sent_at: '2026-12-01T04:00:00' }
  const own = { ...RAM, slip_id: 6, state: 'sent' as const, may_send: false, why_not_agree: 'Nobody agrees to the own salary' }
  it('agrees to all that are allowed, with the total that was seen', async () => {
    const sent = serve({ ...base(FOUNDER), 'GET /salary-approvals': [{ month: '2026-11-01', people: [waits, own] }], 'POST /salary-approvals/agree': null })
    open('/approvals?list=salary')
    await userEvent.click(await find('button', 'Agree to one'))
    const box = within(await find('dialog', 'Agree to 1 person?'))
    expect(box.getByText(/1 person with a special case/)).toBeVisible()
    await userEvent.click(box.getByRole('button', { name: 'Agree' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/salary-approvals/agree')).toEqual([{ slip_ids: [5], total: 38666.67 }]))
  })
  it('the menu counts a month that waits, and only the news about salaries are read', async () => {
    const sent = serve({ ...base(FOUNDER), 'GET /salary-approvals': [{ month: '2026-11-01', people: [waits, own] }, { month: '2026-10-01', people: [own] }], 'POST /me/notifications/opened': { unread: 0 } })
    open('/approvals?list=salary')
    expect(await screen.findByLabelText('1 waiting')).toBeVisible()
    await waitFor(() => expect(bodies(sent, 'POST', '/me/notifications/opened')).toEqual([{ page: 'salary_approvals', ids: null }]))
  })
  it('asks HR about one person', async () => {
    const sent = serve({ ...base(FOUNDER), 'GET /salary-approvals': [{ month: '2026-11-01', people: [waits] }], 'POST /salary-approvals/5/ask': null })
    open('/approvals?list=salary&open=5')
    const panel = within(await find('complementary', 'One salary'))
    expect(panel.getByText('First salary in the system')).toBeVisible()
    await userEvent.click(panel.getByRole('button', { name: 'Ask HR' }))
    await userEvent.type(screen.getByLabelText('Your question'), 'Why so much?')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/salary-approvals/5/ask')).toEqual([{ question: 'Why so much?' }]))
  })
  it('HR with a management level has no salaries there', async () => {
    serve({ ...base(person('staff', { levels: ['hr', 'management'], rights: ['decide_leave'] })), 'GET /leave-approvals': [] })
    open('/approvals?list=salary')
    expect(await screen.findByText('Leave of employees that HR has checked. One answer is enough.')).toBeVisible()
  })
})

describe('The tab Salary of an employee', () => {
  const D: EmployeeSalaryOut = {
    employee: who(41, 'Tara Sen'), pay_kind: 'class', sent_until: '2026-11-01', shows_account: true, why_not_change: null, months: [{ ...P, slip_id: 5, state: 'paid', paid_on: '2026-12-02' }],
    terms: [{ id: 3, from_month: '2026-01-01', pay_kind: 'class', amount: 500, rates: [{ subject_id: 9, subject: 'Python', amount: 650 }], may_delete: false }],
    fixed: [{ id: 8, kind: 'add', name: 'Transport', amount: 2000, first_month: '2026-01-01', last_month: null, may_delete: false }], account: null, subjects: [{ id: 9, name: 'Python', code: 'PY1' }, { id: 10, name: 'Networks', code: 'NE1' }],
  }
  const E = { id: 41, login_id: 'T-41', full_name: 'Tara Sen', photo_id: null, kind: 'teacher', state: 'working', tabs: ['overview', 'salary'], classes: [], details: [], missing: [], may_change: false } as unknown as EmployeeFull
  it('writes a new amount with another one for a subject', async () => {
    const sent = serve({ ...base(HR), 'GET /employees/41': E, 'GET /employees/41/salary': D, 'PUT /employees/41/salary': D })
    open('/employees/41?tab=salary')
    await userEvent.click(await find('button', 'Write a new amount'))
    const box = within(await find('dialog', 'Write a new amount'))
    await userEvent.clear(box.getByLabelText('Amount in Rs for a class'))
    await userEvent.type(box.getByLabelText('Amount in Rs for a class'), '550')
    await userEvent.click(box.getByRole('button', { name: 'Another amount for one subject' }))
    await userEvent.selectOptions(box.getAllByLabelText('Subject')[1]!, '10')
    await userEvent.type(box.getAllByLabelText('Rs for a class')[1]!, '700')
    await userEvent.click(box.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(bodies(sent, 'PUT', '/employees/41/salary')).toEqual([{ from_month: expect.stringMatching(/-01$/), amount: 550, rates: [{ subject_id: 9, amount: 650 }, { subject_id: 10, amount: 700 }] }]))
  })
  it('a line that was used can only end', async () => {
    const sent = serve({ ...base(HR), 'GET /employees/41': E, 'GET /employees/41/salary': D, 'PATCH /salaries/lines/8': null })
    open('/employees/41?tab=salary')
    await userEvent.click(await find('button', 'Change'))
    const box = within(await find('dialog', 'Change Transport'))
    expect(box.getByLabelText('Amount in Rs')).toBeDisabled()
    await userEvent.selectOptions(box.getByLabelText('How long?'), 'one')
    await userEvent.click(box.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(bodies(sent, 'PATCH', '/salaries/lines/8')).toEqual([{ last_month: '2026-01-01' }]))
  })
  it('the own salary can not be changed', async () => {
    serve({ ...base(HR), 'GET /employees/41': E, 'GET /employees/41/salary': { ...D, why_not_change: 'Nobody changes the own salary' } })
    open('/employees/41?tab=salary')
    expect(await screen.findByText('Nobody changes the own salary.')).toBeVisible()
    for (const name of ['Write a new amount', 'Add a line', 'Change', 'Write it']) expect(screen.queryByRole('button', { name })).toBeNull()
  })
})

describe('My salary', () => {
  const MINE: MySalaryOut = { account: { bank: 'Nabil Bank', account_name: 'Tara Sen', account_number: '0012' }, months: [{ ...P, slip_id: 5, state: 'paid', paid_on: '2026-12-02', special: [] }] }
  it('shows the paid months with their lines, and asks HR', async () => {
    const sent = serve({ ...base(person('teacher')), 'GET /me/salary': MINE, 'POST /me/salary/5/questions': MINE })
    open('/my-salary')
    expect(await screen.findByText('Nabil Bank')).toBeVisible()
    expect(screen.getAllByText('Rs 38,666.67')).toHaveLength(2)
    await userEvent.click(screen.getByText('Leave with deduction', { selector: 'summary span' }))
    await userEvent.click(screen.getByRole('button', { name: 'Ask HR about it' }))
    await userEvent.type(screen.getByLabelText('Your question'), 'Why a deduction?')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
    await waitFor(() => expect(bodies(sent, 'POST', '/me/salary/5/questions')).toEqual([{ question: 'Why a deduction?' }]))
  })
})
