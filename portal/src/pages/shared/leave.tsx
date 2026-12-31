/** The leave of employees: words, facts and the window to ask. Used by the employee, by HR and by who approves (Stage 16). */
import { useState, type FormEvent, type ReactNode } from 'react'
import { api } from '../../lib/api'
import { useAsk, useSave } from '../../lib/data'
import { day, dayMonth, fullDate, hours, isoDay, many, num, when } from '../../lib/format'
import type { LeaveBalance, LeaveClass, LeaveOut, LeavePlan, LeavePreview, LeaveSum } from '../../lib/types'
import { Area, Button, Dialog, Input, Note, Tag, useSettled } from '../../ui/kit'

export type LeaveKind = LeavePlan['kind']
export const LEAVE_KIND: Record<LeaveKind, string> = { paid: 'Paid leave', sick: 'Paid sick leave', unpaid: 'Leave with deduction' }
const PART = { day: '', first: ', first half', second: ', second half' }
const STATUS: Record<LeaveOut['status'], [string, 'warn' | 'good' | 'bad' | 'grey']> = {
  waiting: ['With HR', 'warn'], sent: ['Waiting for approval', 'warn'], approved: ['Approved', 'good'], refused: ['Refused', 'bad'], taken_back: ['Taken back', 'grey'],
}
export const LeaveStatus = ({ l }: { l: Pick<LeaveOut, 'status'> }) => <Tag kind={STATUS[l.status][1]}>{STATUS[l.status][0]}</Tag>

type Dates = Pick<LeaveOut, 'first_day' | 'last_day' | 'part'>
/** "4 Jan 2027 to 6 Jan 2027", "4 Jan 2027, first half" */
export const datesOf = (l: Dates, date: (d: string) => string = fullDate) => (l.first_day === l.last_day ? date(l.first_day) : `${date(l.first_day)} to ${date(l.last_day)}`) + PART[l.part]
export const daysText = (n: number) => n === 0 ? 'Not a working day' : `${num(n)} leave ${n === 1 || n === 0.5 ? 'day' : 'days'}`

/** "2.5 paid, 1.5 with deduction" */
export const splitText = (s: LeaveSum) => [s.paid > 0 && `${num(s.paid)} paid`, s.sick > 0 && `${num(s.sick)} paid as sick days`, s.unpaid > 0 && `${num(s.unpaid)} with deduction`].filter(Boolean).join(', ')
/** The kind in the list of leaves. Part time has none. */
export function kindText(l: LeaveOut): string {
  if (l.part_time) return 'Paid per class'
  const parts = [l.split.paid, l.split.sick, l.split.unpaid].filter((n) => n > 0).length
  return parts > 1 ? splitText(l.split) : l.kind ? LEAVE_KIND[l.kind] : l.asked_kind ? LEAVE_KIND[l.asked_kind] : '–'
}

/** The number cards of a leave year: what there is, what is used and what is left. */
export function Balance({ b }: { b: LeaveBalance }) {
  const card = (name: string, value: number, more?: ReactNode) => <div><dt>{name}</dt><dd>{num(value)}{more && <small> {more}</small>}</dd></div>
  return (
    <>
      <dl className="numbers">
        {card('Paid days this year', b.paid)}
        {card('Used', b.paid_used, b.paid_waiting > 0 && `+ ${num(b.paid_waiting)} waiting`)}
        {card('Left', b.paid_left)}
        {b.sick > 0 && card('Sick days left', b.sick_left, `of ${num(b.sick)}`)}
        {card('With deduction', b.unpaid)}
      </dl>
      <p className="mute year">The leave year goes from {fullDate(b.first)} to {fullDate(b.last)}.{b.sick === 0 && ' Sick days are a part of the paid days.'}</p>
    </>
  )
}

