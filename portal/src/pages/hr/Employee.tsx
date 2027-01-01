/** One employee on a full page: details and classes, the own week of a teacher, and the leave (Stage 16). HR changes, the others look. */
import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { isHr, seesEmployees } from '../../lib/access'
import { api, query } from '../../lib/api'
import { useGet, useOpened, useSave } from '../../lib/data'
import { fullDate, hm, isoDay, many, num, sectionName, weekdayNames } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { EmployeeFull, EmployeeLeaveOut, EmployeeTimesOut, LeavingOut, StaffDayOut, TemporaryPasswordOut, WeekOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { Icon } from '../../ui/icons'
import { Area, Avatar, Back, Button, Dialog, Empty, Input, Load, Note, TabButtons } from '../../ui/kit'
import { PasswordDialog, type Account } from '../admin/common'
import { AskLeave, Balance, datesOf, daysText, kindText, LeaveStatus } from '../shared/leave'
import { DetailGroups, Facts } from '../shared/Profile'
import { AnswerButtons, CorrectDialog, MonthOfTimes, TIMES } from '../shared/times'
import { WeekArrows, WeekGrid, sectionOf } from '../shared/Timetable'
import { EmployeeForm } from './EmployeeForm'
import { StateTag, workTime } from './Employees'
import { SalaryTab } from './SalaryTab'

const TAB = { overview: 'Overview', timetable: 'Timetable', times: 'Times', leave: 'Leave', salary: 'Salary' }

export default function EmployeePage() {
  const { id } = useParams()
  return <Employee key={id} id={Number(id)} />
}

function BackLink() {
  const go = useNavigate()
  const { state, key } = useLocation() as { state: { list?: string } | null; key: string }
  const me = useMe()
  if (state?.list !== undefined || key === 'default') return seesEmployees(me) ? <Back to={`/employees${state?.list ?? ''}`}>Employees</Back> : <Back to="/teachers">Teachers</Back>
  return <button type="button" className="back" onClick={() => go(-1)}><Icon name="left" size={16} />Back</button>
}

function Employee({ id }: { id: number }) {
  const [params, setParams] = useSearchParams()
  const { state } = useLocation()
  const q = useGet<EmployeeFull>(`/employees/${id}`)
  useOpened('employee', [id])
  return (
    <>
      <BackLink />
      <Load q={q} lines={8}>
        {(e) => {
          const wanted = params.get('tab') as keyof typeof TAB
          const tab = e.tabs.includes(wanted) ? wanted : 'overview'
          const work = [e.position ?? (e.kind === 'teacher' ? 'Teacher' : null), e.program ?? e.department, workTime(e.part_time)?.toLowerCase(), e.login_id].filter(Boolean).join(', ')
          return (
            <>
              <header className="student-top">
                <Avatar person={e} size={76} />
                <div><h1>{e.full_name}</h1><p className="mute">{work} <StateTag e={e} /></p></div>
                {e.may_change && <Tools e={e} />}
              </header>
              {e.state !== 'working' && <Note kind="warn">{e.state === 'left' ? `Left the college. The last day was ${fullDate(e.last_day!)}, and the login is closed.` : `Leaves the college. The last day is ${fullDate(e.last_day!)}, and then the login closes.`}{e.left_reason && ` Reason: ${e.left_reason}`}</Note>}
              <TabButtons value={tab} onChange={(v) => setParams(v === 'overview' ? {} : { tab: v }, { replace: true, state })} items={e.tabs.map((t) => [t, TAB[t]])} />
              {tab === 'overview' ? <Overview e={e} /> : tab === 'timetable' ? <Week id={id} /> : tab === 'times' ? <Times e={e} /> : tab === 'salary' ? <SalaryTab id={id} /> : <LeaveTab e={e} />}
            </>
          )
        }}
      </Load>
    </>
  )
}

function Overview({ e }: { e: EmployeeFull }) {
  const hr = isHr(useMe())
  const seesPaid = e.tabs.includes('leave')
  return (
    <>
      {hr && e.missing.length > 0 && e.state !== 'left' && <Note>Still missing: {e.missing.join(', ')}.</Note>}
      <div className="split">
        <section className="block"><h2>Details</h2><DetailGroups groups={e.details} /></section>
        <aside>
          <h2>Work</h2>
          <Facts rows={[
            ['Position', e.position], ['Department', e.department], ...(e.kind === 'teacher' ? [['Program', e.program] as [string, string | null]] : []), ['Time', workTime(e.part_time)],
            ['Working days', weekdayNames(e.weekdays ?? e.usual_weekdays)], ...(e.part_time ? [] : [['Work hours', `${hm(e.work_start ?? e.usual_start)} to ${hm(e.work_end ?? e.usual_end)}`] as [string, string]]), ['First day', e.first_day && fullDate(e.first_day)], ...(seesPaid && !e.part_time ? [['Paid leave days', num(e.paid_days ?? e.college_paid_days)] as [string, string]] : []),
          ]} />
          {e.kind === 'teacher' && (
            <>
              <h2>Classes</h2>
              {e.classes.length === 0 ? <p className="mute">No classes in this session.</p> : <ul className="lines teaches">{e.classes.map((o) => <li key={o.id}><b>{o.subject.name}</b><small>{sectionName(o)}, {o.academic_session.name}</small></li>)}</ul>}
            </>
          )}
        </aside>
      </div>
    </>
  )
}

function Week({ id }: { id: number }) {
  const [params, setParams] = useSearchParams()
  const { state } = useLocation()
  const q = useGet<WeekOut>(`/employees/${id}/timetable${query({ day: params.get('day') })}`, { keep: true })
  return (
    <Load q={q} lines={8}>
      {(w) => (
        <>
          <WeekArrows w={w} onDay={(d) => setParams({ tab: 'timetable', day: d }, { replace: true, state })} />
          {w.classes.length === 0 && w.no_time.length === 0 ? <Empty>No classes in this week.</Empty> : <WeekGrid w={w} who="teacher" card={(_, inside, { onDay: _day, ...look }) => <div {...look}>{inside}</div>} />}
          {w.no_time.length > 0 && <Note>The time of {w.no_time.map((c) => `${c.subject.name}, ${sectionOf(c)}`).join('; ')} is not in the timetable yet.</Note>}
        </>
      )}
    </Load>
  )
}

/** Arrival times, one month at a time. HR corrects them; for people of HR the founder or management (Stage 17). */
function Times({ e }: { e: EmployeeFull }) {
  const [params, setParams] = useSearchParams()
  const { state } = useLocation()
  const confirm = useConfirm()
  const [writing, setWriting] = useState<StaffDayOut | null>(null)
  const q = useGet<EmployeeTimesOut>(`/employees/${e.id}/times${query({ month: params.get('month') })}`, { keep: true })
  const undo = useSave((d: string) => api(`/employees/${e.id}/times/${d}/undo`, { method: 'POST' }), { again: TIMES, done: 'Taken back' })
  const reopen = useSave((id: number) => api(`/time-requests/${id}/reopen`, { method: 'POST' }), { again: TIMES, done: 'It waits for an answer again' })
  const forget = useSave(() => api(`/employees/${e.id}/phone`, { method: 'DELETE' }), { again: TIMES, done: 'The next scan is remembered as the usual phone' })
  const askForget = async () => { if (await confirm({ title: 'Does this person have a new phone?', text: `The phone of the next scan is then the usual phone of ${e.full_name}.`, yes: 'Yes, a new phone' })) forget.mutate() }
  return (
    <Load q={q} lines={8}>
      {(m) => (
        <>
          <MonthOfTimes m={m} onMonth={(d) => setParams({ tab: 'times', month: d }, { replace: true, state })}
            tools={m.phone && <span className="usual-phone"><span className="mute">Usual phone: {m.phone.name}, since {fullDate(m.phone.since)}</span>{!m.why_not_correct && <Button small busy={forget.isPending} onClick={() => void askForget()}>New phone</Button>}</span>}>
            {(d) => d.may_correct && (d.request?.status === 'waiting' ? <AnswerButtons who={e} r={d.request} onOther={() => setWriting(d)} /> : (
              <div className="actions">{d.request?.status === 'refused' && <Button small busy={reopen.isPending} onClick={() => reopen.mutate(d.request!.id)}>Answer again</Button>}{d.typed_by && <Button small busy={undo.isPending && undo.variables === d.day} onClick={() => undo.mutate(d.day)}>Take back</Button>}<Button small onClick={() => setWriting(d)}>{d.arrived ? 'Correct' : 'Write the time'}</Button></div>
            ))}
          </MonthOfTimes>
          {m.why_not_correct && <p className="mute">{m.why_not_correct}.</p>}
          {writing && <CorrectDialog who={e} day={writing.day} arrived={writing.arrived} left={writing.left} request={writing.request} over={writing.day < isoDay(new Date())} onClose={() => setWriting(null)} />}
        </>
      )}
    </Load>
  )
}

function LeaveTab({ e }: { e: EmployeeFull }) {
  const me = useMe()
  const go = useNavigate()
  const hr = isHr(me)
  const [writing, setWriting] = useState(false)
  const q = useGet<EmployeeLeaveOut>(`/employees/${e.id}/leave`)
  return (
    <Load q={q}>
      {(d) => (
        <>
          {d.balance ? <Balance b={d.balance} /> : d.part_time && <Note>Part time, paid per class. A class that is not taught is not paid, so there are no paid leave days.</Note>}
          {hr && me.id !== e.id && e.state !== 'left' && <div className="tab-tools"><Button icon="edit" onClick={() => setWriting(true)}>Write a leave</Button></div>}
          {d.leaves.length === 0 ? <Empty>No leave yet.</Empty> : (
            <div className="scroll">
              <table className={hr ? 'table pick' : 'table'}>
                <thead><tr><th>Days</th><th>Used</th><th className="wide-only">Kind</th><th className="wide-only">Reason</th><th>State</th></tr></thead>
                <tbody>
                  {d.leaves.map((l) => (
                    <tr key={l.id} onClick={hr ? () => go(`/leave?open=${l.id}`) : undefined}>
                      <td>{hr ? <Link to={`/leave?open=${l.id}`} onClick={(x) => x.stopPropagation()}><b>{datesOf(l)}</b></Link> : <b>{datesOf(l)}</b>}</td>
                      <td>{daysText(l.days)}</td><td className="wide-only">{kindText(l)}</td><td className="wide-only call-text">{l.reason}</td><td><LeaveStatus l={l} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {writing && <AskLeave employee={e} partTime={d.part_time} onClose={() => setWriting(false)} />}
        </>
      )}
    </Load>
  )
}

// ---------- what HR can do ----------
function Tools({ e }: { e: EmployeeFull }) {
  const confirm = useConfirm()
  const [edit, setEdit] = useState(false), [leaving, setLeaving] = useState(false)
  const [account, setAccount] = useState<Account | null>(null)
  const password = useSave(() => api<TemporaryPasswordOut>(`/employees/${e.id}/new-password`, { method: 'POST' }), {
    again: ['/employees'], then: (r) => setAccount({ name: e.full_name, login: e.login_id, password: r.temporary_password, until: r.temporary_password_expires_at }),
  })
  const back = useSave(() => api(`/employees/${e.id}/back`, { method: 'POST' }), { again: ['/employees', '/admin/teachers', '/changes'], done: e.state === 'left' ? `${e.full_name} works here again, with the same ID and password` : `${e.full_name} stays at the college` })
  const askBack = async () => { if (await confirm({ title: `Bring ${e.full_name} back?`, text: e.state === 'left' ? 'The login opens again, with the same ID and password. Classes are not given back: the admin chooses the teachers.' : 'The last day is taken away again.', yes: 'Bring back' })) back.mutate() }
  const askPassword = async () => { if (await confirm({ title: 'Make a new first password?', text: `The first password that ${e.full_name} has now stops working.`, yes: 'Make a new one' })) password.mutate() }
  return (
    <div className="actions">
      {e.state !== 'working' && <Button kind="main" busy={back.isPending} onClick={() => void askBack()}>{e.state === 'left' ? 'Bring back' : 'Does not leave'}</Button>}
      {e.may_give_password && <Button icon="key" busy={password.isPending} onClick={() => void askPassword()}>New first password</Button>}
      {e.state === 'working' && <Button disabled={!!e.why_not_leave} title={e.why_not_leave ?? undefined} onClick={() => setLeaving(true)}>Left the college</Button>}
      <Button icon="edit" onClick={() => setEdit(true)}>Edit</Button>
      {edit && <EmployeeForm employee={e} onClose={() => setEdit(false)} />}
      {leaving && <LeftDialog e={e} onClose={() => setLeaving(false)} />}
      {account && <PasswordDialog account={account} onClose={() => setAccount(null)} />}
    </div>
  )
}

function LeftDialog({ e, onClose }: { e: EmployeeFull; onClose: () => void }) {
  const [day, setDay] = useState(isoDay(new Date())), [reason, setReason] = useState('')
  const q = useGet<LeavingOut>(day ? `/employees/${e.id}/leaving?last_day=${day}` : null, { keep: true })
  const save = useSave(() => api(`/employees/${e.id}/left`, { json: { last_day: day, reason: reason.trim() } }), { again: ['/employees', '/admin/teachers', '/changes'], quiet: true, done: 'Saved', then: onClose })
  return (
    <Dialog title={`${e.full_name} leaves the college`} onClose={onClose}>
      <form onSubmit={(x) => { x.preventDefault(); save.mutate() }}>
        <p className="mute intro">All records stay, and you can bring the person back with the same ID.</p>
        <Input label="Last day" type="date" required value={day} onChange={(x) => setDay(x.target.value)} hint={q.data ? (q.data.closes_now ? 'This day is over, so the login closes at once' : 'The login closes after this day') : undefined} />
        <Area label="Reason" required rows={2} minLength={3} maxLength={500} value={reason} onChange={(x) => setReason(x.target.value)} />
        {!!q.data?.classes.length && <Note kind="warn"><b>{many(q.data.classes.length, 'class needs', 'classes need')} another teacher.</b> The admin gets a notification.<ul className="problems">{q.data.classes.map((o) => <li key={o.id}>{o.subject.name}, {sectionName(o)}, {o.academic_session.name}</li>)}</ul></Note>}
        {save.error && <Note kind="bad">{save.error.message}</Note>}
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={save.isPending}>Mark as left</Button></div>
      </form>
    </Dialog>
  )
}
