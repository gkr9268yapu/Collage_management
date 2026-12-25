import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { ChangeDetail, ChangeOut } from '../lib/types'
import { base, fail, open, person, serve } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const admin = person('admin')
const change = (id: number, more: Partial<ChangeOut> = {}): ChangeOut => ({
  id, made_at: '2026-12-20T05:00:00', actor_name: 'Office Admin', level: 'Admin', kind: 'programs', title: 'Changed the subject Python (CSE101)', reason: null, reverted_by: null, ...more,
})
const detail = (more: Partial<ChangeDetail> = {}): ChangeDetail => ({
  change: change(4), reverts: null, items_total: 1, can_revert: true, why_not: null, warnings: [], also: [],
  items: [{ what: 'Subject', label: 'Python (CSE101)', action: 'changed', fields: [{ name: 'Credits', old: '3', new: '4' }] }], ...more,
})
beforeEach(() => vi.unstubAllGlobals())

describe('Change history', () => {
  it('is in the menu of the levels that have it, and of nobody else', async () => {
    serve(base(admin))
    open('/')
    expect(await find('link', 'Change history')).toHaveAttribute('href', '/changes')
  })
  it.each([['a teacher', person('teacher')], ['HR', person('staff', { levels: ['hr'] })]])('%s has no such page', async (_, me) => {
    const sent = serve(base(me))
    open('/changes')
    await find('navigation', 'Main menu')
    expect(screen.queryByRole('link', { name: 'Change history' })).toBeNull()
    expect(sent.some((s) => s.path.startsWith('/changes'))).toBe(false)
  })
  it('searches by person, kind and date', async () => {
    const sent = serve({ ...base(admin), 'GET /changes': [change(4)] })
    open('/changes')
    await find('button', /Changed the subject/)
    await userEvent.selectOptions(screen.getByRole('combobox', { name: /Kind/ }), 'settings')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Person or thing' }), 'Asha')
    await userEvent.type(screen.getByLabelText(/From/), '2026-12-01')
    await vi.waitFor(() => expect(sent.at(-1)!.path).toBe('/changes?search=Asha&kind=settings&first=2026-12-01&limit=50&offset=0'))
  })
  it('shows old and new, warns first, and reverts only with a reason', async () => {
    const warnings = ['“Credits” of Python (CSE101) was changed again by Second Admin, 21 Dec 2026, 10:00. The revert also overwrites that']
    const also = [{ what: 'Teacher of a class', label: 'Hari Thapa (T1)', action: 'deleted' as const, fields: [] }]
    const sent = serve({ ...base(admin), 'GET /changes': [change(4)], 'GET /changes/4': detail({ warnings, also }), 'POST /changes/4/revert': detail() })
    open('/changes')
    await userEvent.click(await find('button', /Changed the subject/))
    const panel = within(await find('complementary', 'One change'))
    expect(await panel.findByText('Credits')).toBeVisible()
    expect([panel.getByText('3').tagName, panel.getByText('4').tagName]).toEqual(['DEL', 'INS'])
    expect(panel.getByText(/changed again by Second Admin/)).toBeVisible()
    expect(panel.getByText(/Teacher of a class: Hari Thapa/)).toBeVisible()
    await userEvent.click(panel.getByRole('button', { name: 'Revert this change' }))
    const dialog = within(await find('dialog', 'Revert this change?'))
    expect(dialog.getByLabelText('Why?')).toBeRequired()
    await userEvent.type(dialog.getByLabelText('Why?'), 'Wrong subject')
    await userEvent.click(dialog.getByRole('button', { name: 'Revert' }))
    expect(await screen.findByText(/^Reverted\. /)).toBeVisible()
    expect(sent.find((s) => s.method === 'POST' && s.path.includes('revert'))!.body).toEqual({ reason: 'Wrong subject' })
  })
  it('says why something can’t be reverted, and keeps the reason of the server', async () => {
    serve({ ...base(admin), 'GET /changes': [change(4)], 'GET /changes/4': detail({ can_revert: false, why_not: 'Networks is already used' }) })
    open('/changes?open=4')
    expect(await screen.findByText('Networks is already used.')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Revert this change' })).toBeNull()
  })
  it('a revert that fails keeps the window and says why', async () => {
    serve({ ...base(admin), 'GET /changes': [change(4)], 'GET /changes/4': detail(), 'POST /changes/4/revert': fail(409, 'This change was already reverted') })
    open('/changes?open=4')
    await userEvent.click(await find('button', 'Revert this change'))
    const dialog = within(await find('dialog', 'Revert this change?'))
    await userEvent.type(dialog.getByLabelText('Why?'), 'A mistake')
    await userEvent.click(dialog.getByRole('button', { name: 'Revert' }))
    expect(await dialog.findByText('This change was already reverted')).toBeVisible()
  })
})
