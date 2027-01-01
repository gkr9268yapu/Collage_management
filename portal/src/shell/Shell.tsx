import { useEffect, useRef, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useBrand } from '../lib/brand'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, query, request, type ApiError } from '../lib/api'
import { keyOf, useGet, useOpened } from '../lib/data'
import { answersLeave, answersRequests, answersSalaries, everything, isAdmin, isHr, isTeacher, pagesOf, roleName, seesRecords } from '../lib/access'
import { useAuth, useMe } from '../lib/session'
import { setLook, useDark } from '../lib/theme'
import type { ChatOut, LeaveBoard, MeOut, NotificationsOut, SalaryApprovalMonth, SearchOut, UnreadOut } from '../lib/types'
import { useToast } from '../ui/feedback'
import { Icon, rem } from '../ui/icons'
import { Avatar, IconButton, useAway, useSettled } from '../ui/kit'
import { hitLink, KIND_NAME } from '../pages/shared/Search'
import { NotificationRows } from '../pages/shared/Notifications'
import { useNoticesChat } from '../pages/shared/Notices'
import { CHAT, menuItem, type Item } from './menu'

const STUDENT: Item[] = [
  { to: '/', icon: 'home', label: 'Home', on: /^\/$|^\/classes\/\d+$/ },
  { to: '/timetable', icon: 'week', label: 'Timetable' },
  { to: '/attendance', icon: 'check', label: 'Attendance', on: /\/attendance/ },
  { to: '/work', icon: 'doc', label: 'Work', on: /^\/work/ },
  { to: '/grades', icon: 'chart', label: 'Grades', on: /\/grades/ },
  { to: '/chats', icon: 'chat', label: 'Chats', on: CHAT },
  { to: '/history', icon: 'history', label: 'History' },
  { to: '/teachers', icon: 'users', label: 'Teachers' },
  { to: '/requests', icon: 'mail', label: 'Requests' },
]

export function Logo({ height = 34, light, paper }: { height?: number; light?: boolean; paper?: boolean }) {
  const b = useBrand()
  const dark = useDark() && !paper
  const src = light || dark ? (b.logo_light ?? (light ? null : b.logo)) : b.logo
  return src ? <img className={dark && !b.logo_light ? 'logo on-white' : 'logo'} src={src} alt={b.short_name} style={{ height: rem(height) }} /> : <b className="logo-text" style={{ fontSize: rem(height * 0.8) }}>{b.short_name}</b>
}

/** Which page this is for the bell; the other way round of linkOf in Notifications.tsx. A chat tells it by itself. */
function openedPage(path: string, search: string): [Parameters<typeof useOpened>[0], number?] {
  if (path === '/approvals' && new URLSearchParams(search).get('list') === 'leave') return ['leave_approvals']
  if (path === '/approvals' && new URLSearchParams(search).get('list') === 'salary') return [null] // that page says it itself
  if (path === '/leave' || path === '/my-leave' || path === '/class-control') return [path === '/leave' ? 'leave' : path === '/my-leave' ? 'my_leave' : 'class_control']
  if (path === '/requests' || path === '/approvals') return [path === '/requests' ? 'requests' : 'approvals']
  if (path === '/logins' || path === '/timetable') return [path === '/logins' ? 'logins' : 'timetable']
  const [, work, student, offering, part] = /^\/(?:work\/(\d+)|students\/(\d+)|classes\/(\d+)\/(grades|resources))$/.exec(path) ?? []
  if (work) return ['work', Number(work)]
  if (student) return ['student', Number(student)]
  return part ? [part as 'grades' | 'resources', Number(offering)] : [null]
}

