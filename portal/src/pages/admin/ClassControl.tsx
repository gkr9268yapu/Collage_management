/** Class control: the admin moves or cancels classes of a day, or lets another teacher take them. The founder looks.
 * Below: what still waits for a new day, and the record of every decision with its way back. */
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { isAdmin } from '../../lib/access'
import { api, query } from '../../lib/api'
import { useAsk, useGet, useSave } from '../../lib/data'
import { day as shortDay, hm, hours, isoDay, longDay, many, roomName, toDay, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { ControlDayOut, DecidedOut, DecisionOut, FreeDayOut, FreeTeacherOut, LeaveClassesOut, MeetingOut, PreviewOut, RecordOut, TimetableChoices, WaitingOut } from '../../lib/types'
import { Button, Check, Dialog, Empty, Filter, IconButton, Input, Load, Note, PageHead, Select, Tag, useSettled } from '../../ui/kit'
import { keyOfClass, otherDay, sectionOf } from '../shared/Timetable'

const AFTER = ['/class-control', '/timetable', '/me/timetable', '/me/home', '/announcements', '/offerings', '/changes', '/absent', '/leave']
type Kind = 'move' | 'substitute' | 'cancel' | 'usual'
const KIND = { move: ['warn', 'Moved'], cancel: ['bad', 'Cancelled'], substitute: ['good', 'Another teacher'] } as const

export default function ClassControlPage() {
  const admin = isAdmin(useMe())
  const [params, setParams] = useSearchParams()
  const [picked, setPicked] = useState(() => new Set(params.get('pick')?.split(',')))
  const [program, setProgram] = useState(''), [shift, setShift] = useState('')
  const top = useRef<HTMLDivElement>(null)
  const q = useGet<ControlDayOut>(`/class-control${query({ day: params.get('day') })}`, { keep: true })
  const hoursOf = useGet<TimetableChoices>('/timetable/choices').data?.hours ?? []
  const go = (day: string, pick: string[] = []) => { setPicked(new Set(pick)); setParams({ day }, { replace: true }) }
  const openClasses = (day: string, pick: string[]) => { go(day, pick); setProgram(''); setShift(''); top.current?.scrollIntoView?.({ behavior: 'smooth' }) }
  const shifts = [...new Set(hoursOf.map((h) => h.shift))]
  return (
    <div ref={top}>
      <PageHead title="Class control" sub={admin ? 'Choose a day and classes, then what happens with them. Everybody of these classes is told.' : 'Every change of a class: what, why, who and when'} />
      <OnLeave admin={admin} onChoose={openClasses} />
      <Load q={q} lines={8}>
        {(d) => {
          const programs = [...new Set(d.classes.map((m) => m.program))].sort()
          const inShift = hoursOf.filter((h) => h.shift === shift)
          const list = d.classes.filter((m) => (!programs.includes(program) || m.program === program) && (!inShift.length || inShift.some((h) => m.usual_start !== null && m.usual_start < h.end && m.usual_end! > h.start)))
          const chosen = list.filter((m) => picked.has(keyOfClass(m)))
          const toggle = (some: MeetingOut[]) => setPicked((old) => {
            const keys = some.map(keyOfClass), now = new Set(old)
            const off = keys.every((k) => old.has(k))
            keys.forEach((k) => (off ? now.delete(k) : now.add(k)))
            return now
          })
          return (
            <>
              <div className="filters">
                <DayFilter day={d.day} onDay={go} />
                {programs.length > 1 && <Filter label="Program" value={program} onChange={(e) => setProgram(e.target.value)}><option value="">All</option>{programs.map((p) => <option key={p}>{p}</option>)}</Filter>}
                {shifts.length > 1 && <Filter label="Time" value={shift} onChange={(e) => setShift(e.target.value)}><option value="">All day</option>{shifts.map((s) => <option key={s}>{s}</option>)}</Filter>}
                {d.day !== d.today && <Button small onClick={() => go(d.today)}>Today</Button>}
              </div>
              {d.holiday && <Note><b>{d.holiday}.</b> This day is a holiday of the session. {admin && 'You can give its classes a new day.'}</Note>}
              {list.length === 0 ? <Empty>No classes on {longDay(d.day)}.</Empty> : (
                <div className={admin ? 'split control' : undefined}>
                  <section className="block">
                    {admin && <Groups list={list} picked={picked} toggle={toggle} />}
                    <DayGrid list={list} day={d.day} picked={picked} toggle={admin ? toggle : undefined} />
                  </section>
                  {admin && <aside>{chosen.length ? <Decide key={chosen.map(keyOfClass).join()} classes={chosen} onDone={() => setPicked(new Set())} /> : <><h2>What happens?</h2><p className="mute">Choose classes first: one class, a whole section, a class time, a subject, or all of them.</p></>}</aside>}
                </div>
              )}
            </>
          )
        }}
      </Load>
      <Record admin={admin} onWaiting={(w) => openClasses(w.day, w.classes.map(keyOfClass))} />
    </div>
  )
}

/** Teachers on leave whose classes nobody takes yet (4.8), and leave that nobody has approved one day before the class (4.11). */
function OnLeave({ admin, onChoose }: { admin: boolean; onChoose: (day: string, pick: string[]) => void }) {
  const q = useGet<LeaveClassesOut[]>('/class-control/leaves', { every: 60_000 })
  const data = q.data
  if (data ? !data.length : !q.error) return null
  if (!data) return <section className="block on-leave"><h2>Teachers on leave</h2><Load q={q}>{() => null}</Load></section>
  return (
    <section className="block on-leave">
      <h2>Teachers on leave</h2>
      <p className="mute">These classes have nobody who takes them yet.</p>
      <table className="table"><tbody>
        {data.flatMap((l) => [...new Set(l.classes.map((m) => m.day!))].map((date) => {
          const some = l.classes.filter((m) => m.day === date)
          return (
            <tr key={`${l.leave_id} ${l.teacher.id} ${date}`}>
              <td><b>{l.teacher.full_name}</b><small>{l.confirmed ? 'On leave' : 'Has asked for leave'}{l.part !== 'day' && `, ${l.part} half of the day`}</small></td>
              <td><b>{longDay(date)}</b><small>{some.map((m) => `${m.subject.name}, ${sectionOf(m)}${m.start ? ` at ${hm(m.start)}` : ''}`).join('; ')}</small></td>
              <td>{!l.confirmed && <Tag kind="warn">Leave not confirmed</Tag>}</td>
              <td className="end">{admin && <Button small onClick={() => onChoose(date, some.map(keyOfClass))}>Choose {some.length === 1 ? 'this class' : `these ${some.length}`}</Button>}</td>
            </tr>
          )
        }))}
      </tbody></table>
    </section>
  )
}

function DayFilter({ day, onDay }: { day: string; onDay: (day: string) => void }) {
  const jump = (n: number) => { const d = toDay(day); d.setDate(d.getDate() + n); onDay(isoDay(d)) }
  return (
    <span className="week-arrows">
      <IconButton icon="left" label="The day before" onClick={() => jump(-1)} />
      <label className="filter"><span>{shortDay(day).split(' ')[0]}</span><input type="date" aria-label="Day" value={day} onChange={(e) => e.target.value && onDay(e.target.value)} /></label>
      <IconButton icon="right" label="The day after" onClick={() => jump(1)} />
    </span>
  )
}

// ---------- choosing ----------
interface Choosing { list: MeetingOut[]; picked: Set<string>; toggle: (some: MeetingOut[]) => void }
function Groups({ list, picked, toggle }: Choosing) {
  const subjects = new Map<string, MeetingOut[]>()
  for (const m of list) subjects.set(m.subject.name, [...(subjects.get(m.subject.name) ?? []), m])
  const chip = (name: string, some: MeetingOut[]) => {
    const on = some.every((m) => picked.has(keyOfClass(m)))
    return <button key={name} type="button" className={on ? 'chip on' : 'chip'} aria-pressed={on} onClick={() => toggle(some)}>{name}</button>
  }
  return <div className="chips" aria-label="Choose by subject">{chip('All classes', list)}{[...subjects].sort(([a], [b]) => a.localeCompare(b)).map(([name, some]) => chip(name, some))}</div>
}

/** Sections below each other, the times next to each other. A click on a title takes the whole row or column. */
function DayGrid({ list, day, picked, toggle }: Omit<Choosing, 'toggle'> & { day: string; toggle?: Choosing['toggle'] }) {
  // a class that went away stands at its old time, one that takes place at its real time
  const time = (m: MeetingOut) => (m.day === day ? hours(m) : hours({ start: m.usual_start, end: m.usual_end }))
  const slots = [...new Set(list.map(time))].sort((a, b) => (a || '99').localeCompare(b || '99'))
  const sections = [...new Map(list.map((m) => [m.section.id, sectionOf(m)]))].sort((a, b) => a[1].localeCompare(b[1]))
  const head = (label: ReactNode, some: MeetingOut[], name: string) => (toggle ? <button type="button" className="name" aria-label={`Choose ${name}`} onClick={() => toggle(some)}>{label}</button> : label)
  return (
    <div className="scroll">
      <table className="control-grid">
        <thead><tr><th>Section</th>{slots.map((s) => <th key={s}>{head(s || 'No time yet', list.filter((m) => time(m) === s), s || 'classes without a time')}</th>)}</tr></thead>
        <tbody>
          {sections.map(([id, name]) => (
            <tr key={id}>
              <th>{head(name, list.filter((m) => m.section.id === id), name)}</th>
              {slots.map((s) => (
                <td key={s}>
                  {list.filter((m) => m.section.id === id && time(m) === s).map((m) => {
                    const on = picked.has(keyOfClass(m)), inside = <OneCell m={m} day={day} />
                    return toggle ? <button key={keyOfClass(m)} type="button" className={`control-cell${on ? ' on' : ''}${m.day === day ? '' : ' off'}`} aria-pressed={on} onClick={() => toggle([m])}>{inside}</button>
                      : <div key={keyOfClass(m)} className={`control-cell${m.day === day ? '' : ' off'}`}>{inside}</div>
                  })}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function OneCell({ m, day }: { m: MeetingOut; day: string }) {
  const room = m.day === day ? m.room : m.usual_room
  return (
    <>
      <b>{m.subject.name}</b>
      <span>{[m.teachers.map((t) => t.full_name).join(', ') || 'No teacher yet', roomName(room)].filter(Boolean).join(', ')}</span>
      {m.saved && <span>Attendance taken</span>}
      {m.state === 'cancelled' ? <Tag kind="bad">Cancelled</Tag> : m.state === 'waits' ? <Tag kind="bad">Waits for a new day</Tag> : m.state === 'holiday' ? <Tag kind="grey">Holiday</Tag>
        : m.state === 'moved' && <Tag kind="warn">{!otherDay(m) ? 'Another time or room' : m.day === day ? `Moved from ${shortDay(m.for_day)}` : `Moved to ${shortDay(m.day!)}`}</Tag>}
      {m.substitute ? <Tag kind="good">{m.substitute.full_name} takes it</Tag> : m.leave && <Tag kind={m.leave === 'approved' ? 'bad' : 'warn'}>{m.leave === 'approved' ? 'Teacher on leave' : 'Leave not confirmed'}</Tag>}
    </>
  )
}

// ---------- deciding ----------
const Warnings = ({ list }: { list: string[] }) => list.length === 0 ? null : <Note kind="warn"><b>Please check</b><ul className="problems">{list.map((w) => <li key={w}>{w}</li>)}</ul></Note>

function Decide({ classes, onDone }: { classes: MeetingOut[]; onDone: () => void }) {
  const [kind, setKind] = useState<Kind>(classes.every((m) => m.leave && !m.substitute) ? 'substitute' : 'move') // a teacher on leave: somebody else takes it
  const [to, setTo] = useState<string | null>(null) // null: not touched, so the first free day; '': the day comes later
  const [other, setOther] = useState(false) // another time or room
  const [v, setV] = useState({ start: '', end: '', room: '', teacher: '', reason: '' })
  const set = (name: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [name]: e.target.value })
  const keys = useMemo(() => classes.map((m) => ({ offering_id: m.offering_id, for_day: m.for_day })), [classes])
  const start = other && v.start ? v.start : null
  const one = classes.length === 1, noTime = classes.some((m) => m.start === null)
  const changed = classes.some((m) => m.change_id || m.substitute)
  const days = useAsk<FreeDayOut[]>('/class-control/free-days', kind === 'move' ? { classes: keys, start } : null)
  const teachers = useAsk<FreeTeacherOut[]>('/class-control/free-teachers', kind === 'substitute' ? { classes: keys } : null)
  const best = days.data?.find((d) => !d.clashes && !d.holiday)?.date
  const day = to ?? best ?? ''
  const rooms = useGet<TimetableChoices>('/timetable/choices').data?.rooms ?? []

  const details = kind === 'move' ? { to_day: day || null, ...(day && other && { start, end: (one || noTime) && start && v.end ? v.end : null, room: v.room.trim() || null }) } : kind === 'substitute' ? { teacher_id: Number(v.teacher) } : {}
  const ready = kind === 'move' ? (to !== null || !days.isLoading) && !(other && v.start === '' && v.end !== '') : kind !== 'substitute' || v.teacher !== ''
  const body = { classes: keys, kind, ...details, reason: v.reason.trim() || null }
  const settled = useSettled(ready ? JSON.stringify(body) : '', 350)
  const check = useAsk<PreviewOut>('/class-control/preview', settled ? JSON.parse(settled) : null)
  const fresh = ready && settled === JSON.stringify(body) && !!check.data
  const save = useSave(() => api<DecidedOut>('/class-control', { json: { ...body, anyway: check.data!.warnings.length > 0 } }), {
    again: AFTER, done: (r) => (r.told ? `Saved. ${many(r.told, 'person', 'people')} got a notification` : 'Saved'), then: onDone,
  })
  const kinds: [Kind, string, string][] = [
    ['move', 'No class, move it', 'To any day and time of the session. The number of classes stays the same'],
    ['substitute', 'Another teacher takes it', 'Only on this day. They see the names and take the attendance'],
    ['cancel', 'No class, no new day', 'The subject then has one class less'],
    ...(changed ? [['usual', 'Back to normal', 'As in the timetable again'] as [Kind, string, string]] : []),
  ]
  const choose = (k: Kind) => { setKind(k); setTo(null) }
  return (
    <form className="decide" onSubmit={(e) => { e.preventDefault(); save.mutate(undefined, { onError: () => void check.refetch() }) }}>
      <div className="spread"><h2>{many(classes.length, 'class', 'classes')} chosen</h2><Button small kind="quiet" onClick={onDone}>Clear</Button></div>
      <fieldset>
        <legend>What happens?</legend>
        {kinds.map(([k, label, hint]) => <label key={k} className="check"><input type="radio" name="kind" checked={kind === k} onChange={() => choose(k)} /><span><b>{label}</b><small>{hint}</small></span></label>)}
      </fieldset>
      {kind === 'move' && (
        <>
          <Select label="New day" value={day} disabled={days.isLoading} onChange={(e) => setTo(e.target.value)}>
            <option value="">Choose the day later</option>
            {(days.data ?? []).map((d) => <option key={d.date} value={d.date}>{longDay(d.date)}{d.holiday ? `, holiday (${d.holiday})` : d.clashes ? `, ${many(d.clashes, 'clash', 'clashes')}` : `, free${d.date === best ? ' (first free day)' : ''}`}</option>)}
          </Select>
          {day !== '' && <Check label="Another time or room" checked={other} onChange={(e) => setOther(e.target.checked)} />}
          {day !== '' && other && (
            <div className="form-grid">
              <div className="half"><Input label={one ? 'Start' : 'Start of the first class'} type="time" value={v.start} onChange={set('start')} hint={one ? 'Empty: the same time' : 'The others keep their distance'} /></div>
              {(one || noTime) && <div className="half"><Input label="End" type="time" value={v.end} onChange={set('end')} hint={noTime ? 'Needed: no time in the timetable' : 'Empty: as long as usual'} /></div>}
              <div className="half"><Input label="Room" list="control-rooms" maxLength={40} value={v.room} onChange={set('room')} hint="Empty: the same room" /></div>
              <datalist id="control-rooms">{rooms.map((r) => <option key={r} value={r} />)}</datalist>
            </div>
          )}
        </>
      )}
      {kind === 'substitute' && (
        <Select label="Teacher" required value={v.teacher} onChange={set('teacher')} hint={teachers.error?.message}>
          <option value="">Choose a teacher</option>
          {(teachers.data ?? []).map((t) => <option key={t.teacher.id} value={t.teacher.id}>{t.teacher.full_name} ({t.teacher.login_id}){t.busy ? (t.busy.startsWith('Asked for leave') ? ', asked for leave on this day' : `, teaches ${t.busy}`) : ', free'}</option>)}
        </Select>
      )}
      <Input label={check.data && !check.data.needs_reason ? 'Reason (not needed)' : 'Reason'} required={check.data?.needs_reason ?? true} minLength={3} maxLength={300} value={v.reason} onChange={set('reason')} hint="It stands in the message" />
      {ready && check.error && <Note kind="bad">{check.error.message}</Note>}
      {ready && check.data && <Told p={check.data} />}
      <div className="actions left"><Button type="submit" kind={check.data?.warnings.length ? 'act' : 'main'} busy={save.isPending} disabled={!fresh}>{check.data?.warnings.length ? 'Save anyway' : 'Save'}</Button></div>
    </form>
  )
}

/** What the admin should know before saving, and the message that goes out. */
const Told = ({ p }: { p: PreviewOut }) => (
  <>
    <Warnings list={p.warnings} />
    {p.notes.length > 0 && <Note>{p.notes.map((n) => <p key={n}>{n}</p>)}</Note>}
    {p.message ? <details className="told"><summary>{p.messages === 1 ? 'Message to the class' : `Messages to ${p.messages} classes`}</summary><p className="pre">{p.message}</p>{p.messages > 1 && <p className="mute">Each class gets its own message like this one.</p>}</details>
      : <p className="mute">The session has not started, so nobody is told.</p>}
  </>
)

// ---------- what waits, and the record ----------
function Record({ admin, onWaiting }: { admin: boolean; onWaiting: (w: WaitingOut) => void }) {
  const [older, setOlder] = useState<number[]>([]) // the last decision of each page that is open
  const first = useGet<RecordOut>('/class-control/record')
  return (
    <Load q={first} lines={3}>
      {(r) => (
        <>
          {r.waiting.length > 0 && (
            <section className="block">
              <h2>Waiting for a new day</h2>
              <table className="table"><tbody>
                {r.waiting.map((w) => (
                  <tr key={`${w.day} ${w.holiday} ${w.reason}`}>
                    <td><b>{longDay(w.day)}</b><small>{w.holiday ? `Holiday: ${w.holiday}` : w.reason}</small></td>
                    <td>{many(w.classes.length, 'class', 'classes')}<small>{[...new Set(w.classes.map(sectionOf))].join(', ')}</small></td>
                    <td className="end">{admin && <Button small onClick={() => onWaiting(w)}>Decide</Button>}</td>
                  </tr>
                ))}
              </tbody></table>
            </section>
          )}
          <section className="block">
            <h2>Record of changes</h2>
            {r.decisions.length === 0 ? <p className="mute">No class was moved, cancelled or given to another teacher yet.</p> : (
              <ul className="decisions">
                {r.decisions.map((d) => <Decision key={d.id} d={d} admin={admin} />)}
                {older.map((id) => <Older key={id} before={id} admin={admin} />)}
              </ul>
            )}
            {r.more && <MoreButton last={older.at(-1) ?? r.decisions.at(-1)!.id} first={older.length === 0} onMore={(id) => setOlder([...older, id])} />}
          </section>
        </>
      )}
    </Load>
  )
}

const usePage = (before: number) => useGet<RecordOut>(`/class-control/record?before=${before}`)
function Older({ before, admin }: { before: number; admin: boolean }) {
  return <>{usePage(before).data?.decisions.map((d) => <Decision key={d.id} d={d} admin={admin} />)}</>
}
function MoreButton({ last, first, onMore }: { last: number; first: boolean; onMore: (id: number) => void }) {
  const page = useGet<RecordOut>(first ? null : `/class-control/record?before=${last}`).data
  const next = first ? last : page?.more ? page.decisions.at(-1)!.id : null
  return next === null ? null : <Button small onClick={() => onMore(next)}>Show older</Button>
}

function Decision({ d, admin }: { d: DecisionOut; admin: boolean }) {
  const [back, setBack] = useState(false)
  const open = d.classes.filter((c) => c.open).length
  const [kind, label] = KIND[d.kind]
  const days = new Set(d.classes.map((c) => c.to_day)), to = days.size === 1 ? d.classes[0]!.to_day : null
  return (
    <li>
      <details>
        <summary>
          <Tag kind={open ? kind : 'grey'}>{d.kind === 'move' && !to ? 'Moved, day later' : label}</Tag>
          <span><b>{d.classes.length === 1 ? `${d.classes[0]!.subject}, ${d.classes[0]!.section}` : many(d.classes.length, 'class', 'classes')}, {shortDay(d.day)}{d.kind === 'move' && to && ` to ${shortDay(to)}`}{d.kind === 'substitute' && `: ${d.classes[0]!.teacher}`}</b>
            <small>{d.reason && `${d.reason}. `}{d.made_by}, {whenIn(d.made_at)}{d.warned && '. Saved after a warning'}</small></span>
          {open < d.classes.length && <Tag kind="grey">{open ? `${d.classes.length - open} not valid any more` : 'Not valid any more'}</Tag>}
        </summary>
        <ul className="lines">
          {d.classes.map((c) => (
            <li key={c.change_id}><b>{c.subject}, {c.section}</b><small>{shortDay(c.for_day)}{c.to_day && ` to ${shortDay(c.to_day)}`}{c.start && `, ${hm(c.start)} to ${hm(c.end)}`}{c.room && `, ${roomName(c.room)}`}{c.teacher && `, ${c.teacher}`}{!c.open && `. ${c.end_reason ?? 'Taken back'} (${c.ended_by})`}</small></li>
          ))}
        </ul>
      </details>
      {admin && d.can_take_back && <Button small onClick={() => setBack(true)}>Take back</Button>}
      {back && <TakeBack d={d} onClose={() => setBack(false)} />}
    </li>
  )
}

function TakeBack({ d, onClose }: { d: DecisionOut; onClose: () => void }) {
  const open = d.classes.filter((c) => c.open)
  const [ids, setIds] = useState(() => open.map((c) => c.change_id))
  const [reason, setReason] = useState('')
  const path = `/class-control/${d.id}`
  const settled = useSettled(reason.trim(), 350)
  const check = useAsk<PreviewOut>(`${path}/preview-back`, ids.length ? { changes: ids, reason: settled || null } : null)
  const save = useSave(() => api<DecidedOut>(`${path}/take-back`, { json: { changes: ids, reason: reason.trim() || null, anyway: check.data!.warnings.length > 0 } }), {
    again: AFTER, done: (r) => (r.told ? `Taken back. ${many(r.told, 'person', 'people')} got a notification` : 'Taken back'), then: onClose,
  })
  useEffect(() => { if (!open.length) onClose() }, [open.length])
  return (
    <Dialog title="Take back this decision?" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(undefined, { onError: () => void check.refetch() }) }}>
        <p className="mute intro">These classes are as in the timetable again, and their students and teachers are told.</p>
        {open.length > 1 && <fieldset className="scroll short"><legend>Classes</legend>{open.map((c) => <Check key={c.change_id} label={`${c.subject}, ${c.section}, ${shortDay(c.for_day)}`} checked={ids.includes(c.change_id)} onChange={(e) => setIds(e.target.checked ? [...ids, c.change_id] : ids.filter((x) => x !== c.change_id))} />)}</fieldset>}
        <Input label="Reason" required minLength={3} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
        {check.error && <Note kind="bad">{check.error.message}</Note>}
        {check.data && ids.length > 0 && <Told p={check.data} />}
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind={check.data?.warnings.length ? 'act' : 'main'} busy={save.isPending} disabled={!ids.length || !check.data}>{check.data?.warnings.length ? 'Take back anyway' : 'Take back'}</Button></div>
      </form>
    </Dialog>
  )
}
