import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { isAdmin, isTeacher, seesMore } from '../../lib/access'
import { query } from '../../lib/api'
import { useGet } from '../../lib/data'
import { dayMonth, fullDate, kindName, num } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { StudentDetail, StudentPrivate } from '../../lib/types'
import { Avatar, Button, Empty, Filter, Load, Mark, Status, Tag } from '../../ui/kit'
import { AttendanceBar, PartsTable } from '../shared/parts'
import { Facts } from '../shared/Profile'

const privateRows = (p: StudentPrivate): [string, string | null][] => [
  ['Date of birth', p.date_of_birth && fullDate(p.date_of_birth)], ['Guardian', p.guardian_name], ['Guardian phone', p.guardian_phone], ['Address', p.address],
]

/** One student: for a teacher only the classes they share, for the admin everything. */
export function StudentPage() {
  const { id } = useParams()
  const me = useMe()
  const go = useNavigate()
  const [session, setSession] = useState('')
  const q = useGet<StudentDetail>(`/students/${id}${query({ academic_session: session })}`, { keep: true })
  return (
    <Load q={q}>
      {({ student: s, sessions, academic_session_id, classes }) => (
        <>
          <Button kind="quiet" small icon="left" onClick={() => go(-1)}>Back</Button>
          <div className="profile-top">
            <Avatar person={s} size={84} />
            <div>
              <h1>{s.full_name}</h1>
              <p className="mute">{s.student_no}, {s.program.code}{s.section && ` section ${s.section.name}`} {!s.is_active && <Tag kind="bad">Account is off</Tag>}</p>
              {isAdmin(me) && <Link to={`/students?open=${s.id}`}>Open in Students</Link>}
            </div>
          </div>
          <Facts rows={[['Phone', s.phone], ['Email', s.email], ...(s.private ? privateRows(s.private) : [])]} />
          {sessions.length > 1 && (
            <div className="filters">
              <Filter label="Session" value={academic_session_id ?? ''} onChange={(e) => setSession(e.target.value)}>{sessions.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</Filter>
            </div>
          )}
          {!classes.length && <Empty>{isTeacher(me) && !seesMore(me) ? 'None of your classes in this session.' : 'No classes in this session.'}</Empty>}
          {classes.map((c) => (
            <section key={c.offering.id} className="block">
              <div className="block-head"><h2><Link to={`/classes/${c.offering.id}`}>{c.offering.subject.name}</Link></h2>{!c.enrolled && <Tag kind="grey">Left the class</Tag>}</div>
              <div className="split">
                <div>
                  {c.work.length === 0 ? <p className="mute">No work yet.</p> : (
                    <div className="scroll">
                      <table className="table">
                        <thead><tr><th>Work</th><th>Week</th><th>Status</th><th className="n">Marks</th></tr></thead>
                        <tbody>
                          {c.work.map((w) => (
                            <tr key={w.assignment_id}>
                              <td><Link to={`/work/${w.assignment_id}?student=${s.id}`}><b>{w.title}</b></Link><small>{kindName(w.kind)}</small></td>
                              <td>{w.week_no}</td><td><Status value={w.result.status} /></td><td className="n">{num(w.result.final_marks)} / {num(w.max_marks)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
                <aside>
                  <AttendanceBar score={c.attendance.score} />
                  {c.attendance.days.length > 0 && (
                    <ul className="taken-days" aria-label="Days taken">
                      {[...c.attendance.days].sort((a, b) => a.date.localeCompare(b.date)).map((x) => <li key={x.date}><small>{dayMonth(x.date)}</small><Mark value={x.status} /></li>)}
                    </ul>
                  )}
                  <PartsTable parts={c.parts} soFar={c.so_far} grade={c.grade} />
                </aside>
              </div>
            </section>
          ))}
        </>
      )}
    </Load>
  )
}
