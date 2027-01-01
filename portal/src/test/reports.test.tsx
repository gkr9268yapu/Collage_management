import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { DetailField, DetailGroup, ReportOut } from '../lib/types'
import { scale, sheets } from '../pages/admin/Reports'
import { base, open, person, serve } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const level1 = person('staff', { levels: ['numbers'], full_name: 'Maya Numbers' })
const n = (name: string | null, studying: number, added = 0, dropped_out = 0, passed_out = 0) => ({ id: name === null ? null : name.charCodeAt(0), name, studying, added, dropped_out, passed_out })
const REPORT: ReportOut = {
  sessions: [{ id: 5, name: 'Nov-Dec 2026', running: true }, { id: 4, name: 'Sep-Oct 2026', running: false }], programs: [{ id: 1, code: 'BIT', name: 'Bachelor of IT' }, { id: 2, code: 'MBA', name: 'Master of Business' }],
  session_id: 5, program_id: null, studying: { total: 10, women: 6, men: 3, other: 0, unknown: 1, on_break: 2, no_class: 1 },
  by_session: [{ id: 4, name: 'Sep-Oct 2026', studying: 7, added: 8, dropped_out: 0, passed_out: 1 }, { id: 5, name: 'Nov-Dec 2026', studying: 9, added: 4, dropped_out: 2, passed_out: 0 }],
  provinces: [
    { kind: 'nepal', name: 'Koshi', count: 6, places: [{ name: 'Morang', count: 4 }, { name: 'Not filled in', count: 2 }] }, { kind: 'nepal', name: 'Bagmati', count: 1, places: [{ name: 'Kathmandu', count: 1 }] },
    { kind: 'abroad', name: 'Another country', count: 1, places: [{ name: 'India', count: 1 }] }, { kind: 'unknown', name: 'Not filled in', count: 2, places: [{ name: 'Not filled in', count: 2 }] },
  ],
  by_program: [{ id: 1, code: 'BIT', name: 'Bachelor of IT', sections: [n('N', 5, 3, 1), n('M', 3), n(null, 1)] }, { id: 2, code: 'MBA', name: 'Master of Business', sections: [n('X', 1, 1, 1)] }],
}
const cells = (row: HTMLElement) => within(row).getAllByRole('cell').map((c) => c.textContent)
beforeEach(() => vi.unstubAllGlobals())

