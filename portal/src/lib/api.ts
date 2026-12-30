/** Every request to the server goes through here.
 *
 * The short access token lives only in this file's memory. The long login is in a cookie that page code
 * can't read; when the access token runs out, /auth/web/refresh gives a new one. */
import type { MeOut } from './types'

const BASE = '/api/v1'

export interface Session {
  access_token: string
  expires_in: number
  user: MeOut
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public details: string[] = [],
  ) {
    super(message)
  }
}

let token: string | null = null
let refreshing: Promise<Session | null> | null = null
let onEnded: () => void = () => {}

export const setToken = (t: string | null) => {
  token = t
}
/** What to do when the login has ended (logged out elsewhere, password reset, 30 days over). */
export const whenSessionEnds = (f: () => void) => {
  onEnded = f
}

interface Options {
  method?: string
  json?: unknown
  form?: FormData
  signal?: AbortSignal
}

async function send(path: string, { method, json, form, signal }: Options): Promise<Response> {
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = `Bearer ${token}`
  if (json !== undefined) headers['Content-Type'] = 'application/json'
  try {
    return await fetch(BASE + path, {
      method: method ?? (json !== undefined || form ? 'POST' : 'GET'),
      headers,
      body: form ?? (json !== undefined ? JSON.stringify(json) : undefined),
      signal,
      credentials: 'same-origin',
    })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError('Can’t reach the college server. Check your internet connection and try again.', 0)
  }
}

/** Only one refresh at a time, however many requests are waiting for it. */
export function refresh(): Promise<Session | null> {
  refreshing ??= (async () => {
    try {
      const r = await send('/auth/web/refresh', { method: 'POST' })
      if (r.status === 401) return null
      if (!r.ok) throw await problem(r)
      const session = (await r.json()) as Session
      token = session.access_token
      return session
    } finally {
      refreshing = null
    }
  })()
  return refreshing
}

const FIELD_PREFIX = /^(Value error, )/

/** FastAPI puts the reason in "detail": a text, a list of field problems, or a message with import rows. */
export async function problem(r: Response): Promise<ApiError> {
  let detail: unknown
  try {
    detail = (await r.json()).detail
  } catch {
    /* not JSON */
  }
  if (typeof detail === 'string') return new ApiError(detail, r.status)
  if (Array.isArray(detail) && detail.length) {
    const lines = detail.map((d: { loc?: (string | number)[]; msg?: string }) => {
      const field = d.loc?.filter((x) => x !== 'body').join(' ').replaceAll('_', ' ')
      const text = (d.msg ?? '').replace(FIELD_PREFIX, '')
      return field ? `${field[0].toUpperCase()}${field.slice(1)}: ${text}` : text
    })
    return new ApiError(lines[0], r.status, lines)
  }
  if (detail && typeof detail === 'object') {
    const d = detail as { message?: string; errors?: { line?: number; error?: string }[]; warnings?: string[] }
    const rows = (d.errors ?? []).map((e) => (e.line ? `Row ${e.line}: ${e.error}` : String(e.error)))
    return new ApiError(d.message ?? 'Something went wrong.', r.status, d.warnings ?? rows)
  }
  if (r.status === 413) return new ApiError('This file is too big.', 413)
  return new ApiError(`Something went wrong (${r.status}). Please try again.`, r.status)
}

export async function request(path: string, options: Options = {}): Promise<Response> {
  let r = await send(path, options)
  if (r.status === 401 && token) {
    const session = await refresh()
    if (!session) {
      token = null
      onEnded()
      throw new ApiError('Your login has ended. Please log in again.', 401)
    }
    r = await send(path, options)
  }
  if (!r.ok) throw await problem(r)
  return r
}

export async function api<T = void>(path: string, options: Options = {}): Promise<T> {
  const r = await request(path, options)
  return (r.status === 204 ? undefined : await r.json()) as T
}

export async function blob(path: string): Promise<{ blob: Blob; name: string; pages: number }> {
  const r = await request(path)
  const header = r.headers.get('content-disposition') ?? ''
  const utf = /filename\*=utf-8''([^;]+)/i.exec(header)?.[1]
  const name = utf ? decodeURIComponent(utf) : (/filename="?([^";]+)/i.exec(header)?.[1] ?? 'file')
  return { blob: await r.blob(), name, pages: Number(r.headers.get('x-pages')) }
}

export function saveBlob(data: Blob, name: string) {
  const url = URL.createObjectURL(data)
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

/** Downloads a file that needs the login (a plain link could not send it). */
export async function download(path: string) {
  const { blob: data, name } = await blob(path)
  saveBlob(data, name)
}

/** {a: 1, b: null} -> "?a=1" */
export function query(values: Record<string, string | number | boolean | null | undefined>): string {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(values)) if (v !== null && v !== undefined && v !== '') q.set(k, String(v))
  const s = q.toString()
  return s ? `?${s}` : ''
}

export function formOf(values: Record<string, string | File | File[] | null | undefined>): FormData {
  const f = new FormData()
  for (const [k, v] of Object.entries(values)) {
    if (v === null || v === undefined) continue
    if (Array.isArray(v)) v.forEach((x) => f.append(k, x))
    else f.append(k, v)
  }
  return f
}
