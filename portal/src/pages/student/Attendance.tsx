import { Link, useParams } from 'react-router-dom'
import { query } from '../../lib/api'
import { useGet } from '../../lib/data'
import { day, isoDay, many, num, toDay } from '../../lib/format'
import { SessionPicker, useSessions } from '../../lib/sessions'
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
              <Link key={r.offering.id} to={`/classes/${r.offering.id}/attendance`}>
                <AttendanceBar title={r.offering.subject.name} score={r.score} color={subjectColor(i)[0]} />
                <div className="counts"><span><b className="P-text">{r.score.present}</b> present</span><span><b className="LP-text">{r.score.late}</b> late</span><span><b className="A-text">{r.score.absent}</b> absent</span></div>
              </Link>
            ))}
          </div>
        )}
      </Load>
    </>
  )
}

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

/** Every week of the session as a row: P, LP, A, holidays and the days to come. */
export function Calendar({ d }: { d: MyClassDetail }) {
  const marks = new Map(d.days.map((x) => [x.date, x.status]))
  const holidays = new Map(d.holidays.map((h) => [h.date, h.name]))
  const weekdays = [...d.class_weekdays].sort()
  const start = toDay(d.session_start)
  const monday = new Date(start)
  monday.setDate(start.getDate() - ((start.getDay() + 6) % 7))
  const weeks: Date[] = []
  for (const w = new Date(monday); w <= toDay(d.session_end); w.setDate(w.getDate() + 7)) weeks.push(new Date(w))
  return (
    <div className="scroll">
      <table className="calendar">
        <thead><tr><th>Week</th>{weekdays.map((w) => <th key={w}>{DAY_NAMES[w - 1]}</th>)}</tr></thead>
        <tbody>
          {weeks.map((w, i) => (
            <tr key={i}>
              <th>{i + 1}</th>
              {weekdays.map((wd) => {
                const date = new Date(w)
                date.setDate(w.getDate() + wd - 1)
                const iso = isoDay(date)
                const outside = iso < d.session_start || iso > d.session_end || iso < d.joined_on
                const mark = marks.get(iso)
                const holiday = holidays.get(iso)
                return (
                  <td key={wd} className={iso === d.today ? 'today' : ''} title={holiday ? `Holiday: ${holiday}` : undefined}>
                    {outside && !mark ? null : (
                      <><small>{date.getDate()}/{date.getMonth() + 1}</small>{mark ? <Mark value={mark} /> : holiday ? <span className="holiday">{holiday}</span> : <span className="dot none">{iso > d.today ? '' : '–'}</span>}</>
                    )}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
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
