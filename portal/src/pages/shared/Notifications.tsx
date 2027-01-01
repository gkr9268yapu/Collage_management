import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { api, type ApiError } from '../../lib/api'
import { keyOf, useGet, useSave } from '../../lib/data'
import { ago } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { NotificationOut, NotificationSettingsOut, NotificationsOut } from '../../lib/types'
import { Icon, type IconName } from '../../ui/icons'
import { Button, Check, Empty, Load, PageHead } from '../../ui/kit'

function linkOf(d: Record<string, string>): string {
  if (d.type === 'chat') return `/classes/${d.offering_id}/chat`
  if (d.type === 'grades') return `/classes/${d.offering_id}/grades`
  if (d.type === 'resource') return `/classes/${d.offering_id}/resources`
  if (d.type === 'notice' || d.type === 'class_notice') return '/notices'
  if (d.type === 'question' || d.type === 'answer') return `/classes/${d.offering_id}/resources?questions=${d.resource_id}`
  if (d.type === 'request') return `/requests?open=${d.request_id}`
  if (d.type === 'approval') return `/approvals?open=${d.request_id}`
  if (d.type === 'break_ends') return `/students/${d.student_id}`
  if (d.type === 'my_request') return '/requests'
  if (d.type === 'class_change') return `/timetable?day=${d.day}`
  if (d.type === 'new_login') return '/logins'
  if (d.type === 'leave_check') return `/leave?open=${d.leave_id}`
  if (d.type === 'leave_approval') return `/approvals?list=leave&open=${d.leave_id}`
  if (d.type === 'my_leave') return '/my-leave'
  if (d.type === 'leave_classes') return '/class-control'
  if (d.type === 'scan_reminder' || d.type === 'my_times') return `/my-times${d.day ? `?month=${d.day.slice(0, 7)}-01` : ''}`
  if (d.type === 'time_request' || d.type === 'scan_missing') return '/missing'
  if (d.type === 'class_taught') return `/classes/${d.offering_id}/attendance?date=${d.day}`
  if (d.type === 'salary_approval') return '/approvals?list=salary'
  if (d.type === 'salary_hr') return `/salary?month=${d.month}`
  if (d.type === 'salary_question') return '/salary?show=questions'
  if (d.type === 'my_salary') return '/my-salary'
  if (d.type === 'teacher_left') return `/employees/${d.employee_id}`
  return d.assignment_id ? `/work/${d.assignment_id}` : '/'
}
const ICON: Record<string, IconName> = { messages: 'chat', notices: 'chat', work: 'doc', grades: 'chart', submitted: 'up', requests: 'mail', classes: 'week' }

export function NotificationRows({ items, onOpen }: { items: NotificationOut[]; onOpen?: () => void }) {
  if (!items.length) return <Empty>No notifications. New messages, work and marks will show here.</Empty>
  return (
    <ul className="notices">
      {items.map((n) => (
        <li key={n.id}>
          <Link to={linkOf(n.data)} className={n.read ? '' : 'new'} onClick={onOpen}>
            <Icon name={ICON[n.kind] ?? 'bell'} />
            <div><b>{n.title}</b><p>{n.body}</p></div>
            <small>{ago(n.created_at)}</small>
          </Link>
        </li>
      ))}
    </ul>
  )
}

export function NotificationsPage() {
  const cache = useQueryClient()
  const q = useInfiniteQuery<NotificationsOut, ApiError, { pages: NotificationsOut[] }, readonly unknown[], number | null>({
    queryKey: ['notification-pages'],
    queryFn: ({ pageParam }) => api<NotificationsOut>(`/me/notifications?limit=30${pageParam ? `&before_id=${pageParam}` : ''}`),
    initialPageParam: null,
    getNextPageParam: (last) => (last.more ? last.items.at(-1)!.id : undefined),
    staleTime: 0,
  })
  useEffect(() => {
    if (!q.isSuccess) return
    void api('/me/notifications/read-all', { method: 'POST' })
      .then(() => cache.setQueryData(keyOf('/me/notifications/unread'), { unread: 0 }))
      .catch(() => {})
  }, [q.isSuccess, cache])
  return (
    <>
      <PageHead title="Notifications" sub="The last 30 days" />
      <div className="narrow-page">
        {q.data ? <NotificationRows items={q.data.pages.flatMap((p) => p.items)} /> : <p className="mute">{q.error?.message ?? 'Loading…'}</p>}
        {q.hasNextPage && <Button busy={q.isFetchingNextPage} onClick={() => q.fetchNextPage()}>Show older</Button>}
      </div>
    </>
  )
}

const SWITCHES = {
  messages: ['Class messages', 'Messages, files, photos and polls in your classes, and notices of your teachers. Notices of the college always pop up'],
  work: ['New work and reminders', 'New assignments, DQs and resources, questions and answers, and reminders'],
  grades: ['Grades', 'When your work is marked and when your grades are published'],
} as const

/** The same switches as in the app: which pop-ups the phone shows. */
export function PhoneNotices() {
  const me = useMe()
  const q = useGet<NotificationSettingsOut>('/me/notification-settings')
  const save = useSave((v: Partial<NotificationSettingsOut>) => api('/me/notification-settings', { method: 'PUT', json: v }), {
    again: ['/me/notification-settings'], done: 'Saved',
  })
  const keys = (Object.keys(SWITCHES) as (keyof typeof SWITCHES)[]).filter((k) => me.role === 'student' || k === 'messages')
  return (
    <section className="block">
      <h2>Phone pop-ups</h2>
      <p className="mute">Which notifications pop up on your phone. The bell always shows everything.</p>
      <Load q={q} lines={2}>
        {(s) => (
          <div className="switches">
            {keys.map((k) => (
              <Check key={k} checked={s[k]} disabled={save.isPending} onChange={(e) => save.mutate({ [k]: e.target.checked })}
                label={<><b>{SWITCHES[k][0]}</b><small>{SWITCHES[k][1]}</small></>} />
            ))}
          </div>
        )}
      </Load>
    </section>
  )
}
