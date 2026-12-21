import { useQueries } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api, query, type ApiError } from '../../lib/api'
import { keyOf, useGet } from '../../lib/data'
import { ago, isToday, many, marksText, when, whenIn } from '../../lib/format'
import { SessionPicker, useSessions, weekOf } from '../../lib/sessions'
import type { AssignmentOut, ChatOut, DueSoonOut, MyClassAttendance, OfferingOut } from '../../lib/types'
import { Icon } from '../../ui/icons'
import { Empty, LinkButton, Load, PageHead } from '../../ui/kit'
import { AttendanceBar } from '../shared/parts'
import { SubjectArt, subjectColor, subjectOrder } from './subject'

/** Work I can still hand in, the soonest first. */
export const toDo = (list: AssignmentOut[]) =>
  list.filter((a) => a.open && a.mine?.status === 'missing').sort((a, b) => (a.due_at ?? '9').localeCompare(b.due_at ?? '9'))
export const isLate = (a: AssignmentOut) => !!a.due_at && a.due_at < a.now
const label = (a: AssignmentOut) => (a.kind === 'discussion' ? `DQ, week ${a.week_no}` : `Assignment, week ${a.week_no}`)

export function useMyWork(offerings: OfferingOut[]) {
  const all = useQueries({
    queries: offerings.map((o) => ({
      queryKey: keyOf(`/offerings/${o.id}/assignments`),
      queryFn: () => api<AssignmentOut[]>(`/offerings/${o.id}/assignments`),
    })),
  })
  return { byClass: new Map(offerings.map((o, i) => [o.id, all[i]?.data])), ready: all.every((q) => q.data), error: all.find((q) => q.error)?.error as ApiError | undefined }
}

export function HomePage() {
  const { chosen, param } = useSessions()
  const search = query({ academic_session: param })
  const classes = useGet<OfferingOut[]>(`/offerings/mine${search}`)
  const week = chosen && weekOf(chosen)
  return (
    <>
      <PageHead title="My courses" sub={chosen ? (week ? `Week ${week} of ${chosen.weeks}, ${chosen.name}` : chosen.name) : 'Between two sessions'}>
        <SessionPicker />
      </PageHead>
      <DueSoon />
      <Load q={classes} lines={3}>
        {(list) => (list.length ? <Cards offerings={subjectOrder(list)} search={search} /> : <Empty>You have no classes in this session yet. The college office adds you to your classes.</Empty>)}
      </Load>
    </>
  )
}

function DueSoon() {
  const { data } = useGet<DueSoonOut[]>('/me/due-soon', { every: 300_000 })
  if (!data?.length) return null
  const first = data[0]!
  return (
    <Link to={data.length === 1 ? `/work/${first.assignment_id}` : '/work'} className="due-soon">
      <Icon name="info" />
      <div>
        <b>{data.length === 1 ? first.title : `${many(data.length, 'piece')} of work within 24 hours`}</b>
        <span>{first.stage === 'end' ? 'Late: submitting closes' : 'Due'} {whenIn(first.deadline)}</span>
      </div>
      <Icon name="right" />
    </Link>
  )
}

function Cards({ offerings, search }: { offerings: OfferingOut[]; search: string }) {
  const work = useMyWork(offerings)
  const { data: attendance } = useGet<MyClassAttendance[]>(`/me/attendance${search}`)
  const { data: chats } = useGet<ChatOut[]>(`/announcements${search}`, { every: 60_000 })
  return (
    <div className="cards">
      {offerings.map((o, i) => {
        const [color, light] = subjectColor(i)
        const items = work.byClass.get(o.id)
        const due = items && toDo(items).slice(0, 2)
        const last = items?.filter((a) => a.mine?.status === 'graded').sort((a, b) => b.week_no - a.week_no || b.id - a.id)[0]
        const score = attendance?.find((a) => a.offering.id === o.id)?.score
        const chat = chats?.find((c) => c.offering.id === o.id)
        return (
          <article key={o.id} className="card" style={{ background: color }}>
            <Link to={`/classes/${o.id}`} className="card-head">
              <SubjectArt offering={o} color={light} />
              <small>{o.subject.code}, section {o.section.name}</small>
              <h2>{o.subject.name}</h2>
              <p>{o.teachers.map((t) => t.full_name).join(', ') || 'No teacher yet'}</p>
            </Link>
            <div className="card-body">
              <h3>Due next</h3>
              {work.error && !items ? <p className="mute">{work.error.message}</p> : !due ? <p className="mute">Loading…</p> : due.length === 0 ? <p className="mute nothing">Nothing to hand in right now.</p> : due.map((a) => {
                const now = isLate(a) || isToday(a.due_at!)
                return (
                  <div key={a.id} className="due">
                    <b>{a.title}</b>
                    <div className="spread">
                      <span className={now ? 'soon' : 'mute'}>{isLate(a) ? `Late, closes ${whenIn(a.end_at!)}` : when(a.due_at!)}<small>{label(a)}</small></span>
                      <LinkButton to={`/work/${a.id}`} small kind={now ? 'act' : 'plain'}>{now ? 'Submit' : 'Open'}</LinkButton>
                    </div>
                  </div>
                )
              })}
              {score && <Link to={`/classes/${o.id}/attendance`} className="card-att"><AttendanceBar score={score} color={color} /></Link>}
              <div className="spread last"><b>Last mark</b>{last ? <Link to={`/work/${last.id}`}>{last.kind === 'discussion' ? 'DQ' : 'Assignment'} {last.week_no}, {marksText(last.mine!, last.max_marks).split(' (')[0]!.replaceAll(' ', '')}</Link> : <span className="mute">None yet</span>}</div>
              {chat?.last_message && (
                <Link to={`/classes/${o.id}/chat`} className="card-chat">
                  <div className="spread"><b>{chat.unread ? 'New in the chat' : 'Class chat'}</b>{chat.unread > 0 ? <b className="count">{chat.unread}</b> : <small>{ago(chat.last_message.at)}</small>}</div>
                  <p className="mute">{chat.last_message.sender}: {chat.last_message.preview}</p>
                </Link>
              )}
            </div>
          </article>
        )
      })}
    </div>
  )
}
