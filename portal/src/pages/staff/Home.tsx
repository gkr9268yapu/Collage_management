import { Link } from 'react-router-dom'
import { answersLeave, answersRequests, answersSalaries, asksLeave, givesAccess, isHr, makesCalls, roleName, seesRecords, seesReports } from '../../lib/access'
import { useGet } from '../../lib/data'
import { ago, hours, isoDay, kindName, longDay, many, roomName, when } from '../../lib/format'
import { useMe } from '../../lib/session'
import { useSessions, weekOf } from '../../lib/sessions'
import type { AssignmentOut, ChatOut, HomeOut, OfferingOut } from '../../lib/types'
import { Bar, Button, Empty, LinkButton, Load, PageHead, Tag } from '../../ui/kit'
import { Icon, type IconName } from '../../ui/icons'
import { RequestBoard } from '../admin/Board'
import { LeaveWaiting } from '../hr/LeaveWaiting'
import { SalaryWaiting } from '../hr/SalaryWaiting'
import { useQueries } from '@tanstack/react-query'
import { api } from '../../lib/api'
import { openLink } from '../shared/Material'
import { ComingUpCard } from '../shared/Notices'
import { keyOf } from '../../lib/data'

export function HomePage() {
  const me = useMe()
  const admin = me.role === 'admin' // a teacher with the level Admin starts with their own classes
  const { sessions } = useSessions()
  const current = sessions.find((s) => s.status === 'current')
  const week = current && weekOf(current)
  const home = useGet<HomeOut>('/me/home', { every: 60_000 })
  return (
    <>
      <PageHead title={longDay(isoDay(new Date()))} sub={current ? (week ? `Week ${week} of ${current.weeks}, ${current.name}` : current.name) : 'No current session'} />
      {answersRequests(me) && <RequestBoard />}
      {answersLeave(me) && <LeaveWaiting />}
      {answersSalaries(me) && <SalaryWaiting />}
      <Load q={home}>
        {(h) => (
          <div className="split home">
            <div>
              <ComingUpCard rows={h.coming_up} />
              <section className="block">
                <div className="block-head"><h2>{admin ? 'Attendance today' : 'Today’s classes'}</h2>{h.classes_total > 0 && <span className="mute">{h.classes_taken} of {h.classes_total} taken</span>}</div>
                {h.classes_total > 0 && <Bar percent={(h.classes_taken / h.classes_total) * 100} color="var(--ok)" />}
                {h.classes_total === 0 ? <Empty>No classes today.</Empty> : h.classes_today.length === 0 ? <p>Every class has taken attendance today.</p> : (
                  <table className="table home-rows">
                    <tbody>
                      {h.classes_today.map((c) => (
                        <tr key={`${c.offering_id} ${c.for_day}`}>
                          <td>{c.substitute ? <b>{c.subject_name}</b> : <Link to={`/classes/${c.offering_id}`}><b>{c.subject_name}</b></Link>}<small>{c.subject_code}{c.section_name && `, section ${c.section_name}`}{c.substitute ? '. You take this class today' : c.teacher && `. ${c.teacher} takes it today`}</small></td>
                          <td className="nowrap">{c.start && <b>{hours(c)}</b>}<small>{[roomName(c.room), c.moved && 'Moved to today'].filter(Boolean).join(', ')}</small></td>
                          <td className="wide-only">{c.taken ? <Tag kind="good">Taken</Tag> : <Tag kind="warn">Not taken yet</Tag>}</td>
                          <td className="end"><LinkButton small kind={!admin && c === h.classes_today.find((x) => !x.taken) ? 'main' : 'plain'} to={c.substitute ? `/cover/${c.offering_id}?for=${c.for_day}` : `/classes/${c.offering_id}/attendance${c.moved ? `?for=${c.for_day}` : ''}`}>{c.taken ? 'Open' : 'Take attendance'}</LinkButton></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
              {admin ? (
                <section className="block">
                  <h2>Due in the next 7 days</h2>
                  {h.work.length === 0 ? <p className="mute">No work is due.</p> : (
                    <table className="table">
                      <tbody>
                        {h.work.map((w) => (
                          <tr key={w.assignment_id}><td><Link to={`/work/${w.assignment_id}`}><b>{w.title}</b></Link><small>{kindName(w.kind)}, {w.subject_code}{w.section_name && `, section ${w.section_name}`}</small></td><td className="end nowrap">{when(w.due_at)}</td></tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </section>
              ) : <><Questions rows={h.questions} /><ToMark /></>}
            </div>
            <aside><NewMessages /></aside>
          </div>
        )}
      </Load>
    </>
  )
}

/** Somebody of the office (founder, management, HR, ...). Their own pages come with the next stages. */
export function OfficeHomePage() {
  const me = useMe()
  const { data: home } = useGet<HomeOut>('/me/home', { every: 60_000 })
  const works = (level: string) => me.levels.includes(level) // the founder finds these pages in the menu
  const doors: { may: boolean; title: string; text: string; icon: IconName; to: string }[] = [
    { may: works('founder'), title: 'Timetable', text: 'The week of every section, teacher and room. Only to look.', icon: 'week' as const, to: '/timetable' },
    { may: works('inquiry'), title: 'Inquiries', text: 'Who asked about the college, and who to call again today.', icon: 'call' as const, to: '/inquiries' },
    { may: works('admission'), title: 'Applications', text: 'Collect and check the documents, then accept or refuse.', icon: 'doc' as const, to: '/applications' },
    { may: works('enrollment'), title: 'Logins', text: 'Make the student ID and the login for students who have a section.', icon: 'login' as const, to: '/logins' },
    { may: isHr(me), title: 'Employees', text: 'Everybody who works at the college: details, classes and leave.', icon: 'users' as const, to: '/employees' },
    { may: isHr(me), title: 'Today', text: 'Who is here, who is late, and who is on leave.', icon: 'approve' as const, to: '/today' },
    { may: isHr(me), title: 'Missing records', text: 'Forgotten scans and classes without attendance. Ask the person, then write what is right.', icon: 'info' as const, to: '/missing' },
    { may: isHr(me), title: 'Leave', text: 'Check what the employees ask for, send it on, and see who is on leave now.', icon: 'mail' as const, to: '/leave' },
    { may: isHr(me), title: 'Salary', text: 'The list of each month: open questions, send it, and write what was paid.', icon: 'money' as const, to: '/salary' },
    { may: makesCalls(me), title: 'Absent today', text: 'Students who are absent without an approved leave. Call them, and write what you hear.', icon: 'phone' as const, to: '/absent' },
    { may: seesRecords(me), title: 'Students', text: 'The record of every student: details, attendance, marks, grades and history. Only to look.', icon: 'cap' as const, to: '/records' },
    { may: seesReports(me), title: 'Reports', text: 'How many students study here, how many came and left, and where they come from. Only numbers.', icon: 'pie' as const, to: '/reports' },
    { may: asksLeave(me), title: 'My times', text: 'When you arrived and left, and “I forgot to scan”.', icon: 'clock' as const, to: '/my-times' },
    { may: asksLeave(me), title: 'My leave', text: 'Ask for leave, read the answer, and see how many paid days are left.', icon: 'sun' as const, to: '/my-leave' },
    { may: asksLeave(me), title: 'My salary', text: 'Every month that was paid, with the slip as a PDF.', icon: 'money' as const, to: '/my-salary' },
    { may: givesAccess(me), title: 'People and access', text: 'Add the people who work at the college, and choose what each of them may see and change.', icon: 'key' as const, to: '/access' },
  ].filter((d) => d.may)
  const answers = answersRequests(me) || answersLeave(me) || answersSalaries(me) // then the main button is an answer, else it is the first door
  return (
    <>
      <PageHead title={longDay(isoDay(new Date()))} sub={`Welcome, ${me.full_name}`} />
      {answersRequests(me) && <RequestBoard />}
      {answersLeave(me) && <LeaveWaiting />}
      {answersSalaries(me) && <SalaryWaiting />}
      <ComingUpCard rows={home?.coming_up} />
      {doors.length > 0 && (
        <div className="doors">
          {doors.map((d, i) => (
            <section key={d.to} className="door">
              <h2><span className="round"><Icon name={d.icon} /></span>{d.title}</h2>
              <p>{d.text}</p>
              <LinkButton kind={i === 0 && !answers ? 'main' : 'plain'} icon={d.icon} to={d.to}>Open {d.title}</LinkButton>
            </section>
          ))}
        </div>
      )}
      {givesAccess(me) ? <p className="mute">The other pages for your work come with the next stages.</p>
        : !answers && doors.length < 2 && me.levels.length > 0 && <p className="mute">The other pages for {roleName(me)} come with the next stages.</p>}
    </>
  )
}

/** Teacher: questions under the own documents that no teacher has answered. */
function Questions({ rows = [] }: { rows?: HomeOut['questions'] }) {
  if (!rows.length) return null
  return (
    <section className="block">
      <div className="block-head"><h2>Questions of your students</h2><span className="mute">{many(rows.length, 'open question')}</span></div>
      <table className="table home-rows">
        <tbody>
          {rows.map((q) => (
            <tr key={q.id}><td><Link to={openLink(q)}><b>{q.body}</b></Link><small>{q.author}, {q.subject_code}, section {q.section_name}. {q.title}</small></td><td className="nowrap wide-only">{ago(q.created_at)}</td><td className="end"><LinkButton small to={openLink(q)}>Answer</LinkButton></td></tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

/** Teacher: work that is handed in and waits for marks. */
function ToMark() {
  const classes = useGet<OfferingOut[]>('/offerings/mine?academic_session=current')
  const lists = useQueries({
    queries: (classes.data ?? []).map((o) => ({ queryKey: keyOf(`/offerings/${o.id}/assignments`), queryFn: () => api<AssignmentOut[]>(`/offerings/${o.id}/assignments`) })),
  })
  const broken = [classes, ...lists].filter((l) => l.error && !l.data)
  const ready = !!classes.data && lists.every((l) => l.data)
  const rows = !ready ? [] : lists.flatMap((l, i) => (l.data ?? []).map((a) => ({ a, o: classes.data[i]!, n: a.counts!.submitted - a.counts!.graded }))).filter((r) => r.n > 0)
  return (
    <section className="block">
      <h2>Waiting for marks</h2>
      {broken.length > 0 ? <Empty action={<Button onClick={() => broken.forEach((l) => void l.refetch())}>Try again</Button>}>{broken[0]!.error!.message}</Empty>
        : !ready ? <div className="loading" role="status" aria-label="Loading"><i /><i /></div>
        : rows.length === 0 ? <p className="mute">Nothing to mark right now.</p> : (
        <table className="table home-rows">
          <tbody>
            {rows.map(({ a, o, n }) => (
              <tr key={a.id}><td><Link to={`/work/${a.id}`}><b>{a.title}</b></Link><small>{kindName(a.kind)}, week {a.week_no}, {o.subject.name}, section {o.section.name}</small></td><td>{many(n, 'answer')}</td><td className="end"><LinkButton small to={`/work/${a.id}`}>Mark</LinkButton></td></tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}

function NewMessages() {
  const q = useGet<ChatOut[]>('/announcements')
  const newest = (list: ChatOut[]) => list.filter((c) => c.last_message).sort((a, b) => b.last_message!.at.localeCompare(a.last_message!.at)).slice(0, 6)
  return (
    <section className="block">
      <h2>Announcements</h2>
      <Load q={q} lines={3}>{(list) => newest(list).length === 0 ? <p className="mute">No messages yet.</p> : (
        <ul className="lines">
          {newest(list).map((c) => (
            <li key={c.offering.id}>
              <Link className="line" to={`/classes/${c.offering.id}/chat`}>
                <div className="spread"><b>{c.offering.subject.name}, {c.offering.section.name}</b>{c.unread > 0 ? <b className="count">{c.unread}</b> : <small>{ago(c.last_message!.at)}</small>}</div>
                <small className="clip">{c.last_message!.sender}: {c.last_message!.preview}</small>
              </Link>
            </li>
          ))}
        </ul>
      )}</Load>
    </section>
  )
}