describe('Reports', () => {
  it('Level 1 finds it on the home page and sees the numbers', async () => {
    serve({ ...base(level1), 'GET /reports': REPORT })
    open('/')
    await userEvent.click(await find('link', 'Open Reports'))
    const now = within(await find('region', 'Studying now'))
    expect(now.getByText('10')).toBeVisible()
    expect(now.getByText('2 more than the session before')).toBeVisible()
    const added = within(screen.getByRole('region', { name: 'Added' }))
    expect(added.getAllByRole('listitem').map((x) => x.textContent)).toEqual(['8 in Sep-Oct 2026', '4 in Nov-Dec 2026'])
    expect(added.getByText('4 fewer than the session before')).toBeVisible()
    const rows = (name: string) => within(screen.getByRole('region', { name })).getAllByRole('listitem').map((x) => x.textContent)
    expect(rows('Women and men')).toEqual(['Women660%', 'Men330%', 'Not filled in110%']) // "Other" is 0: not shown
    expect(screen.getByText('Who studies now. 2 more on a study break')).toBeVisible()
    expect(rows('Address filled in')).toEqual(['Filled in880%', 'Not yet220%'])
    expect(rows('Students over time')).toEqual(['7Sep-Oct 2026', '9Nov-Dec 2026'])
    expect(screen.getByText('Studying at the end of each session (1 more not in a class yet)')).toBeVisible()
    expect(within(screen.getAllByRole('navigation')[0]!).getAllByRole('link').map((x) => x.textContent)).toEqual(['Home', 'Notices', 'Reports', 'My times', 'My leave', 'My salary', 'Settings'])
  })
  it('for Level 1 no number is a link', async () => {
    serve({ ...base(level1), 'GET /reports': REPORT })
    open('/reports')
    await find('region', 'Studying now')
    expect(screen.queryAllByTitle('See these students')).toHaveLength(0)
  })
  it('who may see the records can click a number', async () => {
    const boss = person('staff', { levels: ['founder'], rights: ['see_reports', 'see_students'] })
    serve({ ...base(boss), 'GET /reports': { ...REPORT, program_id: 1 } })
    open('/reports?program=1')
    const to = (name: string) => screen.getByRole('link', { name: `${name}: see these students` }).getAttribute('href')
    await find('region', 'Studying now')
    expect(to('10, Studying now')).toBe('/records?program=1')
    expect(to('2, Dropped out')).toBe('/records?program=1&event=dropped_out&session=5')
    expect(to('6, Women')).toBe('/records?program=1&gender=Female')
    expect(to('1, Not filled in')).toBe('/records?program=1&gender=none')
    expect(to('2, on a study break')).toBe('/records?program=1&status=on_break')
    expect(to('1, not in a class yet')).toBe('/records?program=1&no_class=1')
    expect(to('2, Not yet')).toBe('/records?program=1&province=none')
    expect(to('6, Koshi')).toBe('/records?program=1&province=Koshi')
    expect(to('1, Another country')).toBe('/records?program=1&province=abroad')
    expect(to('3, BIT N, added')).toBe('/records?program=1&section=78&event=added&session=5')
    expect(to('1, BIT no section yet, studying')).toBe('/records?program=1&section=0')
    await userEvent.click(screen.getByRole('button', { name: /^Koshi/ }))
    expect(to('4, Koshi, Morang')).toBe('/records?program=1&province=Koshi&district=Morang')
    expect(to('2, Koshi, Not filled in')).toBe('/records?program=1&province=Koshi&district=none')
    expect(within(screen.getByRole('region', { name: 'Passed out' })).queryByTitle('See these students')).toBeNull() // 0 students
  })
  it('a province shows its districts', async () => {
    serve({ ...base(level1), 'GET /reports': REPORT })
    open('/reports')
    const list = (name: string) => within(screen.getByRole('list', { name })).queryAllByRole('listitem').map((x) => x.textContent)
    await userEvent.click(await find('button', /^Koshi/))
    expect(list('Koshi')).toEqual(['Morang4', 'Not filled in2'])
    await userEvent.click(screen.getByRole('button', { name: /^Another country/ }))
    expect(list('Another country')).toEqual(['India1'])
    expect(screen.queryByRole('list', { name: 'Koshi' })).toBeNull() // one at a time
    await userEvent.click(screen.getByRole('button', { name: /^Not filled in/ }))
    expect(screen.getByText(/^2 students without a province/)).toBeVisible()
  })
  it('a program shows its sections, and the last line adds all up', async () => {
    serve({ ...base(level1), 'GET /reports': REPORT })
    open('/reports')
    const table = within(await screen.findByRole('table', {}, { timeout: 5000 }))
    expect(cells(table.getAllByRole('row')[4]!)).toEqual(['No section yet', '', '1', '0', '0', '0']) // few sections: open at once
    await userEvent.click(table.getByRole('button', { name: 'BIT' }))
    await userEvent.click(table.getByRole('button', { name: 'MBA' }))
    expect(table.getAllByRole('row').slice(1).map(cells)).toEqual([['BITBachelor of IT', '2', '9', '3', '1', '0'], ['MBAMaster of Business', '1', '1', '1', '1', '0'], ['All programs', '3', '10', '4', '2', '0']])
  })
  it('many sections are closed until a click', async () => {
    const many = Array.from({ length: 8 }, (_, i) => n(`S${i}`, 1))
    serve({ ...base(level1), 'GET /reports': { ...REPORT, by_program: [{ ...REPORT.by_program[0]!, sections: many }, REPORT.by_program[1]!] } })
    open('/reports')
    const table = within(await screen.findByRole('table', {}, { timeout: 5000 }))
    expect(table.getAllByRole('row')).toHaveLength(4)
    await userEvent.click(table.getByRole('button', { name: 'MBA' }))
    expect(table.getByText('Section X')).toBeVisible()
    expect(table.queryByText('Section S0')).toBeNull()
  })
  it('chooses a program and a session', async () => {
    const sent = serve({ ...base(level1), 'GET /reports': REPORT, 'GET /reports?session_id=4&program_id=2': { ...REPORT, session_id: 4, program_id: 2, by_program: [REPORT.by_program[1]!] } })
    open('/reports')
    await userEvent.selectOptions(await screen.findByLabelText('Program', {}, { timeout: 5000 }), 'MBA')
    await userEvent.selectOptions(screen.getByLabelText('Session'), 'Sep-Oct 2026')
    await waitFor(() => expect(sent.at(-1)?.path).toBe('/reports?session_id=4&program_id=2'))
    expect(await screen.findByText('Section X')).toBeVisible() // one program is open at once
    expect(screen.queryByText('All programs', { selector: 'td' })).toBeNull()
  })
  it('a new college without sessions and students', async () => {
    serve({ ...base(level1), 'GET /reports': { ...REPORT, sessions: [], session_id: null, by_session: [], programs: [], by_program: [], studying: { total: 0, women: 0, men: 0, other: 0, unknown: 0, on_break: 0, no_class: 0 } } })
    open('/reports')
    expect(await screen.findAllByText('No session has started yet', {}, { timeout: 5000 })).toHaveLength(4)
    expect(screen.getByText('Nobody studies here now.')).toBeVisible()
  })
  it('an older session: "Studying now" stays today, and says how many it was then', async () => {
    serve({ ...base(level1), 'GET /reports': { ...REPORT, session_id: 4, by_session: REPORT.by_session.slice(0, 1) } })
    open('/reports')
    const now = within(await find('region', 'Studying now'))
    expect(now.getByText('10')).toBeVisible()
    expect(now.getByText('7 at the end of Sep-Oct 2026')).toBeVisible()
    expect(within(screen.getByRole('region', { name: 'Added' })).getByText('The first session')).toBeVisible()
    expect(screen.getByText('From the second session on, a line shows the change.')).toBeVisible()
  })
  it('the lines of the chart are on round numbers', () => {
    expect([1, 4, 10, 126, 2000].map((n) => scale(n))).toEqual([[0, 1], [0, 1, 2, 3, 4], [0, 5, 10], [0, 50, 100, 150], [0, 500, 1000, 1500, 2000]])
  })
  it('the Excel file has the same numbers', () => {
    const [now, sessions, places, programs] = sheets(REPORT)
    expect(now!.rows).toContainEqual(['Total', 10])
    expect(sessions!.rows.at(-1)).toEqual(['Nov-Dec 2026', 9, 4, 2, 0])
    expect(places!.rows).toContainEqual(['Koshi', 'Morang', 4])
    expect(programs!.rows.at(-1)).toEqual(['All', '', 10, 4, 2, 0])
  })
  it('is closed for the others', async () => {
    for (const levels of [['records'], ['reception'], ['management']]) {
      serve(base(person('staff', { levels })))
      const page = open('/reports')
      expect(await screen.findByText(/^This page does not exist/, {}, { timeout: 5000 })).toBeVisible()
      expect(screen.queryByRole('link', { name: 'Reports' })).toBeNull()
      page.unmount()
    }
  })
})