/** Everything about one leave, for HR and for who approves. */
export function LeaveFacts({ l, balances, children }: { l: LeaveOut; balances: LeaveBalance[]; children?: ReactNode }) {
  const rows: [string, ReactNode][] = [['Days', <>{datesOf(l)}<small>{daysText(l.days)}</small></>]]
  rows.push(['Reason', <span className="pre">{l.reason}</span>])
  if (!l.part_time && l.asked_kind) rows.push(['Asked for', LEAVE_KIND[l.asked_kind]])
  for (const b of balances) rows.push([balances.length > 1 ? `Paid days, year from ${dayMonth(b.first)}` : 'Paid days this year', `${num(b.paid_used)} used of ${num(b.paid)}, ${num(b.paid_left)} left${b.paid_waiting ? `, ${num(b.paid_waiting)} more wait for approval` : ''}`])
  if (l.status !== 'waiting' && !l.part_time && (l.split.paid || l.split.sick || l.split.unpaid)) rows.push([l.status === 'sent' ? 'HR proposes' : 'Decided', <b>{splitText(l.split)}</b>])
  if (l.extra_reason) rows.push(['More paid days than allowed, because', <span className="pre">{l.extra_reason}</span>])
  if (l.asked_by) rows.push(['Written by', `${l.asked_by}, for the employee`])
  if (l.checked_by) rows.push(['Checked by', <>{l.checked_by}, {when(l.checked_at!)}{l.note && <p className="pre">{l.note}</p>}</>])
  if (l.answered_at) rows.push(['Answer', <><LeaveStatus l={l} /> {l.answered_by}, {when(l.answered_at)}{l.answer && <p className="pre">{l.answer}</p>}</>])
  return (
    <>
      <dl className="facts request-facts">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {l.sent_late && <Note>Sent late: the first day was already over.</Note>}
      {l.part_time && <Note>Part time, paid per class. A class that is not taught is not paid, so there is no deduction.</Note>}
      {children}
    </>
  )
}

/** The classes of a teacher on these days, and who takes them. */
export function LeaveClasses({ list }: { list: LeaveClass[] }) {
  if (!list.length) return null
  return (
    <>
      <h3>{many(list.length, 'class', 'classes')} on these days</h3>
      <ul className="lines teaches">
        {list.map((c) => (
          <li key={`${c.offering_id} ${c.for_day}`}><b>{c.subject}, {c.section}</b><small>{day(c.day)}{c.start && `, ${hours(c)}`}. {c.substitute ? `${c.substitute} takes it` : 'Needs a substitute'}</small></li>
        ))}
      </ul>
    </>
  )
}

/** Choose the kind. Below each one: what it means for these days. */
export function KindChoice({ plans, value, onChange, asked }: { plans: LeavePlan[]; value: LeaveKind | null; onChange: (k: LeaveKind) => void; asked?: LeaveKind | null }) {
  return (
    <fieldset className="kinds">
      <legend>Kind of leave</legend>
      {plans.map((p) => (
        <label key={p.kind} className="check">
          <input type="radio" name="leave-kind" required checked={value === p.kind} onChange={() => onChange(p.kind)} />
          <span><b>{LEAVE_KIND[p.kind]}</b><small>{[p.kind === asked && 'Asked for this', p.kind !== 'unpaid' && !p.enough && (p.days.paid + p.days.sick === 0 ? 'No paid days are left' : splitText(p.days))].filter(Boolean).join('. ')}</small></span>
        </label>
      ))}
    </fieldset>
  )
}

const today = () => isoDay(new Date())
interface Boxes { first: string; last: string; part: LeaveOut['part']; setFirst: (v: string) => void; setLast: (v: string) => void; setPart: (v: LeaveOut['part']) => void }
export function DayBoxes({ first, last, part, setFirst, setLast, setPart }: Boxes) {
  return (
    <>
      <div className="seg text" role="radiogroup" aria-label="How long?">
        {([['day', 'Whole days'], ['first', 'First half of a day'], ['second', 'Second half']] as const).map(([v, name]) => (
          <button key={v} type="button" role="radio" aria-checked={part === v} className={part === v ? 'on' : ''} onClick={() => setPart(v)}>{name}</button>
        ))}
      </div>
      <div className="form-grid leave-days">
        <div className="half"><Input label={part === 'day' ? 'First day' : 'Day'} type="date" required value={first} onChange={(e) => { setFirst(e.target.value); if (last < e.target.value) setLast(e.target.value) }} /></div>
        {part === 'day' && <div className="half"><Input label="Last day" type="date" required min={first} value={last} onChange={(e) => setLast(e.target.value)} /></div>}
      </div>
    </>
  )
}