/** The header on top of every page. Students: a narrow bar of icons (at the bottom on phones). Teachers and admins: the side menu. */
export function Shell() {
  const me = useMe()
  const { pathname, search } = useLocation()
  const [menu, setMenu] = useState(false)
  const main = useRef<HTMLElement>(null)
  const side = useRef<HTMLElement>(null)
  const works = me.role === 'student' || isTeacher(me) || isAdmin(me) // has classes
  const { data: chats } = useGet<ChatOut[]>(works ? '/announcements' : null, { every: 60_000 })
  const unread = (chats?.reduce((n, c) => n + c.unread, 0) ?? 0) + (useNoticesChat().data?.unread ?? 0)
  const student = me.role === 'student'
  const worksIn = (level: string) => me.levels.includes(level)
  // salaries are agreed to as a list, so each month that waits counts once
  const lists = useGet<SalaryApprovalMonth[]>(answersSalaries(me) ? '/salary-approvals' : null, { every: 60_000 }).data?.filter((m) => m.people.some((p) => p.may_agree)).length ?? 0
  const waiting: Record<string, number> = {
    '/requests': useWaiting('/admin/requests', isAdmin(me)), '/approvals': useWaiting('/approvals', answersRequests(me)) + useWaiting('/leave-approvals', answersLeave(me)) + lists,
    '/salary': useWaiting('/salaries/questions', isHr(me)),
    '/leave': useGet<LeaveBoard>(isHr(me) ? '/leave' : null, { every: 60_000 }).data?.check.length ?? 0,
    // only for who has to do it: the founder sees these pages without a number
    '/inquiries': useWaiting('/inquiries', worksIn('inquiry')), '/applications': useWaiting('/applications', worksIn('admission')),
    '/new-students': useWaiting('/new-students', isAdmin(me)), '/logins': useWaiting('/student-logins', worksIn('enrollment')),
  }
  useFreshMe()
  const [page, id] = openedPage(pathname, search)
  useOpened(page, id ? [id] : undefined)

  useEffect(() => {
    setMenu(false)
    window.scrollTo(0, 0)
  }, [pathname])

  // the menu of a phone: the keyboard goes into it, and Escape closes it and goes back to the button
  useEffect(() => {
    if (!menu) return
    const button = document.activeElement as HTMLElement | null
    side.current?.querySelector('a')?.focus()
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { setMenu(false); button?.focus() } }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  }, [menu])

  const links = (student ? STUDENT : pagesOf(me).map((x) => menuItem(x, isAdmin(me), seesRecords(me)))).map((m) => {
    const on = m.on ? m.on.test(pathname) : pathname.startsWith(m.to)
    return (
      <Link key={m.to} to={m.to} className={on ? 'on' : ''} aria-current={on ? 'page' : undefined}>
        <Icon name={m.icon} size={student ? 23 : 21} />
        <span>{m.label}</span>
        {m.on === CHAT && unread > 0 && <b className="count" aria-label={`${unread} new`}>{unread}</b>}
        {!!waiting[m.to] && <b className="count" aria-label={`${waiting[m.to]} waiting`}>{waiting[m.to]}</b>}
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
          {links}
          {settings}
        </nav>
      ) : (
        <>
          <nav ref={side} className={menu ? 'side open' : 'side'} aria-label="Main menu">
            <div className="side-links">{links}</div>
            <div className="side-links end">{settings}</div>
          </nav>
          {menu && <div className="shade" onClick={() => setMenu(false)} />}
        </>
      )}
      <div className="top">
        {!student && <IconButton icon="menu" label="Menu" className="menu-btn" aria-expanded={menu} onClick={() => setMenu(true)} />}
        <Link to="/" className="brand">
          <Logo />
          <span>Portal</span>
        </Link>
        {works ? <TopSearch /> : <div className="find" />}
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

/** How many wait for an answer or a next step: the number in the menu. */
function useWaiting(list: string, mine: boolean): number {
  const path = `${list}?limit=1`
  const { data } = useQuery({ queryKey: keyOf(path), queryFn: async ({ signal }) => Number((await request(path, { signal })).headers.get('X-Total-Count')), enabled: mine, refetchInterval: 60_000 })
  return data ?? 0
}

/** The founder can change what I may do at any moment: then the menu changes too, without a new login. */
function useFreshMe() {
  const { setUser } = useAuth()
  const { data } = useGet<MeOut>('/me', { every: 60_000 })
  useEffect(() => {
    if (data) setUser(data)
  }, [data, setUser])
}

const searchHint = (me: MeOut) => me.role === 'student' ? 'Search subjects and work' : isAdmin(me) ? 'Search students, teachers, subjects' : me.role === 'staff' ? 'Search students' : 'Search students, subjects, assignments'

function TopSearch() {
  const me = useMe()
  const go = useNavigate()
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const settled = useSettled(text.trim())
  const { data } = useGet<SearchOut>(open && settled.length > 1 ? `/search${query({ q: settled, everything: everything(me) })}` : null, { keep: true })
  const ref = useAway(open, () => setOpen(false))
  const leave = () => {
    setOpen(false)
    setText('')
  }
  return (
    <div className="find" ref={ref}>
      <form role="search" onSubmit={(e) => { e.preventDefault(); if (text.trim().length > 1) { go(`/search${query({ q: text.trim() })}`); leave() } }}>
        <Icon name="search" />
        <input type="search" aria-label={searchHint(me)} placeholder={searchHint(me)} value={text}
          onFocus={() => setOpen(true)} onChange={(e) => { setText(e.target.value); setOpen(true) }} />
      </form>
      {open && settled.length > 1 && data && (
        <div className="pop hits">
          {data.hits.length === 0 && <p className="mute pad">Nothing found for “{data.query}”.</p>}
          {data.hits.slice(0, 8).map((h) => (
            <Link key={h.kind + h.id} to={hitLink(h)} onClick={leave}>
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
        <span><b>{me.full_name}</b><small>{roleName(me)}</small></span>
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
