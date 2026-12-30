import { useQueries } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api, download, query } from '../../lib/api'
import { keyOf, useGet, useSave } from '../../lib/data'
import { day, hours, leftText, longDay, many, num, roomName, whenIn } from '../../lib/format'
import type { DayOut, HistoryDay, OfferingOut, SummaryOut } from '../../lib/types'
import { useUnsaved } from '../../lib/unsaved'
import { Icon } from '../../ui/icons'
import { Avatar, Back, Button, Empty, LinkButton, Load, Mark, Note, PageHead, Person } from '../../ui/kit'
import { ClassCrumb, classTitle, Joined, SoFar } from './Classes'

type P = 'P' | 'LP' | 'A'
const CHOICES: [P, string][] = [['P', 'Present'], ['LP', 'Late'], ['A', 'Absent']]

export function AttendanceDayPage() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const date = params.get('date'), forDay = params.get('for')
  const o = useGet<OfferingOut>(`/offerings/${id}`)
  const d = useGet<DayOut>(`/offerings/${id}/attendance/day${query({ date, for_day: forDay })}`)
  const exported = useSave(() => download(`/offerings/${id}/attendance/export`))
  return (
    <Load q={o}>
      {(c) => (
        <>
          <PageHead crumb={<ClassCrumb o={c} />} title={`Attendance${d.data ? `, ${longDay(d.data.date)}` : ''}`}>
            <PickDate value={d.data?.date ?? date ?? ''} max={d.data?.today} onPick={(v) => setParams(v ? { date: v } : {})} />
            <LinkButton to={`/classes/${id}/attendance/summary`}>Summary</LinkButton>
            <Button busy={exported.isPending} onClick={() => exported.mutate()}>Export</Button>
          </PageHead>
          <Load q={d}>{(x) => <>{c.academic_session.status === 'planned' && <NotStarted name={c.academic_session.name} />}<DaySheet key={`${x.date} ${x.for_day}`} d={x} isToday={x.date === x.today} /></>}</Load>
        </>
      )}
    </Load>
  )
}

/** For a substitute teacher: only this class, only today. The names and the attendance, nothing else (4.9). */
export function CoverPage() {
  const { id } = useParams()
  const [params] = useSearchParams()
  const q = useGet<DayOut>(`/offerings/${id}/attendance/day${query({ for_day: params.get('for') })}`)
  return (
    <>
      <PageHead crumb={<Back to="/">Home</Back>} title={q.data ? `${q.data.subject}, ${q.data.section}` : 'Attendance'} sub="You take this class today. After today, its own teacher corrects the attendance." />
      <Load q={q}>{(x) => <DaySheet key={x.for_day} d={x} isToday cover />}</Load>
    </>
  )
}

/** The classes of one day (two, when one was moved here), their time and room, and who takes them. */
function ClassOfDay({ d, cover }: { d: DayOut; cover?: boolean }) {
  const [, setParams] = useSearchParams()
  const parts = [hours(d), roomName(d.room), d.for_day !== d.date && `This is the class of ${longDay(d.for_day)}`, d.substitute && !cover && `${d.substitute} takes this class`].filter(Boolean)
  return (
    <>
      {d.classes.length > 1 && !cover && (
        <div className="tabs" role="tablist" aria-label="Classes of this day">
          {d.classes.map((c) => <button key={c.for_day} type="button" role="tab" aria-selected={c.for_day === d.for_day} className={c.for_day === d.for_day ? 'active' : ''} onClick={() => setParams({ date: d.date, for: c.for_day })}>{hours(c) || `Class of ${day(c.for_day)}`}{c.saved && ' (taken)'}</button>)}
        </div>
      )}
      {parts.length > 0 && <p className="mute class-of-day">{parts.join('. ')}</p>}
    </>
  )
}

/** Only the admin can open a class of a planned session. */
const NotStarted = ({ name }: { name: string }) => (
  <Note kind="warn"><b>{name} has not started yet.</b> You can take attendance, but students and teachers can’t see this class or its attendance. Start the session under <Link to="/courses?tab=sessions">Courses, Sessions</Link>.</Note>
)

export function PickDate({ value, max, onPick }: { value: string; max?: string; onPick: (v: string) => void }) {
  const ref = useRef<HTMLInputElement>(null)
  return (
    <span className="pick-date">
      <Button icon="check" onClick={() => { try { ref.current!.showPicker() } catch { ref.current!.focus() } }}>Pick a date</Button>
      <input ref={ref} type="date" aria-label="Date" value={value} max={max} tabIndex={-1} onChange={(e) => e.target.value && onPick(e.target.value)} />
    </span>
  )
}

