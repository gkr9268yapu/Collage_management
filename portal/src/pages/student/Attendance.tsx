import { Fragment } from 'react'
import { Link, useParams } from 'react-router-dom'
import { query } from '../../lib/api'
import { useGet } from '../../lib/data'
import { day, many, num, toDay } from '../../lib/format'
import { SessionPicker, useSessions } from '../../lib/sessions'
import { fromText, goneText, schoolWeeks, type SchoolDay } from '../../lib/weeks'
import type { MyClassAttendance, MyClassDetail } from '../../lib/types'
import { Empty, Load, Mark, PageHead } from '../../ui/kit'
import { AttendanceBar, lateNote } from '../shared/parts'
import { subjectColor } from './subject'
import { ClassHead, ClassTabs } from './Work'

export function AttendancePage() {
  const { param } = useSessions()
  const q = useGet<MyClassAttendance[]>(`/me/attendance${query({ academic_session: param })}`)
  return (
    <>
      <PageHead title="My attendance"><SessionPicker /></PageHead>
      <Load q={q}>
        {(rows) => rows.length === 0 ? <Empty>You have no classes in this session yet.</Empty> : (
          <div className="att-list">
            {rows.map((r, i) => (
              <section key={r.offering.id} className="att-card">
                <Link to={`/classes/${r.offering.id}/attendance`}>
                  <AttendanceBar title={r.offering.subject.name} score={r.score} color={subjectColor(i)[0]} />
                  <div className="counts"><span><b className="P-text">{r.score.present}</b> present</span><span><b className="LP-text">{r.score.late}</b> late</span><span><b className="A-text">{r.score.absent}</b> absent</span></div>
                </Link>
                <Days id={r.offering.id} />
              </section>
            ))}
          </div>
        )}
      </Load>
    </>
  )
}

/** The days of one subject under its numbers. A phone shows them on the page of the subject. */
function Days({ id }: { id: number }) {
  const q = useGet<MyClassDetail>(`/me/attendance/${id}`)
  return <div className="phone-hide"><Load q={q} lines={4}>{(d) => <Calendar d={d} />}</Load></div>
}

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

/** Every week of the session as a row: P, LP, A, holidays and the days to come. */
export function Calendar({ d }: { d: MyClassDetail }) {
  const { columns, weeks } = schoolWeeks(d)
  return (
    <div className="scroll">
      <table className="calendar">
        <thead><tr><th>Week</th>{columns.map((w) => <th key={w}>{DAY_NAMES[w - 1]}</th>)}</tr></thead>
        <tbody>
          {weeks.map((w, i) => (
            <tr key={i}>
              <th>{i + 1}</th>
              {w.map((x) => (
                <td key={x.date} className={x.date === d.today ? 'today' : ''} title={x.holiday ? `Holiday: ${x.holiday}` : undefined}>
                  {(x.inSession && !x.beforeJoining) || x.marks.length > 0 ? <><small>{toDay(x.date).getDate()}/{toDay(x.date).getMonth() + 1}</small><DayCell x={x} /></> : null}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function DayCell({ x }: { x: SchoolDay }) {
  return (
    <>
      {x.marks.map((m) => <Fragment key={m.from ?? ''}><Mark value={m.mark} />{m.leave && <span className="leave">On leave</span>}{m.from && <span className="holiday">{fromText(m.from)}</span>}</Fragment>)}
      {x.gone ? <span className="holiday">{goneText(x.gone)}</span> : x.marks.length > 0 ? null : x.holiday ? <span className="holiday">{x.holiday}</span> : <span className="dot none">{x.future ? '' : '–'}</span>}
      {x.comes.filter((d) => !x.marks.some((m) => m.from === d)).map((d) => <span key={d} className="holiday">{fromText(d)}</span>)}
    </>
  )
}

export function ClassAttendancePage() {
  const { id } = useParams()
  const q = useGet<MyClassDetail>(`/me/attendance/${id}`)
  return (
    <Load q={q}>
      {(d) => (
        <>
          <ClassHead o={d.offering} />
          <ClassTabs id={d.offering.id} />
          <div className="split">
            <Calendar d={d} />
            <aside>
              <AttendanceBar score={d.score} />
              <div className="counts"><span><b className="P-text">{d.score.present}</b> present</span><span><b className="LP-text">{d.score.late}</b> late</span><span><b className="A-text">{d.score.absent}</b> absent</span></div>
              {lateNote(d.score) && <p className="soon">{lateNote(d.score)}</p>}
              <h3>How it is counted</h3>
              <p className="mute">The percent is out of all {many(d.score.class_days, 'class day')} of the session, so it grows until the last day. 100% is {num(d.rule.max_marks)} marks.</p>
              <p className="mute">{d.rule.lp_weight === 1 ? 'Late (LP) counts as present.' : `Late (LP) counts as ${num(d.rule.lp_weight)} of a day.`}{d.rule.late_streak > 0 && ` ${d.rule.late_streak} LP in a row make one absent day.`}</p>
              {d.joined_on > d.session_start && <p className="mute">You joined on {day(d.joined_on)}; days before that do not count.</p>}
            </aside>
          </div>
        </>
      )}
    </Load>
  )
}
