/** Timetable: the week of one section, one teacher or one room. The admin changes it, the founder and a head of program look. */
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { isAdmin, isTeacher } from '../../lib/access'
import { query } from '../../lib/api'
import { useGet } from '../../lib/data'
import { fullDate, longDay } from '../../lib/format'
import { useMe } from '../../lib/session'
import { useSessions } from '../../lib/sessions'
import type { ClassWithoutTime, MeetingOut, OfferingOut, TimetableChoices, WeekOut } from '../../lib/types'
import { Button, Dialog, Empty, Filter, LinkButton, Load, Note, PageHead, Select, TabButtons } from '../../ui/kit'
import { keyOfClass, MyWeek, sectionOf, stateText, WeekArrows, WeekGrid, type Who } from '../shared/Timetable'
import { classLabel, TimesDialog } from './ClassTimes'
import { ImportTimetable } from './Courses'

type By = Exclude<Who, 'mine'>
const BY: [By, string][] = [['section', 'Section'], ['teacher', 'Teacher'], ['room', 'Room']]
type Open = { what: 'import' } | { what: 'add' } | { what: 'class'; id: number; m?: MeetingOut }

export default function TimetablePage() {
  const me = useMe()
  const admin = isAdmin(me)
  const [params, setParams] = useSearchParams()
  const [open, setOpen] = useState<Open | null>(null)
  const mine = isTeacher(me) && params.get('show') !== 'all' && !params.get('by')
  const close = () => setOpen(null)
  return (
    <>
      <PageHead title="Timetable" sub={admin ? 'Click a class to change its time, or to move only one day of it' : undefined}>
        {admin && <Button icon="up" onClick={() => setOpen({ what: 'import' })}>Import Excel</Button>}
        {admin && <LinkButton icon="move" to={`/class-control${query({ day: params.get('day') })}`}>Class control</LinkButton>}
        {admin && <Button kind="main" icon="plus" onClick={() => setOpen({ what: 'add' })}>Add class time</Button>}
      </PageHead>
      {isTeacher(me) && <TabButtons value={mine ? 'mine' : 'all'} onChange={(v) => setParams({ ...(v === 'all' && { show: v }), ...(params.get('day') && { day: params.get('day')! }) }, { replace: true })} items={[['mine', 'My week'], ['all', me.head && !admin ? me.head.program.code : 'All classes']]} />}
      {mine ? <MyWeek /> : <AllWeeks onClass={admin ? (id, m) => setOpen({ what: 'class', id, m }) : undefined} />}
      {open?.what === 'import' && <ImportTimetable onClose={close} />}
      {open?.what === 'add' && <AddTime onClose={close} />}
      {open?.what === 'class' && <OneClass id={open.id} m={open.m} onClose={close} />}
    </>
  )
}

function AllWeeks({ onClass }: { onClass?: (id: number, m?: MeetingOut) => void }) {
  const [params, setParams] = useSearchParams()
  const choices = useGet<TimetableChoices>('/timetable/choices')
  const go = (change: Record<string, string>) => setParams((old) => { Object.entries(change).forEach(([k, v]) => old.set(k, v)); return old }, { replace: true })
  return (
    <Load q={choices} lines={8}>
      {(c) => {
        const by = (params.get('by') as By | null) ?? 'section'
        const list: [string, string][] = by === 'section' ? c.sections.map((s) => [String(s.id), s.name]) : by === 'teacher' ? c.teachers.map((t) => [String(t.id), `${t.full_name} (${t.login_id})`]) : c.rooms.map((r) => [r, r])
        const id = list.some(([v]) => v === params.get('id')) ? params.get('id')! : list[0]?.[0]
        if (!c.sections.length) return <Empty>There are no classes yet. Import a timetable, or add classes on the page Courses.</Empty>
        return (
          <>
            <div className="filters">
              <span className="seg text" role="radiogroup" aria-label="Show the week of a">{BY.map(([v, label]) => <button key={v} type="button" role="radio" aria-checked={v === by} className={v === by ? 'on' : ''} onClick={() => go({ by: v, id: '' })}>{label}</button>)}</span>
              {id && <Filter label={BY.find(([v]) => v === by)![1]} value={id} onChange={(e) => go({ by, id: e.target.value })}>{list.map(([v, label]) => <option key={v} value={v}>{label}</option>)}</Filter>}
            </div>
            {id ? <OneWeek ask={{ [by === 'room' ? 'room' : `${by}_id`]: id, day: params.get('day') ?? c.start_day }} by={by} onDay={(day) => go({ by, id, day })} onClass={onClass} /> : <Empty>{by === 'room' ? 'No room is written in the timetable yet.' : 'Nobody teaches a class yet.'}</Empty>}
          </>
        )
      }}
    </Load>
  )
}

