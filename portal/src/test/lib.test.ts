import { describe, expect, it, vi } from 'vitest'
import { api, ApiError, blob, query, setToken, whenSessionEnds } from '../lib/api'
import { contrastWithWhite, readable } from '../lib/brand'
import { ago, whenIn, fromInput, initials, lateDays, marksText, num, toInput, when } from '../lib/format'
import { weekOf } from '../lib/sessions'
import { excel, zip } from '../lib/xlsx'
import { fail, RESULT, serve } from './server'

describe('talking to the server', () => {
  it('gets a new token once when it ran out, however many requests wait, and repeats them', async () => {
    setToken('old')
    const old = (s: { auth: string | null }) => (s.auth === 'Bearer new' ? { ok: true } : fail(401, 'expired'))
    const sent = serve({ 'GET /a': old, 'GET /b': old, 'POST /auth/web/refresh': { access_token: 'new' } })
    expect(await Promise.all([api('/a'), api('/b')])).toEqual([{ ok: true }, { ok: true }])
    expect(sent.filter((s) => s.path === '/auth/web/refresh')).toHaveLength(1)
  })
  it('says when the login has ended', async () => {
    setToken('old')
    const ended = vi.fn()
    whenSessionEnds(ended)
    serve({ 'GET /a': fail(401, 'x'), 'POST /auth/web/refresh': fail(401, 'x') })
    await expect(api('/a')).rejects.toThrow('log in again')
    expect(ended).toHaveBeenCalledOnce()
  })
  it('explains errors in plain words', async () => {
    const reason = async (status: number, detail: unknown) => {
      serve({ 'GET /a': fail(status, detail) })
      return (await api('/a').catch((e) => e)) as ApiError
    }
    expect((await reason(409, 'Already there')).message).toBe('Already there')
    expect((await reason(422, [{ loc: ['body', 'full_name'], msg: 'Value error, too short' }])).message).toBe('Full name: too short')
    const rows = await reason(422, { message: 'Nothing imported', errors: [{ line: 3, error: 'No program ABC' }] })
    expect([rows.message, rows.details]).toEqual(['Nothing imported', ['Row 3: No program ABC']])
    vi.stubGlobal('fetch', async () => { throw new TypeError('network') })
    await expect(api('/a')).rejects.toThrow('Can’t reach the college server')
  })
  it('reads the file name of a download', async () => {
    vi.stubGlobal('fetch', async () => new Response('x', { headers: { 'content-disposition': "attachment; filename=\"a.pdf\"; filename*=utf-8''r%C3%A9sum%C3%A9.pdf" } }))
    expect((await blob('/files/1')).name).toBe('résumé.pdf')
  })
  it('leaves empty filters out', () => expect(query({ a: 1, b: '', c: null, d: 'x y' })).toBe('?a=1&d=x+y'))
})

describe('words and numbers', () => {
  const now = new Date(2026, 11, 21, 12, 0)
  const at = (d: number, h: number, m = 0) => new Date(2026, 11, d, h, m).toISOString()
  it('dates', () => {
    expect(when(at(21, 23, 59), now)).toBe('Today, 11:59 pm')
    expect(when(at(22, 17), now)).toBe('Tomorrow, 5:00 pm')
    expect(whenIn(at(22, 17), now)).toBe('tomorrow, 5:00 pm')
    expect(when(at(27, 9), now)).toBe('Sun 27 Dec, 9:00 am')
    expect(ago(at(21, 11, 45), now)).toBe('15 min ago')
    expect(fromInput(toInput('2026-12-21T18:14:00'))).toBe('2026-12-21T18:14:00.000Z') // server time has no zone: it is UTC
  })
  it('marks', () => {
    expect([num(9), num(8.456), num(null)]).toEqual(['9', '8.46', '–'])
    expect(marksText({ ...RESULT, marks: 10, penalty_percent: 20, final_marks: 8 }, 10)).toBe('8 / 10 (10 minus 20% for being late)')
    expect(lateDays('2026-12-20T00:00:00', '2026-12-21T01:00:00')).toBe(2)
    expect(initials('asha kumari rai')).toBe('AK')
  })
  it('weeks of a session', () => {
    const s = { start_date: '2026-11-09', end_date: '2027-01-01', weeks: 8 }
    expect([weekOf(s, new Date(2026, 10, 8)), weekOf(s, new Date(2026, 10, 9)), weekOf(s, now), weekOf(s, new Date(2027, 0, 3))]).toEqual([null, 1, 7, null])
  })
})

it('keeps white text readable on any college colour', () => {
  expect(readable('#1F3B6F')).toBe('#1F3B6F')
  for (const c of ['#ffd500', '#6ec6ff', '#ffffff', 'red']) expect(contrastWithWhite(readable(c))).toBeGreaterThanOrEqual(4.5)
})

it('makes a real Excel file with the names and passwords', async () => {
  const bytes = await new Promise<ArrayBuffer>((ok) => {
    const r = new FileReader()
    r.onload = () => ok(r.result as ArrayBuffer)
    r.readAsArrayBuffer(excel([['Name'], ['A & <B>']], [20]))
  })
  const text = new TextDecoder().decode(bytes)
  expect(text.startsWith('PK')).toBe(true)
  expect(text).toContain('A &amp; &lt;B&gt;')
  const wide = await new Promise<ArrayBuffer>((ok) => {
    const r = new FileReader()
    r.onload = () => ok(r.result as ArrayBuffer)
    r.readAsArrayBuffer(excel([Array.from({ length: 53 }, (_, i) => `c${i}`)], []))
  })
  expect(new TextDecoder().decode(wide)).toMatch(/r="Z1".*r="AA1".*r="AZ1".*r="BA1"/)
  const one = zip({ 'a.txt': '123456789' })
  expect(new DataView(one.buffer).getUint32(14, true)).toBe(0xcbf43926) // the known checksum of "123456789"
})
