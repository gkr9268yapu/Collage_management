/** Arrival times: words, the list of one month, and the windows to write a time (Stage 17). Used by the employee and by HR. */
import { useState, type FormEvent, type ReactNode } from 'react'
import { api } from '../../lib/api'
import { useSave } from '../../lib/data'
import { day, dayMonth, isoDay, many, num, toDay, when } from '../../lib/format'
import type { EmployeeTimesOut, StaffDayOut, TimeRequestOut, UserBrief } from '../../lib/types'
import { Area, Button, Check, Dialog, Empty, IconButton, Input, Note, Tag } from '../../ui/kit'

/** After every change of a time. */
export const TIMES = ['/me/times', '/times', '/employees', '/changes']
/** "2027-01-20T10:04:00" is the clock of the college, not UTC: "10:04" */
export const at = (s: string | null) => s?.slice(11, 16) ?? '–'
/** Of a person who works through the night, the next date is said. */
export const atOn = (s: string | null, d: string) => (s && s.slice(0, 10) !== d ? `${at(s)}, ${dayMonth(s.slice(0, 10))}` : at(s))
export const lateText = (minutes: number) => (minutes < 60 ? `${minutes} min late` : `${Math.floor(minutes / 60)} h${minutes % 60 ? ` ${minutes % 60} min` : ''} late`)
const HALF = { day: 'On leave', first: 'First half on leave', second: 'Second half on leave' }

export const requestText = (r: Pick<TimeRequestOut, 'arrived' | 'left' | 'day'>) => `${atOn(r.arrived, r.day)}${r.left ? ` to ${atOn(r.left, r.day)}` : ''}`

/** What this day is, in one or two tags. */
export function DayTags({ d }: { d: StaffDayOut }) {
  const main = {
    here: d.late !== null ? <Tag kind="warn">{lateText(d.late)}</Tag> : d.starts ? <Tag kind="good">On time</Tag> : <Tag kind="good">Here</Tag>,
    open: <Tag kind="grey">Not scanned yet</Tag>, missing: <Tag kind="bad">No scan</Tag>, absent: <Tag kind="bad">Was not here</Tag>,
    leave: <Tag>On leave</Tag>, holiday: <Tag kind="grey">{d.holiday ?? 'Holiday'}</Tag>, free: <Tag kind="grey">Free day</Tag>,
  }[d.state]
  return (
    <span className="tags">
      {main}
      {d.leave && d.state !== 'leave' && <Tag>{HALF[d.leave]}</Tag>}
      {d.other_phone && <Tag kind="warn">Other phone</Tag>}
      {d.request?.status === 'waiting' && <Tag kind="warn">Correction asked</Tag>}
    </span>
  )
}

/** Below the tags: who wrote it and why, and what was really scanned. */
export function DayNotes({ d }: { d: StaffDayOut }) {
  const r = d.request
  const lines: ReactNode[] = []
  if (d.typed_by) lines.push(<>Written by {d.typed_by}: {d.reason}{d.state !== 'absent' && ` ${d.scans.length ? `(scanned ${d.scans.map((s) => atOn(s, d.day)).join(', ')})` : '(no scan)'}`}</>)
  if (r?.status === 'waiting') lines.push(<>Asked for {requestText(r)}: {r.reason}</>)
  if (r?.status === 'refused') lines.push(<>{requestText(r)} was not confirmed: {r.answer}</>)
  return lines.length ? <div className="day-notes">{lines.map((l, i) => <small key={i}>{l}</small>)}</div> : null
}

const jumpFrom = (month: string, n: number) => { const d = toDay(month); d.setMonth(d.getMonth() + n); return isoDay(d) }
export const monthBefore = (month: string) => jumpFrom(month, -1)