function DaySheet({ d, isToday, cover }: { d: DayOut; isToday: boolean; cover?: boolean }) {
  const base = `/offerings/${d.offering_id}/attendance`
  const saved = () => Object.fromEntries(d.students.filter((s) => s.status).map((s) => [s.student_id, s.status!])) as Record<number, P>
  const open = (s: DayOut['students'][number]) => d.can_edit && s.enrolled && !s.correction?.locked
  // approved leave and not marked yet: A is chosen already, and the teacher can change it
  const ready = (): Record<number, P> => ({ ...saved(), ...Object.fromEntries(d.students.filter((s) => s.on_leave && !s.status && open(s)).map((s) => [s.student_id, 'A' as P])) })
  const [marks, setMarks] = useState(ready)
  useEffect(() => { setMarks(ready()) }, [d.updated_at])
  const roster = d.students.filter((s) => s.enrolled)
  const differs = (from: Record<number, P>) => d.students.some((s) => marks[s.student_id] !== from[s.student_id])
  const dirty = differs(ready()) // what this person changed
  useUnsaved(dirty)
  const left = roster.filter((s) => !marks[s.student_id]).length
  const count = (p: P) => d.students.filter((s) => marks[s.student_id] === p).length
  const save = useSave(
    () => api<DayOut>(`${base}/day`, { method: 'PUT', json: { date: d.date, for_day: d.for_day, records: roster.map((s) => ({ student_id: s.student_id, status: marks[s.student_id] })) } }),
    { again: [base, '/me/home', '/me/timetable', '/timetable', '/class-control'], done: 'Attendance saved' },
  )

  // the last five class days before this one, and how each student does so far
  const history = useGet<HistoryDay[]>(cover ? null : base).data
  const at = (h: { date: string; for_day: string }) => `${h.date} ${h.for_day}`
  const earlier = (history ?? []).filter((h) => h.counted && at(h) < at(d)).sort((a, b) => at(a).localeCompare(at(b))).slice(-5)
  const days = useQueries({ queries: earlier.map((h) => `${base}/day${query({ date: h.date, for_day: h.for_day })}`).map((x) => ({ queryKey: keyOf(x), queryFn: () => api<DayOut>(x), staleTime: 60_000 })) })
  const summary = useGet<SummaryOut>(cover ? null : `${base}/summary`).data
  const photo = (id: number) => summary?.students.find((s) => s.student_id === id)

  if (!d.students.length) return <Empty>No students are in this class yet. The college office enrols them.</Empty>
  return (
    <>
      <ClassOfDay d={d} cover={cover} />
      {d.reason && <Note>{d.reason}</Note>}
      {d.can_edit && d.students.some((s) => s.correction?.locked) && <Note>What the office or the head of program set stays. Ask that person if it is wrong.</Note>}
      <div className="day-bar">
        {roster.some(open) && <Button className="all-present" onClick={() => setMarks(Object.fromEntries(roster.map((s) => [s.student_id, !open(s) ? s.status! : s.on_leave ? 'A' : 'P'])) as Record<number, P>)}>{roster.some((s) => s.on_leave && open(s)) ? 'Mark the others present' : 'Mark everyone present'}</Button>}
        <span className="mute">{d.saved ? `Saved${d.taken_by ? ` by ${d.taken_by}` : ''}${d.updated_at ? `, ${whenIn(d.updated_at)}` : ''}` : d.can_edit ? 'Not taken yet' : ''}</span>
        <div className="counts" aria-live="polite">
          <span><b className="P-text">{count('P')}</b> present</span><span><b className="LP-text">{count('LP')}</b> late</span><span><b className="A-text">{count('A')}</b> absent</span>
          {d.can_edit && left > 0 && <span className="mute">{left} not marked</span>}
        </div>
        {d.can_edit && <Button kind="main" busy={save.isPending} disabled={left > 0 || !differs(saved())} onClick={() => save.mutate()}>Save attendance</Button>}
      </div>
      <div className="scroll">
        <table className="table attendance id-first">
          <thead>
            <tr>
              <th className="wide-only">ID</th><th>Student</th>
              {earlier.map((h) => <th key={at(h)} className="c wide-only earlier" title={longDay(h.date)}>{day(h.date).split(' ').slice(0, 2).join(' ')}</th>)}
              {!cover && <th className="wide-only" title="Days present, of the days taken">Present so far</th>}<th className="end">{isToday ? 'Today' : day(d.date)}</th>
            </tr>
          </thead>
          <tbody>
            {d.students.map((s) => {
              const total = photo(s.student_id)
              return (
                <tr key={s.student_id}>
                  <td className="mute wide-only">{s.student_no}</td>
                  <td><div className="person"><Avatar person={{ id: s.student_id, full_name: s.full_name, photo_id: total?.photo_id }} size={34} /><div>{s.full_name}{!s.enrolled ? <small>{leftText(s)}</small> : total && total.joined_on > summary!.session_start && <small>Joined {day(total.joined_on)}</small>}{s.on_leave && <small className="on-leave">Approved leave</small>}{s.correction && <small>Set by {s.correction.by}</small>}<small className="phone-only">{s.student_no}</small></div></div></td>
                  {earlier.map((h, i) => <td key={at(h)} className="c wide-only earlier"><Mark value={days[i]?.data?.students.find((y) => y.student_id === s.student_id)?.status ?? null} /></td>)}
                  {!cover && <td className="wide-only">{total && <SoFar s={total} />}</td>}
                  <td className="end">
                    {open(s) ? (
                      <span className="seg" role="radiogroup" aria-label={s.full_name}>
                        {CHOICES.map(([p, name]) => (
                          <button key={p} type="button" role="radio" aria-checked={marks[s.student_id] === p} aria-label={name} className={marks[s.student_id] === p ? `on ${p}` : ''}
                            onClick={() => setMarks({ ...marks, [s.student_id]: p })}>{p}</button>
                        ))}
                      </span>
                    ) : <Mark value={s.status} />}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {d.can_edit && dirty && <p className="unsaved"><Icon name="info" size={18} />These changes are not saved yet.</p>}
    </>
  )
}

export function AttendanceSummaryPage() {
  const { id } = useParams()
  const o = useGet<OfferingOut>(`/offerings/${id}`)
  const q = useGet<SummaryOut>(`/offerings/${id}/attendance/summary`)
  const history = useGet<HistoryDay[]>(`/offerings/${id}/attendance`)
  const exported = useSave(() => download(`/offerings/${id}/attendance/export`))
  return (
    <Load q={o}>
      {(c) => (
        <>
          <PageHead crumb={<Back to={`/classes/${id}/attendance`}>Attendance, {classTitle(c)}</Back>} title="Attendance summary"><Button busy={exported.isPending} onClick={() => exported.mutate()}>Export</Button></PageHead>
          <div className="split">
            <Load q={q}>
              {(s) => (
                <div className="scroll">
                  <table className="table id-first">
                    <thead><tr><th>ID</th><th>Student</th><th>Joined</th><th className="n">P</th><th className="n">LP</th><th className="n">A</th><th className="n">Present so far</th><th className="n">Of the session</th>{s.students.some((x) => x.marks !== null) && <th className="n">Marks of {num(s.rule.max_marks)}</th>}</tr></thead>
                    <tbody>
                      {s.students.map((x) => (
                        <tr key={x.student_id}>
                          <td className="mute">{x.student_no}</td>
                          <td><Person person={{ id: x.student_id, full_name: x.full_name, photo_id: x.photo_id }} to={x.enrolled || x.study_status !== 'studying' ? `/students/${x.student_id}` : undefined} sub={x.enrolled ? undefined : leftText(x)} /></td>
                          <td><Joined s={x} start={s.session_start} /></td>
                          <td className="n">{x.present}</td><td className="n">{x.late}{x.late_as_absent > 0 && <small>{x.late_as_absent} as absent</small>}</td><td className="n">{x.absent}</td>
                          <td className="n"><SoFar s={x} /></td><td className="n">{num(x.percent)}%</td>{x.marks !== null && <td className="n"><b>{num(x.marks)}</b></td>}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Load>
            <aside>
              <h2>Days taken</h2>
              <Load q={history}>
                {(days) => days.length === 0 ? <p className="mute">None yet.</p> : (
                  <ul className="lines">
                    {[...days].sort((a, b) => b.date.localeCompare(a.date) || b.for_day.localeCompare(a.for_day)).map((h) => (
                      <li key={`${h.date} ${h.for_day}`}><DayLink id={id!} h={h} /></li>
                    ))}
                  </ul>
                )}
              </Load>
              {q.data && <p className="mute">{many(q.data.total_days, 'day')} taken, of {many(q.data.session_days, 'class day')} in the session.</p>}
              {q.data && <p className="mute">“Of the session” counts every class day from the day the student joined until the last day. Present on all of them gives the full {num(q.data.rule.max_marks)} marks, so joining late costs nothing.</p>}
            </aside>
          </div>
        </>
      )}
    </Load>
  )
}
function DayLink({ id, h }: { id: string; h: HistoryDay }) {
  return <Link className="line" to={`/classes/${id}/attendance${query({ date: h.date, for: h.for_day === h.date ? null : h.for_day })}`}><b>{longDay(h.date)}</b><small>{h.for_day !== h.date && `Class of ${day(h.for_day)}. `}{!h.counted && 'Does not count: the class was cancelled or moved. '}{h.counts.P} present, {h.counts.LP} late, {h.counts.A} absent. {h.taken_by}</small></Link>
}