/** Days and half days, with the count of the server below. `path`: where the days are counted. */
export function useDays(path: string) {
  const [first, setFirst] = useState(today)
  const [last, setLast] = useState(today)
  const [part, setPart] = useState<LeaveOut['part']>('day')
  const body = { first_day: first, last_day: part === 'day' ? last : first, part }
  const settled = useSettled(first && last ? JSON.stringify(body) : '', 250)
  const count = useAsk<LeavePreview>(path, settled ? JSON.parse(settled) : null)
  const fresh = settled === JSON.stringify(body) && !!count.data
  const p = fresh ? count.data! : null
  const boxes = (
    <>
      <DayBoxes {...{ first, last, part, setFirst, setLast, setPart }} />
      {count.error ? <Note kind="bad">{count.error.message}</Note> : p && (p.problem ? <Note kind="warn">{p.problem}.</Note> : (
        <p className="leave-count" role="status"><b>{first === body.last_day ? day(first) : `${day(first)} to ${day(body.last_day)}`}: {daysText(p.days)}</b>
          <small>Free days and holidays are not counted.{p.classes > 0 && ` ${many(p.classes, 'class needs', 'classes need')} another teacher.`}{p.late && ' The first day is over, so it is marked “Sent late”.'}</small></p>
      ))}
    </>
  )
  return { body, boxes, preview: p, ready: !!p && !p.problem }
}

interface AskProps {
  /** Empty: I ask for myself. Otherwise HR writes it for this person. */
  employee?: { id: number; full_name: string }
  partTime: boolean
  onClose: () => void
}
export function AskLeave({ employee, partTime, onClose }: AskProps) {
  const days = useDays(employee ? `/employees/${employee.id}/leave/preview` : '/me/leave/preview')
  const [kind, setKind] = useState<LeaveKind | null>(null)
  const [reason, setReason] = useState(''), [extra, setExtra] = useState(''), [note, setNote] = useState('')
  const plan = days.preview?.plans.find((p) => p.kind === kind)
  const short = !!plan && !plan.enough
  const send = useSave(() => api(employee ? '/leave' : '/me/leave', { json: { ...days.body, kind: partTime ? null : kind, reason: reason.trim(), ...(employee && { employee_id: employee.id, extra_reason: (short && extra.trim()) || null, note: note.trim() || null }) } }), {
    again: ['/me/leave', '/leave', '/employees', '/leave-approvals', '/class-control'], quiet: true, then: onClose,
    done: employee ? 'Sent for approval' : 'Sent. You get a notification when it is answered',
  })
  const submit = (e: FormEvent) => { e.preventDefault(); send.mutate() }
  return (
    <Dialog title={employee ? `Write a leave for ${employee.full_name}` : 'Ask for leave'} onClose={() => !send.isPending && onClose()}>
      <form onSubmit={submit}>
        <p className="mute intro">{employee ? 'For example when somebody calls in the morning. It goes straight to the founder and management.' : 'First HR checks it, then the founder or management answers.'}</p>
        {days.boxes}
        {days.preview && days.preview.plans.length > 0 && <KindChoice plans={days.preview.plans} value={kind} onChange={setKind} />}
        {short && !employee && <Note kind="warn">Your paid days are not enough. {splitText(plan.days)}, if HR does not decide otherwise.</Note>}
        {short && employee && <Input label="Reason to allow more paid days" maxLength={500} value={extra} onChange={(e) => setExtra(e.target.value)} hint={`Empty: ${splitText(plan.days)}. The person who approves sees this reason`} />}
        <Area label="Reason" required rows={3} minLength={3} maxLength={1000} hint={employee ? undefined : 'HR and the person who approves read it. The admin and your students don’t.'} value={reason} onChange={(e) => setReason(e.target.value)} />
        {employee && <Input label="Note for the person who approves (you can leave it empty)" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />}
        {send.error && <Note kind="bad">{send.error.message}</Note>}
        <div className="dialog-actions"><Button disabled={send.isPending} onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={send.isPending} disabled={!days.ready}>{employee ? 'Send for approval' : 'Send'}</Button></div>
      </form>
    </Dialog>
  )
}