export function MonthArrows({ month, onMonth }: { month: string; onMonth: (first: string) => void }) {
  const now = `${isoDay(new Date()).slice(0, 7)}-01`
  const jump = (n: number) => onMonth(jumpFrom(month, n))
  return (
    <span className="week-arrows">
      <IconButton icon="left" label="The month before" onClick={() => jump(-1)} />
      <b>{new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric' }).format(toDay(month))}</b>
      <IconButton icon="right" label="The month after" disabled={month >= now} onClick={() => jump(1)} />
      {month !== now && <Button small onClick={() => onMonth(now)}>This month</Button>}
    </span>
  )
}

/** The numbers and the days of one month. `more`: what can be done with a day. */
export function MonthOfTimes({ m, onMonth, tools, children }: { m: Omit<EmployeeTimesOut, 'phone' | 'why_not_correct'>; onMonth: (first: string) => void; tools?: ReactNode; children: (d: StaffDayOut) => ReactNode }) {
  const t = m.total
  // free days without anything are not worth a line
  const days = m.days.filter((d) => d.state !== 'free' || d.scans.length > 0 || d.request)
  return (
    <>
      <div className="month-bar"><MonthArrows month={m.month} onMonth={onMonth} />{tools}</div>
      <dl className="numbers">
        <div><dt>Days here</dt><dd>{t.here}</dd></div>
        <div><dt>Late</dt><dd>{t.late}{t.late > 0 && <small> {t.late === 1 ? 'day' : 'days'}, {t.late_minutes} min</small>}</dd></div>
        <div><dt>No scan</dt><dd>{t.missing}</dd></div>
        <div><dt>Was not here</dt><dd>{t.absent}</dd></div>
        <div><dt>On leave</dt><dd>{num(t.leave)}</dd></div>
      </dl>
      <p className="mute year">{m.part_time ? 'Part time, paid per class. The scan is only a record, so there is no late mark.' : `The work is from ${m.starts.slice(0, 5)} to ${m.ends.slice(0, 5)}. Up to ${many(m.allowed, 'minute')} later is still on time.`}{m.since ? m.since > m.month && ` The college began to scan on ${day(m.since)}.` : ' Nobody has scanned at the college yet.'}</p>
      {days.length === 0 ? <Empty>No working days in this month yet.</Empty> : (
        <div className="scroll">
          <table className="table times">
            <thead><tr><th>Day</th><th>Arrived</th><th>Left</th><th>State</th><th /></tr></thead>
            <tbody>{days.map((d) => (
              <tr key={d.day}>
                <td><b className="nowrap">{day(d.day)}</b></td><td>{atOn(d.arrived, d.day)}</td><td>{atOn(d.left, d.day)}</td>
                <td><DayTags d={d} /><DayNotes d={d} /></td><td className="end">{children(d)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </>
  )
}

function Clocks({ arrived, left, onArrived, onLeft }: { arrived: string; left: string; onArrived: (v: string) => void; onLeft: (v: string) => void }) {
  return (
    <>
      <div className="half"><Input label="Arrived" type="time" required value={arrived} onChange={(e) => onArrived(e.target.value)} /></div>
      <div className="half"><Input label="Left (you can leave it empty)" type="time" value={left} onChange={(e) => onLeft(e.target.value)} /></div>
    </>
  )
}
const box = (s: string | null | undefined) => (s ? s.slice(11, 16) : '')

/** "I forgot to scan." */
export function ForgotDialog({ d, onClose }: { d?: StaffDayOut; onClose: () => void }) {
  const [on, setOn] = useState(d?.day ?? isoDay(new Date()))
  const [arrived, setArrived] = useState(box(d?.arrived) || (d?.starts?.slice(0, 5) ?? '')), [left, setLeft] = useState(box(d?.left)), [reason, setReason] = useState('')
  const send = useSave(() => api('/me/times/requests', { json: { day: on, arrived, left: left || null, reason: reason.trim() } }), { again: TIMES, quiet: true, done: 'Sent. You get a notification when it is answered', then: onClose })
  return (
    <Dialog title="I forgot to scan" onClose={onClose}>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); send.mutate() }}>
        <p className="mute intro">The time counts as soon as it is confirmed.</p>
        <div className="form-grid">
          {!d && <Input label="Day" type="date" required max={isoDay(new Date())} value={on} onChange={(e) => setOn(e.target.value)} />}
          {d && <p><b>{day(d.day)}</b></p>}
          <Clocks {...{ arrived, left }} onArrived={setArrived} onLeft={setLeft} />
        </div>
        <Area label="Reason" required rows={2} minLength={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} hint="For example: the phone was empty" />
        {send.error && <Note kind="bad">{send.error.message}</Note>}
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={send.isPending}>Send</Button></div>
      </form>
    </Dialog>
  )
}

interface CorrectProps {
  who: UserBrief
  day: string
  arrived?: string | null
  left?: string | null
  request?: TimeRequestOut | null
  /** A day that is over can also be "was not here". */
  over: boolean
  onClose: () => void
}
/** HR writes the time of a day. The scans stay visible, and it can be taken back. */
export function CorrectDialog({ who, day: on, arrived: a, left: l, request, over, onClose }: CorrectProps) {
  const asked = request?.status === 'waiting' ? request : null
  const [arrived, setArrived] = useState(box(asked?.arrived ?? a)), [left, setLeft] = useState(box(asked?.left ?? l))
  const [absent, setAbsent] = useState(false), [reason, setReason] = useState('')
  const save = useSave(() => api(`/employees/${who.id}/times/${on}`, { method: 'PUT', json: absent ? { absent, reason: reason.trim() } : { arrived, left: left || null, reason: reason.trim() } }), { again: TIMES, quiet: true, done: 'Saved', then: onClose })
  return (
    <Dialog title={`${who.full_name}, ${day(on)}`} onClose={onClose}>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
        <p className="mute intro">{who.full_name} gets a notification and sees the reason. You can take it back later.</p>
        {asked && <Note>Asked for {requestText(asked)}: {asked.reason}</Note>}
        {over && <Check label="This person was not here" checked={absent} onChange={(e) => setAbsent(e.target.checked)} />}
        {!absent && <div className="form-grid"><Clocks {...{ arrived, left }} onArrived={setArrived} onLeft={setLeft} /></div>}
        <Area label="Reason" required rows={2} minLength={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} hint={absent ? 'For example: called, was ill, and did not ask for leave' : 'For example: the phone was empty, seen at the door'} />
        {save.error && <Note kind="bad">{save.error.message}</Note>}
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={save.isPending}>Save</Button></div>
      </form>
    </Dialog>
  )
}

/** Confirm, another time, or refuse. */
export function AnswerButtons({ who, r, onOther }: { who: UserBrief; r: TimeRequestOut; onOther: () => void }) {
  const [refusing, setRefusing] = useState(false), [text, setText] = useState('')
  const send = useSave((accept: boolean) => api(`/time-requests/${r.id}/answer`, { json: { accept, answer: accept ? null : text.trim() } }), { again: TIMES, done: (_, ok) => (ok ? 'Confirmed' : 'Refused'), then: () => setRefusing(false) })
  return (
    <div className="actions">
      <Button small kind="main" busy={send.isPending && !refusing} onClick={() => send.mutate(true)}>Confirm</Button>
      <Button small onClick={onOther}>Other time</Button>
      <Button small onClick={() => setRefusing(true)}>Refuse</Button>
      {refusing && (
        <Dialog title={`Refuse the time of ${who.full_name}?`} onClose={() => setRefusing(false)} narrow>
          <form onSubmit={(e: FormEvent) => { e.preventDefault(); send.mutate(false) }}>
            <p className="mute intro">{day(r.day)}, {requestText(r)}. The person can ask again.</p>
            <Area label="Reason" required rows={2} minLength={3} maxLength={500} value={text} onChange={(e) => setText(e.target.value)} />
            <div className="dialog-actions"><Button onClick={() => setRefusing(false)}>Cancel</Button><Button type="submit" kind="main" busy={send.isPending}>Refuse</Button></div>
          </form>
        </Dialog>
      )}
    </div>
  )
}
export const askedAt = (r: TimeRequestOut) => `Sent ${when(r.asked_at)}`
