/** Missing records: forgotten scans and classes without attendance, one month at a time (Stage 17). HR answers; for people of HR the founder or management. */
import { useState, type FormEvent, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, query } from '../../lib/api'
import { seesEmployees } from '../../lib/access'
import { useGet, useOpened, useSave } from '../../lib/data'
import { day, hours, isoDay, many } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { EmptyClass, MissingClass, MissingDay, MissingOut, TimeRequestOut, UserBrief } from '../../lib/types'
import { Area, Button, Dialog, Empty, Load, Note, PageHead, Person, Select } from '../../ui/kit'
import { AnswerButtons, askedAt, at, CorrectDialog, monthBefore, MonthArrows, requestText, TIMES } from '../shared/times'

interface Writing { who: UserBrief; day: string; request?: TimeRequestOut }
const classLine = (c: MissingClass) => `${c.subject}, ${c.section}${c.start ? `, ${hours(c)}` : ''}`

export default function MissingPage() {
  const [params, setParams] = useSearchParams()
  const q = useGet<MissingOut>(`/times/missing${query({ month: params.get('month') })}`, { every: 60_000, keep: true })
  const [writing, setWriting] = useState<Writing | null>(null)
  useOpened('missing')
  const month = (d: string) => setParams({ month: d }, { replace: true })
  return (
    <>
      <PageHead title="Missing records" sub="Forgotten scans, and classes without attendance. Ask the person, then write what is right." />
      <Load q={q} lines={8}>
        {(m) => (
          <>
            {m.asked.length > 0 && (
              <Part title="Forgot to scan, please answer" n={m.asked.length}>
                {m.asked.map(({ employee: e, request: r, scans, may_correct, why_not }) => (
                  <tr key={r.id}>
                    <td><Who e={e} /></td><td><b>{day(r.day)}</b><small>{requestText(r)}</small></td>
                    <td className="call-text">{r.reason}<small>{askedAt(r)}{scans.length > 0 && `. Scanned: ${scans.map(at).join(', ')}`}</small></td>
                    <td className="end">{may_correct ? <AnswerButtons who={e} r={r} onOther={() => setWriting({ who: e, day: r.day, request: r })} /> : <small className="mute">{why_not}</small>}</td>
                  </tr>
                ))}
              </Part>
            )}
            <div className="month-bar"><MonthArrows month={m.month} onMonth={month} /></div>
            {!m.since && <Note>Nobody has scanned at the college yet. The lists begin with the day of the first scan.</Note>}
            {m.before > 0 && <Note kind="warn">{many(m.before, 'record is', 'records are')} still open in the month before. <button type="button" className="link" onClick={() => month(monthBefore(m.month))}>Show them</button></Note>}
            {m.since && m.no_scan.length + m.taken.length + m.classes.length === 0 && <Empty>Nothing is missing in this month.</Empty>}
            {m.taken.length > 0 && <Part title="Attendance taken, but no scan" n={m.taken.length} hint="The teacher taught, so they were probably here.">{m.taken.map((d) => <DayRow key={`${d.employee.id} ${d.day}`} d={d} onWrite={setWriting} />)}</Part>}
            {m.no_scan.length > 0 && <Part title="No scan" n={m.no_scan.length} hint="A working day without a scan and without a leave.">{m.no_scan.map((d) => <DayRow key={`${d.employee.id} ${d.day}`} d={d} onWrite={setWriting} />)}</Part>}
            {m.classes.length > 0 && <Part title="Class without attendance" n={m.classes.length} hint="Nobody took the attendance, and the class was not cancelled.">{m.classes.map((c) => <ClassRow key={`${c.offering_id} ${c.for_day}`} c={c} />)}</Part>}
          </>
        )}
      </Load>
      {writing && <CorrectDialog who={writing.who} day={writing.day} request={writing.request} over={writing.day < isoDay(new Date())} onClose={() => setWriting(null)} />}
    </>
  )
}