describe('province and district in the form', () => {
  const field = (key: string, label: string, more: Partial<DetailField> = {}): DetailField => ({ key, label, column: label, kind: 'text', max: 80, options: [], value: null, country: null, within: null, districts: {}, ...more })
  const details: DetailGroup[] = [{ key: 'permanent', title: 'Permanent address', fields: [
    field('permanent_province', 'Province', { options: ['Koshi', 'Bagmati'], country: 'permanent_country' }),
    field('permanent_district', 'District', { country: 'permanent_country', within: 'permanent_province', districts: { Koshi: ['Jhapa', 'Morang'], Bagmati: ['Kathmandu'] } }),
    field('permanent_country', 'Country'),
  ] }]
  it('chooses a district of the province; another country is typed', async () => {
    const sent = serve({ ...base(person('admin')), 'GET /admin/programs': [{ id: 1, code: 'BIT', name: 'BIT', is_active: true }], 'GET /admin/programs/1/sections': [], 'GET /admin/students': [], 'GET /admin/student-details': details, 'POST /admin/students': { id: 1, temporary_password: 'x' } })
    open('/students')
    await userEvent.click(await find('button', 'Add student'))
    const form = within(await find('dialog', 'Add student'))
    await userEvent.click(await form.findByText('Permanent address'))
    const names = () => within(form.getByLabelText('District')).getAllByRole('option').map((x) => x.textContent)
    expect(names()).toEqual(['Choose the province first'])
    await userEvent.selectOptions(form.getByLabelText('Province'), 'Koshi')
    expect(names()).toEqual(['Not known', 'Jhapa', 'Morang'])
    await userEvent.selectOptions(form.getByLabelText('District'), 'Morang')
    await userEvent.selectOptions(form.getByLabelText('Province'), 'Bagmati')
    expect(form.getByLabelText('District')).toHaveValue('') // Morang is not in Bagmati
    await userEvent.type(form.getByLabelText(/^Country/), 'India')
    expect(form.getByLabelText('Province').tagName).toBe('INPUT')
    fireEvent.change(form.getByLabelText('Province'), { target: { value: 'Bihar' } })
    await userEvent.type(form.getByLabelText('District'), 'Patna')
    await userEvent.type(form.getByLabelText(/^Student ID/), 'N1')
    await userEvent.type(form.getByLabelText(/^Full name/), 'New One')
    await userEvent.selectOptions(form.getByLabelText('Program'), '1')
    await userEvent.click(form.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'POST' && s.path === '/admin/students')?.body).toMatchObject({ details: { permanent_country: 'India', permanent_province: 'Bihar', permanent_district: 'Patna' } }))
  })
})
