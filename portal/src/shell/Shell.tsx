import { useEffect, useRef, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { useBrand } from '../lib/brand'
import { api, query, type ApiError } from '../lib/api'
import { keyOf, useGet } from '../lib/data'
import { useAuth, useMe } from '../lib/session'
import { setLook, useDark } from '../lib/theme'
import type { ChatOut, NotificationsOut, SearchOut, UnreadOut } from '../lib/types'
import { useToast } from '../ui/feedback'
import { Icon, type IconName } from '../ui/icons'
import { Avatar, IconButton, useSettled } from '../ui/kit'
import { hitLink, KIND_NAME } from '../pages/shared/Search'
import { NotificationRows } from '../pages/shared/Notifications'

type Item = { to: string; icon: IconName; label: string; on?: RegExp }
const CHAT = /\/chat/
export const MENUS: Record<string, Item[]> = {
  student: [
    { to: '/', icon: 'home', label: 'Home', on: /^\/$|^\/classes\/\d+$/ },
    { to: '/attendance', icon: 'check', label: 'Attendance', on: /\/attendance/ },
    { to: '/work', icon: 'doc', label: 'Work', on: /^\/work/ },
    { to: '/grades', icon: 'chart', label: 'Grades', on: /\/grades/ },
    { to: '/chats', icon: 'chat', label: 'Chats', on: CHAT },
    { to: '/history', icon: 'history', label: 'History' },
    { to: '/teachers', icon: 'users', label: 'Teachers' },
  ],
  teacher: [
    { to: '/', icon: 'home', label: 'Home', on: /^\/$/ },
    { to: '/attendance', icon: 'check', label: 'Attendance', on: /\/attendance/ },
    { to: '/work', icon: 'doc', label: 'Assignments', on: /\/work/ },
    { to: '/courses', icon: 'book', label: 'Courses', on: /^\/courses|^\/classes\/\d+$|^\/students/ },
    { to: '/grades', icon: 'chart', label: 'Gradebook', on: /\/grades/ },
    { to: '/chats', icon: 'chat', label: 'Announcements', on: CHAT },
  ],
  admin: [
    { to: '/', icon: 'home', label: 'Home', on: /^\/$/ },
    { to: '/students', icon: 'cap', label: 'Students' },
    { to: '/teachers', icon: 'users', label: 'Teachers' },
    { to: '/courses', icon: 'book', label: 'Courses', on: /^\/courses|^\/classes\/\d+$/ },
    { to: '/attendance', icon: 'check', label: 'Attendance', on: /\/attendance/ },
    { to: '/work', icon: 'doc', label: 'Assignments', on: /\/work/ },
    { to: '/grades', icon: 'chart', label: 'Grades', on: /\/grades/ },
    { to: '/chats', icon: 'chat', label: 'Announcements', on: CHAT },
  ],
}
export const ROLE: Record<string, string> = { student: 'Student', teacher: 'Teacher', admin: 'Admin' }

export function Logo({ height = 34, light, paper }: { height?: number; light?: boolean; paper?: boolean }) {
  const b = useBrand()
  const dark = useDark() && !paper
  const src = light || dark ? (b.logo_light ?? (light ? null : b.logo)) : b.logo
  return src ? <img className={dark && !b.logo_light ? 'logo on-white' : 'logo'} src={src} alt={b.short_name} style={{ height }} /> : <b className="logo-text" style={{ fontSize: height * 0.8 }}>{b.short_name}</b>
}

/** Students: a narrow bar of icons (at the bottom on phones). Teachers and admins: the side menu. */
export function Shell() {
  const me = useMe()
  const { pathname } = useLocation()
  const [menu, setMenu] = useState(false)
  const main = useRef<HTMLElement>(null)
  const { data: chats } = useGet<ChatOut[]>('/announcements', { every: 60_000 })
  const unread = chats?.reduce((n, c) => n + c.unread, 0) ?? 0
  const student = me.role === 'student'

  useEffect(() => {
    setMenu(false)
    window.scrollTo(0, 0)
  }, [pathname])

  const links = MENUS[me.role]!.map((m) => {
    const on = m.on ? m.on.test(pathname) : pathname.startsWith(m.to)
    return (
      <Link key={m.to} to={m.to} className={on ? 'on' : ''} aria-current={on ? 'page' : undefined}>
        <Icon name={m.icon} size={student ? 23 : 21} />
        <span>{m.label}</span>
        {m.on === CHAT && unread > 0 && <b className="count" aria-label={`${unread} new`}>{unread}</b>}
      </Link>
    )
  })

  const inSettings = pathname.startsWith('/settings')
  const settings = (
    <Link to="/settings" className={inSettings ? 'corner on' : 'corner'} aria-current={inSettings ? 'page' : undefined}>
      <Icon name="gear" size={student ? 23 : 21} /><span>Settings</span>
    </Link>
  )

  return (
    <div className={student ? 'shell student' : 'shell'}>
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); main.current?.focus() }}>Skip to the page</a>
      {student ? (
        <nav className="rail" aria-label="Main menu">
          <Link to="/" className="rail-logo"><Logo height={27} /></Link>
          {links}
          {settings}
        </nav>
      ) : (
        <>
          <nav className={menu ? 'side open' : 'side'} aria-label="Main menu">
            <div className="side-links">{links}</div>
            <div className="side-links end">{settings}</div>
          </nav>
          {menu && <div className="shade" onClick={() => setMenu(false)} />}
        </>
      )}
      <div className="top">
        {!student && <IconButton icon="menu" label="Menu" className="menu-btn" onClick={() => setMenu(true)} />}
        <Link to="/" className="brand">
          <Logo />
          {!student && <span>Portal</span>}
        </Link>
        <TopSearch />
        <LookButton />
        <Bell />
        <Account />
      </div>
      <main id="main" ref={main} tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  )
}

