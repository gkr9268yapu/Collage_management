import { useQueries } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api, query, type ApiError } from '../../lib/api'
import { keyOf, useGet } from '../../lib/data'
import { ago, isoDay, isToday, longDay, marksText, toDate, when, whenIn } from '../../lib/format'
import { SessionPicker, useSessions, weekOf } from '../../lib/sessions'
import type { AssignmentOut, ChatOut, HomeOut, MyClassAttendance, OfferingOut, UpcomingWorkOut } from '../../lib/types'
import { Empty, LinkButton, Load, PageHead } from '../../ui/kit'
import { ComingUpCard } from '../shared/Notices'
import { AttendanceBar } from '../shared/parts'
import { SubjectArt, subjectColor, subjectOrder } from './subject'

/** Work I can still hand in: nothing handed in yet, or given back by the teacher. */
export const isToDo = (a: AssignmentOut) => a.open && (a.mine?.status === 'missing' || !!a.mine?.returned)
/** The soonest first. */
export const toDo = (list: AssignmentOut[]) =>
  list.filter(isToDo).sort((a, b) => (a.due_at ?? '9').localeCompare(b.due_at ?? '9'))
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

/** The dashboard: what to hand in (like the blue card of the app), then my courses. */
export function HomePage() {
  const { chosen, param } = useSessions()
  const search = query({ academic_session: param })
  const classes = useGet<OfferingOut[]>(`/offerings/mine${search}`)
  const week = chosen && weekOf(chosen)
  return (
    <>
      <PageHead title="Dashboard" sub={longDay(isoDay(new Date()))} />
      <Upcoming />
      <ComingUpCard rows={useGet<HomeOut>('/me/home', { every: 60_000 }).data?.coming_up} />
      <section aria-labelledby="my-courses">
        <div className="section-head">
          <div>
            <h2 id="my-courses">My courses</h2>
            <p className="mute">{chosen ? (week ? `Week ${week} of ${chosen.weeks}, ${chosen.name}` : chosen.name) : 'Between two sessions'}</p>
          </div>
          <SessionPicker />
        </div>
        <Load q={classes} lines={3}>
          {(list) => (list.length ? <Cards offerings={subjectOrder(list)} search={search} /> : <Empty>You have no classes in this session yet. The college office adds you to your classes.</Empty>)}
        </Load>
      </section>
    </>
  )
}

const ROWS = 4
function Upcoming() {
  const { data, error } = useGet<HomeOut>('/me/home', { every: 60_000 })
  const work = data?.work ?? []
  const lists = [
    { name: 'DQs', rows: work.filter((w) => w.kind === 'discussion') },
    { name: 'Assignments', rows: work.filter((w) => w.kind !== 'discussion') },
  ].filter((l) => l.rows.length)
  return (
    <section className="upcoming" aria-labelledby="upcoming">
      <h2 id="upcoming">Upcoming activities</h2>
      {!lists.length && <p className="mute">{data ? 'No upcoming activity' : error ? 'The upcoming activities could not be loaded. Reload the page.' : 'Loading…'}</p>}
      {lists.length > 0 && (
        <div className="upcoming-lists">
          {lists.map((l) => (
            <div key={l.name}>
              <h3>{l.name}</h3>
              <ul>{l.rows.slice(0, ROWS).map((w) => <UpcomingRow key={w.assignment_id} w={w} />)}</ul>
              {l.rows.length > ROWS && <Link to="/work" className="more">See all {l.rows.length}</Link>}
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

function UpcomingRow({ w }: { w: UpcomingWorkOut }) {
  const soon = w.late || toDate(w.due_at).getTime() - Date.now() < 24 * 3600_000
  return (
    <li>
      <div>
        <Link to={`/work/${w.assignment_id}`}>{w.title}</Link>
        <small>{w.subject_code}</small>
        <small className={soon ? 'soon' : ''}>{w.late ? `Late, closes ${whenIn(w.end_at ?? w.due_at)}` : `Due ${whenIn(w.due_at)}`}</small>
      </div>
      <LinkButton to={`/work/${w.assignment_id}`} small kind={soon ? 'act' : 'plain'}>Submit</LinkButton>
    </li>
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
