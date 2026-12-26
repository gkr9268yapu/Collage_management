import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { LoginDeviceOut, LoginsOut, PersonAccess, StepOut } from '../lib/types'
import { base, fail, open, person, serve } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const RIGHTS = ['see_reports', 'decide_access']
const admin = person('admin', { login_id: 'admin', full_name: 'Office', email: 'office@example.com', email_step: true })
const founder = person('staff', { login_id: 'F1', levels: ['founder'], rights: RIGHTS, email: 'f@example.com', email_step: true })
const step = (more: Partial<StepOut> = {}): StepOut => ({ ticket: 'ticket-1', first: false, needs_email: false, may_change_email: false, email: 'o•••@example.com', problem: null, backup: true, wait_seconds: 0, minutes: 10, ...more })
const device = (id: number, more: Partial<LoginDeviceOut> = {}): LoginDeviceOut => ({ id, name: 'Chrome on Windows', kind: 'web', ip: '192.0.2.7', first_at: '2026-12-01T05:00:00', last_at: '2026-12-26T05:00:00', current: false, logged_in: true, known_until: null, ...more })
const logins = (devices: LoginDeviceOut[], more: Partial<LoginsOut> = {}): LoginsOut => ({ email_step: false, email: null, known_days: 90, backup_left: 0, devices, ...more })
const CODES = Array.from({ length: 10 }, (_, i) => `ABCD-234${i}`)
const session = (me = admin, backup_codes: string[] | null = null) => ({ access_token: 't', expires_in: 900, user: me, backup_codes })

async function password() {
  await userEvent.type(await screen.findByLabelText('Student or Staff ID'), 'admin')
  await userEvent.type(screen.getByLabelText(/^Password/), 'secret-1')
  await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
}
beforeEach(() => vi.unstubAllGlobals())

describe('the code on a new device', () => {
  const out = { ...base(admin), 'POST /auth/web/refresh': fail(401, 'x') }
  it('asks for the code, says why it is wrong, and then opens the pages', async () => {
    let right = false
    const sent = serve({ ...out, 'POST /auth/web/login': step(), 'POST /auth/web/step/code': () => (right ? session() : fail(400, 'Wrong code. You can try 4 more times')) })
    open('/')
    await password()
    expect(await find('heading', 'Check your email')).toBeVisible()
    expect(screen.getByText('o•••@example.com')).toBeVisible()
    await userEvent.type(screen.getByLabelText('Code'), '123456')
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong code. You can try 4 more times')
    right = true
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await find('navigation', 'Main menu')).toBeVisible()
    expect(sent.find((s) => s.path === '/auth/web/step/code')!.body).toEqual({ ticket: 'ticket-1', code: '123456' })
  })
  it('the first login: types an address, then keeps the backup codes', async () => {
    const sent = serve({ ...out, 'POST /auth/web/login': step({ first: true, needs_email: true, may_change_email: true, email: null, backup: false }), 'POST /auth/step/email': step({ first: true, may_change_email: true, email: 'me@example.com', backup: false, wait_seconds: 60 }), 'POST /auth/web/step/code': session(admin, CODES) })
    open('/')
    await password()
    await userEvent.type(await screen.findByLabelText('Email address'), 'me@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Send the code' }))
    expect(await screen.findByText('me@example.com')).toBeVisible()
    expect(sent.find((s) => s.path === '/auth/step/email')!.body).toEqual({ ticket: 'ticket-1', email: 'me@example.com' })
    expect(screen.getByRole('button', { name: /^Send a new code in \d+ s$/ })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Use a backup code' })).toBeNull()
    await userEvent.type(screen.getByLabelText('Code'), '123456')
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
    expect(within(await find('list', 'Backup codes')).getAllByRole('listitem').map((x) => x.textContent)).toEqual(CODES)
    expect(screen.queryByRole('navigation', { name: 'Main menu' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'I saved them' }))
    expect(await find('navigation', 'Main menu')).toBeVisible()
    expect(screen.queryByText(CODES[0]!)).toBeNull()
  })
  it('a backup code helps when the email can’t be sent, and too many wrong codes start again', async () => {
    serve({ ...out, 'POST /auth/web/login': step({ problem: 'The email could not be sent' }), 'POST /auth/web/step/code': fail(410, 'Too many wrong codes. Please log in again') })
    open('/')
    await password()
    expect(await screen.findByRole('alert')).toHaveTextContent('The email could not be sent')
    await userEvent.click(screen.getByRole('button', { name: 'Use a backup code' }))
    await userEvent.type(screen.getByLabelText('Backup code'), 'abcd-2345')
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await find('heading', 'Log In')).toBeVisible()
    expect(screen.getByRole('alert')).toHaveTextContent('Too many wrong codes')
    expect(screen.getByLabelText(/^Password/)).toHaveValue('')
  })
  it('sends a new code', async () => {
    const sent = serve({ ...out, 'POST /auth/web/login': step(), 'POST /auth/step/resend': step({ wait_seconds: 60 }) })
    open('/')
    await password()
    await userEvent.click(await find('button', 'Send a new code'))
    expect(await screen.findByText('We sent a new code.')).toBeVisible()
    expect(sent.find((s) => s.path === '/auth/step/resend')!.body).toEqual({ ticket: 'ticket-1' })
  })
})

