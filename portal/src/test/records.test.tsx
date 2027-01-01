import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { HistoryOut, RecordChoices, RecordRow, StudentDetail } from '../lib/types'
import { base, CLASS, fail, open, person, RESULT, SCORE, serve, SESSION } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const level2 = person('staff', { levels: ['records'], full_name: 'Rabi Records' })
const BIT = { id: 1, code: 'BIT', name: 'Bachelor of IT' }, N = { id: 3, name: 'N', batch_year: null }
const row = (id: number, full_name: string, more: Partial<RecordRow> = {}): RecordRow => ({ id, student_no: `11${id}`, full_name, photo_id: null, program: BIT, section: N, batch_year: null, study_status: 'studying', place: 'Koshi', attendance: 87.6, ...more })
const ROWS = [row(21, 'Asha Rai'), row(22, 'Bina Shah', { section: null, study_status: 'dropped_out', place: null, attendance: null })]
const CHOICES: RecordChoices = { programs: [{ ...BIT, sections: [N] }], sessions: [{ id: 5, name: 'Nov-Dec 2026', running: true }, { id: 4, name: 'Sep-Oct 2026', running: false }], provinces: ['Bagmati', 'Koshi'] }
const DETAIL = {
  student: {
    id: 21, student_no: '1121', full_name: 'Asha Rai', email: null, phone: null, photo_id: null, is_active: true, program: BIT, section: N, batch_year: null, study_status: 'studying', status_on: null, leaving_on: null,
    private: { guardian_name: 'Ram Rai', guardian_phone: null, details: [], statuses: [{ status: 'dropped_out', on_date: '2026-10-01', reason: 'Moved away', made_by: 'Anita', made_at: '2026-10-01T10:00:00', session: 'Sep-Oct 2026' }], breaks: null },
  },
  sessions: [SESSION], academic_session_id: 5,
  classes: [{ offering: CLASS, enrolled: true, attendance: { score: SCORE, days: [], session_start: SESSION.start_date, session_end: SESSION.end_date, joined_on: SESSION.start_date, today: '2026-12-29', class_weekdays: [1, 2, 3, 4, 5], holidays: [], changes: [] },
    work: [{ assignment_id: 70, title: 'ER diagram', kind: 'assignment', week_no: 1, due_at: '2026-12-01T10:00:00', max_marks: 5, result: RESULT }], parts: [], so_far: { total: 0, max_total: 0 }, grade: null }],
} as unknown as StudentDetail
const HISTORY = { sessions: [], gpa: 3.5, credits: 12, credits_missing: false, program: { ...BIT, total_credits: 120, started: '2026-09-01' } } as unknown as HistoryOut
const PAGES = { 'GET /records/choices': CHOICES, 'GET /records/students': ROWS, 'GET /records/students/21': DETAIL, 'GET /records/students/21/history': HISTORY }
beforeEach(() => vi.unstubAllGlobals())