function OneWeek({ ask, by, onDay, onClass }: { ask: Record<string, string>; by: By; onDay: (day: string) => void; onClass?: (id: number, m?: MeetingOut) => void }) {
  const q = useGet<WeekOut>(`/timetable/week${query(ask)}`, { keep: true })
  return (
    <Load q={q} lines={8}>
      {(w) => (
        <>
          <WeekArrows w={w} onDay={onDay} />
          {w.classes.length === 0 && w.no_time.length === 0 ? <Empty>No classes in this week.</Empty> : (
            <WeekGrid w={w} who={by} card={(m, inside, { onDay: _, ...look }) => (onClass ? <button type="button" {...look} onClick={() => onClass(m.offering_id, m)}>{inside}</button> : <div {...look}>{inside}</div>)} />
          )}
          {w.no_time.length > 0 && <NoTime list={w.no_time} onClass={onClass} />}
        </>
      )}
    </Load>
  )
}

const NoTime = ({ list, onClass }: { list: ClassWithoutTime[]; onClass?: (id: number) => void }) => (
  <section className="block">
    <h2>No time yet</h2>
    <table className="table"><tbody>
      {list.map((c) => <tr key={c.offering_id}><td><b>{c.subject.name}</b><small>{sectionOf(c)}, {c.teachers.map((t) => t.full_name).join(', ') || 'no teacher yet'}</small></td><td className="end">{onClass && <Button small onClick={() => onClass(c.offering_id)}>Add the time</Button>}</td></tr>)}
    </tbody></table>
  </section>
)

/** A class that was clicked: this one day, or the time of the whole session. */
function OneClass({ id, m, onClose }: { id: number; m?: MeetingOut; onClose: () => void }) {
  const q = useGet<OfferingOut>(`/offerings/${id}`)
  if (!q.data) return null
  const over = q.data.academic_session.status === 'completed'
  const text = m && stateText(m, m.for_day)
  const more = m && (
    <div className="one-day">
      <p><b>{longDay(m.for_day)}</b>{text ? `. ${text}` : ''}{m.substitute ? `. ${m.substitute.full_name} takes it` : ''}{m.reason ? `. ${m.reason}` : ''}</p>
      <span className="actions left">
        {!over && <LinkButton small icon="move" to={`/class-control${query({ day: m.for_day, pick: keyOfClass(m) })}`}>Move or cancel this day</LinkButton>}
        <LinkButton small to={`/classes/${id}`}>Open the class</LinkButton>
      </span>
    </div>
  )
  if (over) return <Dialog title={classLabel(q.data)} onClose={onClose}>{more}<Note>{q.data.academic_session.name} is completed, so its timetable stays as it is.</Note></Dialog>
  return <TimesDialog o={q.data} more={more} onClose={onClose} />
}

function AddTime({ onClose }: { onClose: () => void }) {
  const { sessions, chosen } = useSessions()
  const open = sessions.filter((s) => s.status !== 'completed')
  const [session, setSession] = useState(String((chosen?.status !== 'completed' && chosen?.id) || open.at(-1)?.id || ''))
  const [id, setId] = useState('')
  const classes = useGet<OfferingOut[]>(session ? `/offerings/mine${query({ academic_session: session })}` : null)
  const picked = classes.data?.find((o) => String(o.id) === id)
  if (picked) return <TimesDialog o={picked} onClose={onClose} />
  return (
    <Dialog title="Add class time" onClose={onClose}>
      {open.length === 0 ? <Note>Add a session on the page Courses first.</Note> : (
        <>
          <Select label="Session" value={session} onChange={(e) => setSession(e.target.value)}>{open.map((s) => <option key={s.id} value={s.id}>{s.name} ({fullDate(s.start_date)} to {fullDate(s.end_date)})</option>)}</Select>
          <Select label="Class" value="" disabled={!classes.data?.length} onChange={(e) => setId(e.target.value)}>
            <option value="">{classes.data?.length === 0 ? 'This session has no classes yet' : 'Choose a class'}</option>
            {[...(classes.data ?? [])].sort((a, b) => classLabel(a).localeCompare(classLabel(b))).map((o) => <option key={o.id} value={o.id}>{classLabel(o)}</option>)}
          </Select>
          <p className="mute">A new class is made on the page <Link to="/courses">Courses</Link>.</p>
        </>
      )}
      <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button></div>
    </Dialog>
  )
}
