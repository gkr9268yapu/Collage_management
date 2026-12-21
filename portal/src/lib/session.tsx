import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ApiError, api, refresh, setToken, whenSessionEnds, type Session } from './api'
import type { MeOut } from './types'

interface Auth {
  user: MeOut | null
  ready: boolean // we know whether this browser is logged in
  problem: string | null // the server could not be reached at the start
  ended: boolean // the login ended while using the portal
  login: (id: string, password: string) => Promise<void>
  logout: () => Promise<void>
  changePassword: (current: string, next: string) => Promise<void>
  setUser: (u: MeOut) => void
}

const AuthContext = createContext<Auth>(null!)
export const useAuth = () => useContext(AuthContext)
/** The logged-in user (only for pages behind the login). */
export const useMe = () => useContext(AuthContext).user!

export function AuthProvider({ children }: { children: ReactNode }) {
  const cache = useQueryClient()
  const [user, setUser] = useState<MeOut | null>(null)
  const [ready, setReady] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [ended, setEnded] = useState(false)

  const leave = useCallback(() => {
    setToken(null)
    setUser(null)
    cache.clear() // the next person at this computer must not see anything
  }, [cache])

  useEffect(() => {
    whenSessionEnds(() => {
      leave()
      setEnded(true)
    })
    refresh()
      .then((s) => setUser(s?.user ?? null))
      .catch((e: ApiError) => setProblem(e.message))
      .finally(() => setReady(true))
    // logged out in another tab: this tab too
    const channel = 'BroadcastChannel' in window ? new BroadcastChannel('portal') : null
    if (channel) channel.onmessage = () => leave()
    return () => channel?.close()
  }, [leave])

  const value = useMemo<Auth>(() => {
    const start = (s: Session) => {
      setToken(s.access_token)
      setEnded(false)
      setProblem(null)
      setUser(s.user)
    }
    return {
      user, ready, problem, ended, setUser,
      login: async (login_id, password) => {
        setToken(null)
        const s = await api<Session>('/auth/web/login', { json: { login_id, password, device_name: 'Browser' } })
        cache.clear()
        start(s)
      },
      logout: async () => {
        await api('/auth/web/logout', { method: 'POST' }) // if this fails the cookie still works: say so
        if ('BroadcastChannel' in window) {
          const c = new BroadcastChannel('portal')
          c.postMessage('logout')
          c.close()
        }
        leave()
      },
      changePassword: async (current_password, new_password) =>
        start(await api<Session>('/auth/web/password', { method: 'PUT', json: { current_password, new_password } })),
    }
  }, [user, ready, problem, ended, cache, leave])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
