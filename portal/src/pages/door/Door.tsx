/** The screen at the door (Stage 17): the QR code that changes every 2 seconds. Nobody is logged in here. The link of HR
 * works once and gives this browser a key of its own; the key can only ask for the code. */
import { useEffect, useRef, useState } from 'react'
import { ApiError, problem } from '../../lib/api'
import type { DoorCodeOut, DoorKeyOut } from '../../lib/types'
import { Icon } from '../../ui/icons'
import { Qr } from '../../ui/Qr'

const KEY = 'door-key'
const WAIT = 2000
const STALE = 7000 // an older code is refused, so it is not shown any more

async function ask<T>(path: string, init: RequestInit): Promise<T> {
  let r: Response
  try {
    r = await fetch(`/api/v1${path}`, { ...init, cache: 'no-store', credentials: 'omit' })
  } catch {
    throw new ApiError('No connection to the college server', 0)
  }
  if (!r.ok) throw await problem(r)
  return (await r.json()) as T
}

let opening: Promise<DoorKeyOut> | null = null // the link works once, so it is sent once
async function keyOfThisScreen(): Promise<string | null> {
  const link = location.hash.slice(1)
  if (link) {
    opening ??= ask<DoorKeyOut>('/door/open', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ link }) })
    try {
      localStorage.setItem(KEY, (await opening).key)
    } catch (e) {
      const old = localStorage.getItem(KEY)
      if (!(e instanceof ApiError) || e.status !== 404 || !old) { opening = null; throw e } // the same tablet opened its old link again: it has a key
    }
    opening = null
    history.replaceState(null, '', location.pathname)
  }
  return localStorage.getItem(KEY)
}

export function DoorPage() {
  const [code, setCode] = useState<DoorCodeOut | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const seen = useRef(0)
  useEffect(() => {
    let on = true, timer = 0
    const next = async () => {
      let wait = WAIT
      try {
        const key = await keyOfThisScreen()
        if (!key) throw new ApiError('Open the link that HR made for this screen', 401)
        const c = await ask<DoorCodeOut>('/door/code', { headers: { 'X-Door-Key': key } })
        if (!on) return
        seen.current = Date.now()
        wait = c.next_in + 40
        setCode(c); setError(null)
      } catch (e) {
        if (!on) return
        const known = e instanceof ApiError ? e : new ApiError('Something went wrong', 0)
        const over = known.status >= 400 && known.status < 500
        if (over) wait = 10_000 // switched off, or a newer link: HR can switch it on again
        if (over || Date.now() - seen.current > STALE) { setCode(null); setError(known) }
      }
      timer = window.setTimeout(() => void next(), wait)
    }
    void next()
    return () => { on = false; clearTimeout(timer) }
  }, [])
  useAwake()
  const at = code && new Date(code.now)
  return (
    <main className="door-screen">
      {code && at ? (
        <>
          <header><p>{code.college}</p><h1>{code.now.slice(11, 16)}</h1><p>{new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long' }).format(at)}</p></header>
          <Qr text={code.code} label="QR code for arriving and leaving" />
          <footer><b>Scan when you arrive and when you leave</b><p>Open the app of the college, then Scan. {code.name}</p></footer>
        </>
      ) : error ? (
        <div className="door-problem" role="alert"><Icon name="info" size={44} /><h1>No code</h1><p>{error.message}.</p>{error.status === 0 && <p>It tries again by itself.</p>}</div>
      ) : <span className="spin" />}
      <button type="button" className="door-full" onClick={() => void document.documentElement.requestFullscreen?.().catch(() => {})}>Full screen</button>
    </main>
  )
}

/** The tablet does not go dark. Browsers allow this only on a secure address (https), else the tablet's own setting is needed. */
function useAwake() {
  useEffect(() => {
    const stay = () => { if (document.visibilityState === 'visible') void navigator.wakeLock?.request('screen').catch(() => {}) }
    stay()
    document.addEventListener('visibilitychange', stay)
    return () => document.removeEventListener('visibilitychange', stay)
  }, [])
}
