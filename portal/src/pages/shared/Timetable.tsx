/** The timetable of one week, Sunday to Saturday. My own week, and the parts that the page of the office uses too. */
import type { CSSProperties, ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { query } from '../../lib/api'
import { useGet } from '../../lib/data'
import { day, dayMonth, hours, isoDay, longDay, roomName, toDay } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { MeetingOut, WeekOut } from '../../lib/types'
import { Button, Empty, IconButton, Load, Note, PageHead, Tag } from '../../ui/kit'
import { subjectColor } from '../student/subject'

export type Who = 'section' | 'teacher' | 'room' | 'mine'
export const keyOfClass = (m: { offering_id: number; for_day: string }) => `${m.offering_id}:${m.for_day}`
export const sectionOf = (m: { program: string; section: { name: string } }) => `${m.program}-${m.section.name}`
const names = (m: Pick<MeetingOut, 'teachers'>) => m.teachers.map((t) => t.full_name).join(', ') || 'No teacher yet'
/** Moved to another day, not only to another time of the same day. */
export const otherDay = (m: MeetingOut) => m.state === 'moved' && m.day !== m.for_day

/** The words for a class that is not as in the timetable. */
export function stateText(m: MeetingOut, onDay: string): string | null {
  if (m.state === 'holiday') return m.holiday
  if (m.state === 'cancelled') return 'Cancelled'
  if (m.state === 'waits') return 'New day later'
  if (m.state !== 'moved') return null
  if (!otherDay(m)) return 'Another time or room'
  return onDay === m.day ? `Moved from ${day(m.for_day)}` : `Moved to ${day(m.day!)}`
}

/** On its old day a class stands at its old time. */
const startOn = (m: MeetingOut, date: string) => (m.day === date ? m.start : m.usual_start)

/** The arrows: any day of the week goes into the address, so "back" and links work. */
export function WeekArrows({ w, onDay }: { w: WeekOut; onDay: (day: string) => void }) {
  const jump = (n: number) => { const d = toDay(w.first); d.setDate(d.getDate() + n); onDay(isoDay(d)) }
  return (
    <span className="week-arrows">
      <IconButton icon="left" label="The week before" onClick={() => jump(-7)} />
      <b>{dayMonth(w.first)} to {dayMonth(w.last)}</b>
      <IconButton icon="right" label="The week after" onClick={() => jump(7)} />
      {(w.today < w.first || w.today > w.last) && <Button small onClick={() => onDay(w.today)}>This week</Button>}
    </span>
  )
}

/** Seven columns; on a phone the days stand below each other. `card`: what a class is (a link, a button, or only text). */
export function WeekGrid({ w, who, card }: { w: WeekOut; who: Who; card: (m: MeetingOut, inside: ReactNode, look: { className: string; style: CSSProperties; onDay: string }) => ReactNode }) {
  const subjects = [...new Set([...w.classes].sort((a, b) => a.subject.name.localeCompare(b.subject.name)).map((m) => m.subject.id))]
  return (
    <div className="week-days">
      {w.days.map((d) => {
        const here = w.classes.filter((m) => m.day === d.date), gone = w.classes.filter((m) => m.for_day === d.date && m.day !== d.date)
        const all = [...here, ...gone].sort((a, b) => (startOn(a, d.date) ?? '').localeCompare(startOn(b, d.date) ?? ''))
        return (
          <section key={d.date} className={`week-day${d.date === w.today ? ' today' : ''}${d.holiday ? ' free' : ''}${all.length ? '' : ' no-class'}`} aria-label={longDay(d.date)}>
            <h3>{day(d.date).split(' ')[0]} <span>{dayMonth(d.date)}</span></h3>
            {d.holiday && <p className="week-holiday">{d.holiday}</p>}
            {all.map((m) => {
              const off = m.day !== d.date, text = d.holiday && m.state === 'holiday' ? null : stateText(m, d.date)
              const inside = (
                <>
                  <b>{m.subject.name}</b>
                  <span>{hours(off ? { start: m.usual_start, end: m.usual_end } : m) || 'No time yet'}</span>
                  <span>{[roomName(off ? m.usual_room : m.room), who !== 'section' && sectionOf(m)].filter(Boolean).join(', ')}</span>
                  {!off && (m.substitute ? <Tag kind="good">{m.substitute.full_name} takes it</Tag> : who !== 'teacher' && <span className="mute">{names(m)}</span>)}
                  {text && <Tag kind={m.state === 'cancelled' ? 'bad' : m.state === 'holiday' ? 'grey' : 'warn'}>{text}</Tag>}
                </>
              )
              return <div key={keyOfClass(m)}>{card(m, inside, { onDay: d.date, className: `week-class${off ? ' off' : m.state === 'moved' ? ' moved' : ''}`, style: { '--s': subjectColor(subjects.indexOf(m.subject.id))[0] } as CSSProperties })}</div>
            })}
          </section>
        )
      })}
    </div>
  )
}

/** Teacher and student: my own week, with every class that was moved, cancelled or given to another teacher. */
export function MyWeek() {
  const me = useMe()
  const [params, setParams] = useSearchParams()
  const q = useGet<WeekOut>(`/me/timetable${query({ day: params.get('day') })}`, { keep: true })
  const teacher = me.role === 'teacher'
  const linkTo = (m: MeetingOut) => {
    if (!teacher) return `/classes/${m.offering_id}`
    if (!m.teachers.some((t) => t.id === me.id)) return m.day === q.data!.today ? `/cover/${m.offering_id}?for=${m.for_day}` : null // a substitute: only on that day
    return m.day && m.day <= q.data!.today ? `/classes/${m.offering_id}/attendance${query({ date: m.day, for: m.for_day })}` : `/classes/${m.offering_id}`
  }
  return (
    <Load q={q} lines={8}>
      {(w) => (
        <>
          <WeekArrows w={w} onDay={(d) => setParams((old) => { old.set('day', d); return old })} />
          {w.classes.length === 0 && w.no_time.length === 0 ? <Empty>No classes in this week.</Empty> : (
            <WeekGrid w={w} who="mine" card={(m, inside, { onDay: _, ...look }) => { const to = linkTo(m); return to ? <Link to={to} {...look}>{inside}</Link> : <div {...look}>{inside}</div> }} />
          )}
          {w.no_time.length > 0 && <Note>The time of {w.no_time.map((c) => (teacher ? `${c.subject.name}, ${sectionOf(c)}` : c.subject.name)).join('; ')} is not in the timetable yet. The college office adds it.</Note>}
        </>
      )}
    </Load>
  )
}

export const MyTimetablePage = () => <><PageHead title="Timetable" sub="Your classes, with every change" /><MyWeek /></>