describe('student records of Level 2', () => {
  it('finds the list on the home page', async () => {
    const sent = serve({ ...base(level2), ...PAGES })
    open('/')
    await userEvent.click(await find('link', 'Open Students'))
    const table = within(await screen.findByRole('table', {}, { timeout: 5000 }))
    expect(table.getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell').map((c) => c.textContent))).toEqual([
      ['ARAsha Rai', '1121', 'BIT-N', 'Studying', 'Koshi', '88%'], ['BSBina Shah', '1122', 'BIT', 'Dropped out', '–', '–']])
    expect(sent.filter((s) => s.path.startsWith('/records/students')).at(-1)?.path).toBe('/records/students?status=studying&limit=10&offset=0')
    expect(within(screen.getAllByRole('navigation')[0]!).getAllByRole('link').map((x) => x.textContent)).toEqual(['Home', 'Notices', 'Students', 'My times', 'My leave', 'My salary', 'Settings'])
  })
  it('the filters ask the server', async () => {
    const sent = serve({ ...base(level2), ...PAGES })
    open('/records')
    const last = async (path: string) => waitFor(() => expect(sent.filter((s) => s.path.startsWith('/records/students')).at(-1)?.path).toBe(`/records/students?${path}&limit=10&offset=0`))
    await screen.findByRole('option', { name: 'BIT' }, { timeout: 5000 })
    expect(screen.queryByLabelText('Section')).toBeNull()
    await userEvent.selectOptions(screen.getByLabelText('Program'), 'BIT')
    await userEvent.selectOptions(screen.getByLabelText('Section'), 'No section yet')
    await last('program_id=1&section_id=0&status=studying')
    await userEvent.selectOptions(screen.getByLabelText('Program'), '')
    await userEvent.selectOptions(screen.getByLabelText('From'), 'Koshi')
    await last('status=studying&province=Koshi')
    await userEvent.selectOptions(screen.getByLabelText('Came or left'), 'dropped_out')
    await last('province=Koshi&event=dropped_out&session_id=5') // everybody, not only who studies now
    expect(screen.getByLabelText('Status')).toHaveValue('all')
    await userEvent.selectOptions(screen.getByLabelText('Session'), 'Sep-Oct 2026')
    await last('province=Koshi&event=dropped_out&session_id=4')
    await userEvent.click(screen.getByRole('button', { name: 'Clear all' }))
    await last('status=studying')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Name or ID' }), 'asha')
    await last('search=asha&status=studying')
  })
  it('a filter from Reports can be taken away', async () => {
    const sent = serve({ ...base(level2), ...PAGES })
    open('/records?province=Koshi&district=Morang&gender=Female')
    await userEvent.click(await find('button', 'Remove the filter Women'))
    await userEvent.click(screen.getByRole('button', { name: 'Remove the filter Morang' }))
    await waitFor(() => expect(sent.at(-1)?.path).toBe('/records/students?status=studying&province=Koshi&limit=10&offset=0'))
  })
  it('one student: everything to read, nothing to change', async () => {
    serve({ ...base(level2), ...PAGES })
    open('/records?program=1')
    await userEvent.click(await find('link', 'Asha Rai'))
    expect(await find('heading', 'Asha Rai')).toBeVisible()
    expect(await screen.findByText('3.50')).toBeVisible()
    expect(screen.getByText('Ram Rai')).toBeVisible()
    expect(screen.getByText('Moved away')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Save as PDF' })).toBeVisible()
    for (const name of [/^Edit/, /^More/]) expect(screen.queryByRole('button', { name })).toBeNull()
    await userEvent.click(screen.getAllByRole('button', { name: CLASS.subject.name })[0]!)
    expect(screen.getByText('ER diagram')).toBeVisible()
    expect(screen.queryByRole('link', { name: /ER diagram|Open the class|All marks/ })).toBeNull() // the class is closed to them
    await userEvent.click(screen.getByRole('button', { name: 'Back' }))
    expect(await screen.findByLabelText('Program', {}, { timeout: 5000 })).toHaveValue('1') // the list as it was left
  })
  it('a teacher with Level 2 opens only the own classes', async () => {
    const other = { ...DETAIL, classes: [{ ...DETAIL.classes[0]!, offering: { ...CLASS, teachers: [] } }] }
    for (const [detail, links] of [[DETAIL, 1], [other, 0]] as const) {
      serve({ ...base(person('teacher', { levels: ['records'] })), ...PAGES, 'GET /records/students/21': detail })
      const page = open('/students/21')
      await find('heading', 'Asha Rai')
      await userEvent.click(screen.getAllByRole('button', { name: CLASS.subject.name })[0]!)
      expect(screen.queryAllByRole('link', { name: 'Open the class' })).toHaveLength(links)
      expect(screen.getByRole('link', { name: 'Courses' })).not.toHaveAttribute('aria-current')
      page.unmount()
    }
  })
  it('the admin gets the normal page of the student', async () => {
    const sent = serve({ ...base(person('admin')), ...PAGES, 'GET /students/21': fail(404, 'x') })
    open('/records')
    await userEvent.click(await find('link', 'Asha Rai'))
    await waitFor(() => expect(sent.some((s) => s.path === '/students/21')).toBe(true))
    expect(sent.some((s) => s.path.startsWith('/records/students/21'))).toBe(false)
  })
  it('is closed for the others', async () => {
    for (const me of [person('staff', { levels: ['numbers'] }), person('staff', { levels: ['management'], rights: ['see_reports'] }), person('teacher')]) {
      serve(base(me))
      const page = open('/records')
      expect(await screen.findByText(/^This page does not exist/, {}, { timeout: 5000 })).toBeVisible()
      page.unmount()
    }
  })
})