/** Management with only the tick "Leave" may not open the page of an employee. */
function Who({ e }: { e: UserBrief }) {
  return <Person person={e} to={seesEmployees(useMe()) ? `/employees/${e.id}?tab=times` : undefined} sub={e.login_id} />
}

function Part({ title, n, hint, children }: { title: string; n: number; hint?: string; children: ReactNode }) {
  const list = Array.isArray(children) ? (children as ReactNode[]) : [children]
  const [all, setAll] = useState(false)
  return (
    <section className="block">
      <h2>{title} <span className="mute">{n}</span></h2>
      {hint && <p className="mute part-hint">{hint}</p>}
      <table className="table missing-rows"><tbody>{all ? list : list.slice(0, 20)}</tbody></table>
      {!all && list.length > 20 && <Button small onClick={() => setAll(true)}>Show all {n}</Button>}
    </section>
  )
}

function DayRow({ d, onWrite }: { d: MissingDay; onWrite: (w: Writing) => void }) {
  return (
    <tr>
      <td><Who e={d.employee} /></td><td><b>{day(d.day)}</b>{d.starts && <small>From {d.starts.slice(0, 5)}</small>}</td>
      <td className="call-text">{d.classes.map((c) => <span key={`${c.offering_id} ${c.for_day}`} className="class-line">{classLine(c)}</span>)}</td>
      <td className="end">{d.may_correct ? <Button small onClick={() => onWrite({ who: d.employee, day: d.day })}>Write the time</Button> : <small className="mute">{d.why_not}</small>}</td>
    </tr>
  )
}

function ClassRow({ c }: { c: EmptyClass }) {
  const [asking, setAsking] = useState(false)
  const undo = useSave(() => api('/classes-taught/undo', { json: { offering_id: c.offering_id, for_day: c.for_day } }), { again: TIMES, done: 'Taken back' })
  return (
    <tr>
      <td><b>{c.subject}</b><small>{c.section}</small></td><td><b>{day(c.day)}</b>{c.start && <small>{hours(c)}</small>}</td>
      <td className="call-text">{c.teachers.map((t) => t.full_name).join(', ')}
        {c.taught ? <small>{c.taught.teacher.full_name} taught it, confirmed by {c.taught.by}: {c.taught.reason}. The admin adds the attendance.</small> : !c.may_confirm && !c.why_not && <small>The teacher can add it until {day(c.until)}</small>}</td>
      <td className="end">{c.may_undo ? <Button small busy={undo.isPending} onClick={() => undo.mutate()}>Take back</Button> : c.may_confirm ? <Button small onClick={() => setAsking(true)}>It was taught</Button> : c.why_not && !c.taught && <small className="mute">{c.why_not}</small>}
        {asking && <TaughtDialog c={c} onClose={() => setAsking(false)} />}</td>
    </tr>
  )
}

function TaughtDialog({ c, onClose }: { c: EmptyClass; onClose: () => void }) {
  const [who, setWho] = useState(c.teachers.length === 1 ? String(c.teachers[0]!.id) : ''), [reason, setReason] = useState('')
  const save = useSave(() => api('/classes-taught', { json: { offering_id: c.offering_id, for_day: c.for_day, teacher_id: Number(who), reason: reason.trim() } }), { again: TIMES, quiet: true, done: 'Confirmed. The admin gets a notification to add the attendance', then: onClose })
  return (
    <Dialog title="This class was taught" onClose={onClose}>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
        <p className="mute intro">{classLine(c)}, on {day(c.day)}. The admin then adds the attendance of the students.</p>
        {c.teachers.length > 1 && <Select label="Who taught it?" required value={who} onChange={(e) => setWho(e.target.value)}><option value="">Choose</option>{c.teachers.map((t) => <option key={t.id} value={t.id}>{t.full_name}</option>)}</Select>}
        <Area label="Reason" required rows={2} minLength={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} hint="How do you know it? For example: the students of the section confirm it" />
        {save.error && <Note kind="bad">{save.error.message}</Note>}
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={save.isPending}>Confirm</Button></div>
      </form>
    </Dialog>
  )
}