describe('where I am logged in', () => {
  it('a student logs out another device, and sees nothing about codes', async () => {
    const me = person('student')
    let left = [device(1, { current: true }), device(2, { name: 'App on Android', kind: 'app' })]
    const sent = serve({ ...base(me), 'GET /me/logins': () => logins(left), 'DELETE /me/logins/2': () => { left = left.slice(0, 1); return logins(left) }, 'GET /me/notification-settings': [] })
    open('/settings')
    expect(await find('heading', 'Where I am logged in')).toBeVisible()
    expect(screen.queryByRole('heading', { name: 'Safe login' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Log out Chrome on Windows' })).toBeNull() // this one
    await userEvent.click(screen.getByRole('button', { name: 'Log out App on Android' }))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Log out' }))
    await waitFor(() => expect(screen.queryByText('App on Android')).toBeNull())
    expect(sent.some((s) => s.method === 'DELETE' && s.path === '/me/logins/2')).toBe(true)
  })
  it('makes new backup codes with the password', async () => {
    const sent = serve({ ...base(admin), 'GET /me/logins': logins([device(1, { current: true, known_until: '2027-03-26T05:00:00' })], { email_step: true, email: admin.email, backup_left: 2 }), 'POST /me/backup-codes': { codes: CODES } })
    open('/settings')
    expect(await screen.findByText(/^2 codes left/)).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'New backup codes' }))
    await userEvent.type(screen.getByLabelText('Your password'), 'secret-1')
    await userEvent.click(screen.getByRole('button', { name: 'Make new codes' }))
    expect(within(await find('list', 'Backup codes')).getAllByRole('listitem')).toHaveLength(10)
    expect(sent.find((s) => s.path === '/me/backup-codes')!.body).toEqual({ password: 'secret-1' })
  })
  it('changes the email with a code from both addresses', async () => {
    const sent = serve({ ...base(admin), 'POST /me/email': step({ email: 'new@example.com' }), 'POST /me/email/confirm': { ...admin, email: 'new@example.com' } })
    open('/profile')
    await userEvent.click(await find('button', 'Edit phone'))
    expect(within(screen.getByRole('dialog')).queryByLabelText('Email')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    await userEvent.click(screen.getByRole('button', { name: 'Change email' }))
    await userEvent.type(screen.getByLabelText('New email address'), 'new@example.com')
    await userEvent.type(screen.getByLabelText('Your password'), 'secret-1')
    await userEvent.click(screen.getByRole('button', { name: 'Send the codes' }))
    await userEvent.type(await screen.findByLabelText('Code sent to new@example.com'), '111111')
    await userEvent.type(screen.getByLabelText('Code sent to your old address'), '222222')
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Change email' }))
    expect(await screen.findByText('new@example.com')).toBeVisible()
    expect(sent.find((s) => s.path === '/me/email/confirm')!.body).toEqual({ ticket: 'ticket-1', new_code: '111111', old_code: '222222' })
  })
  it('the founder clears the email step of somebody who lost everything', async () => {
    const p: PersonAccess = { id: 2, login_id: 'E-1002', full_name: 'Person 2', role: 'staff', job_title: 'HR', is_active: true, must_change_password: false, levels: ['hr'], rights: [], head: null, email_step: true, why_not_change: null, why_not_login: null }
    const sent = serve({ ...base(founder), 'GET /access': { people: [p, { ...p, id: 3, full_name: 'Person 3', levels: [], email_step: false }], levels: [], programs: [], answered_by: 'both', can_choose_answers: true }, 'POST /access/people/2/clear-email-step': p })
    open('/access?person=2')
    await userEvent.click(await find('button', 'Clear the email step'))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Clear it' }))
    await waitFor(() => expect(sent.some((s) => s.path === '/access/people/2/clear-email-step')).toBe(true))
    await userEvent.click(await find('button', /Person 3/))
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Clear the email step' })).toBeNull())
    expect(await find('button', 'New password')).toBeVisible()
  })
})