/** Closes a small window of the top bar with Escape or a click outside. */
function useAway(open: boolean, close: () => void) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const click = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && close()
    const key = (e: KeyboardEvent) => e.key === 'Escape' && close()
    document.addEventListener('mousedown', click)
    document.addEventListener('keydown', key)
    return () => {
      document.removeEventListener('mousedown', click)
      document.removeEventListener('keydown', key)
    }
  })
  return ref
}

const SEARCH_HINT: Record<string, string> = {
  student: 'Search subjects and work',
  teacher: 'Search students, subjects, assignments',
  admin: 'Search students, teachers, subjects',
}

function TopSearch() {
  const me = useMe()
  const go = useNavigate()
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const settled = useSettled(text.trim())
  const { data } = useGet<SearchOut>(open && settled.length > 1 ? `/search${query({ q: settled })}` : null, { keep: true })
  const ref = useAway(open, () => setOpen(false))
  const leave = () => {
    setOpen(false)
    setText('')
  }
  return (
    <div className="find" ref={ref}>
      <form role="search" onSubmit={(e) => { e.preventDefault(); if (text.trim().length > 1) { go(`/search${query({ q: text.trim() })}`); leave() } }}>
        <Icon name="search" />
        <input type="search" aria-label={SEARCH_HINT[me.role]} placeholder={SEARCH_HINT[me.role]} value={text}
          onFocus={() => setOpen(true)} onChange={(e) => { setText(e.target.value); setOpen(true) }} />
      </form>
      {open && settled.length > 1 && data && (
        <div className="pop hits">
          {data.hits.length === 0 && <p className="mute pad">Nothing found for “{data.query}”.</p>}
          {data.hits.slice(0, 8).map((h) => (
            <Link key={h.kind + h.id} to={hitLink(h, me.role)} onClick={leave}>
              <div><b>{h.title}</b><small>{h.subtitle}</small></div>
              <small>{KIND_NAME[h.kind]}</small>
            </Link>
          ))}
          {data.hits.length > 8 && <Link to={`/search${query({ q: settled })}`} onClick={leave}><b className="link">See all {data.hits.length}</b></Link>}
        </div>
      )}
    </div>
  )
}

/** Sun or moon, next to the bell: one click changes between light and dark. */
function LookButton() {
  const dark = useDark()
  return <IconButton icon={dark ? 'sun' : 'moon'} className="look-btn" label={dark ? 'Switch to light mode' : 'Switch to dark mode'} onClick={() => setLook(dark ? 'light' : 'dark')} />
}

function Bell() {
  const [open, setOpen] = useState(false)
  const cache = useQueryClient()
  const { data } = useGet<UnreadOut>('/me/notifications/unread', { every: 30_000 })
  const list = useGet<NotificationsOut>(open ? '/me/notifications?limit=8' : null)
  const ref = useAway(open, () => setOpen(false))
  const n = data?.unread ?? 0

  // like the app: opening the bell takes the red number away (the new ones stay highlighted this time)
  useEffect(() => {
    if (!open || !list.isSuccess || n === 0) return
    void api('/me/notifications/read-all', { method: 'POST' })
      .then(() => cache.setQueryData(keyOf('/me/notifications/unread'), { unread: 0 }))
      .catch(() => {})
  }, [open, list.isSuccess, n, cache])

  return (
    <div className="bell" ref={ref}>
      <IconButton icon="bell" label={n ? `Notifications, ${n} new` : 'Notifications'} aria-expanded={open}
        onClick={() => { if (!open) cache.removeQueries({ queryKey: keyOf('/me/notifications?limit=8') }); setOpen(!open) }} />
      {n > 0 && <b className="count">{n > 99 ? '99+' : n}</b>}
      {open && (
        <div className="pop notes">
          <div className="pop-head"><b>Notifications</b><Link to="/notifications" onClick={() => setOpen(false)}>See all</Link></div>
          {list.data ? <NotificationRows items={list.data.items} onOpen={() => setOpen(false)} /> : <p className="mute pad">{list.error?.message ?? 'Loading…'}</p>}
        </div>
      )}
    </div>
  )
}

function Account() {
  const me = useMe()
  const { logout } = useAuth()
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const ref = useAway(open, () => setOpen(false))
  return (
    <div className="account" ref={ref}>
      <button type="button" className="who" aria-expanded={open} aria-label={`${me.full_name}, my account`} onClick={() => setOpen(!open)}>
        <Avatar person={me} size={40} />
        <span><b>{me.full_name}</b><small>{ROLE[me.role]}</small></span>
        <Icon name="down" size={18} />
      </button>
      {open && (
        <div className="pop menu" onClick={() => setOpen(false)}>
          <Link to="/profile"><Icon name="user" />My profile</Link>
          <Link to="/profile/password"><Icon name="lock" />Change password</Link>
          <Link to="/settings"><Icon name="gear" />Settings</Link>
          <button type="button" onClick={() => logout().catch((e: ApiError) => toast(e.message, 'bad'))}><Icon name="logout" />Log out</button>
        </div>
      )}
    </div>
  )
}
