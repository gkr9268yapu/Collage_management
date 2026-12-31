/** The page Leave of HR: check what the employees ask for and send it on for approval, and see who is on leave (Stage 16). The founder looks. */
import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { isHr } from '../../lib/access'
import { api, query } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { dayMonth, many, num } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { EmployeesOut, LeaveBoard, LeaveFull, LeaveOut } from '../../lib/types'
import { Area, Button, Dialog, Empty, IconButton, Load, Note, PageHead, Person, SearchBox, TabButtons, useSettled } from '../../ui/kit'
import { AskLeave, datesOf, daysText, KindChoice, kindText, LeaveClasses, LeaveFacts, LeaveStatus, splitText, type LeaveKind } from '../shared/leave'
import { LeaveTable } from './LeaveList'

const AFTER = ['/leave', '/employees', '/leave-approvals', '/class-control', '/changes']

export default function LeavePage() {
  const hr = isHr(useMe())
  const [params, setParams] = useSearchParams()
  const answered = params.get('show') === 'answered'
  const open = Number(params.get('open')) || null
  const [writing, setWriting] = useState(false)
  const board = useGet<LeaveBoard>(answered ? null : '/leave', { every: 60_000 })
  const show = (id: number | null) => setParams({ ...(answered && { show: 'answered' }), ...(id && { open: String(id) }) }, { replace: true })
  return (
    <div className={open ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead title="Leave" sub={hr ? 'Check what the employees ask for, then send it on. The founder or management answers.' : 'Who is on leave, and what HR still has to check.'}>
          {hr && <Button icon="edit" onClick={() => setWriting(true)}>Write a leave</Button>}
        </PageHead>
        <TabButtons value={answered ? 'answered' : 'now'} items={[['now', 'Now'], ['answered', 'Answered']]} onChange={(v) => setParams(v === 'now' ? {} : { show: v }, { replace: true })} />
        {answered ? <LeaveTable path="/leave/answered" open={open} onOpen={show} none="Nothing answered yet." /> : (
          <Load q={board} lines={7}>
            {(b) => (
              <>
                <Part title="Check these" list={b.check} none="Nothing to check." open={open} onOpen={show} />
                <Part title="On leave now" list={b.now} none="Nobody is on leave today." open={open} onOpen={show} />
                {b.coming.length > 0 && <Part title="Approved, comes later" list={b.coming} none="" open={open} onOpen={show} />}
                <Part title="Waiting for approval" list={b.sent} none="Nothing waits for the founder or management." open={open} onOpen={show} />
              </>
            )}
          </Load>
        )}
      </div>
      {open && <aside className="panel roomy" aria-label="One leave"><Details key={open} id={open} onClose={() => show(null)} /></aside>}
      {writing && <WriteLeave onClose={() => setWriting(false)} />}
    </div>
  )
}

function Part({ title, list, none, open, onOpen }: { title: string; list: LeaveOut[]; none: string; open: number | null; onOpen: (id: number) => void }) {
  return (
    <section className="block">
      <h2>{title} {list.length > 0 && <span className="mute">{list.length}</span>}</h2>
      {list.length === 0 ? <p className="mute">{none}</p> : (
        <table className="table pick leave-rows"><tbody>
          {list.map((l) => (
            <tr key={l.id} className={l.id === open ? 'on' : ''} onClick={() => onOpen(l.id)}>
              <td><Person person={l.employee} sub={l.position ?? l.employee.login_id} /></td>
              <td><button type="button" className="name" aria-label={`Open the leave of ${l.employee.full_name}, ${datesOf(l, dayMonth)}`}>{datesOf(l, dayMonth)}</button><small>{daysText(l.days)}</small></td>
              <td className="wide-only">{kindText(l)}</td>
            </tr>
          ))}
        </tbody></table>
      )}
    </section>
  )
}

function Details({ id, onClose }: { id: number; onClose: () => void }) {
  const q = useGet<LeaveFull>(`/leave/${id}`)
  const undo = useSave(() => api(`/leave/${id}/undo`, { method: 'POST' }), { again: AFTER, done: 'Taken back. It is not waiting for approval any more' })
  return (
    <>
      <Load q={q}>
        {(l) => (
          <>
            <div className="panel-head"><div><h2>Leave, {datesOf(l, dayMonth)}</h2><p><LeaveStatus l={l} /></p></div><IconButton icon="x" label="Close details" onClick={onClose} /></div>
            <Person person={l.employee} to={`/employees/${l.employee.id}?tab=leave`} sub={[l.position, l.part_time ? 'part time' : 'full time'].filter(Boolean).join(', ')} />
            <LeaveFacts l={l} balances={l.balances} />
            {l.may_check && <CheckIt l={l} />}
            <LeaveClasses list={l.classes} />
            {l.status === 'waiting' && !l.may_check && <Note>HR checks this first.</Note>}
            {l.status === 'taken_back' && <Note>This leave was taken back.</Note>}
            {l.may_undo_check && <div className="panel-tools"><p className="mute">{l.asked_by ? 'You can take it back while nobody has answered. It then goes away.' : 'You can take it back while nobody has answered, and check it again.'}</p><Button busy={undo.isPending} onClick={() => undo.mutate()}>Undo: not for approval yet</Button></div>}
          </>
        )}
      </Load>
      {q.error && !q.data && <Button onClick={onClose}>Close</Button>}
    </>
  )
}

/** HR chooses the kind and sends it on. HR does not refuse (6.9). */
function CheckIt({ l }: { l: LeaveFull }) {
  // no paid days left: with deduction is chosen (6.3)
  const wanted = l.plans.find((p) => p.kind === l.asked_kind)
  const [kind, setKind] = useState<LeaveKind | null>(l.part_time ? null : wanted && wanted.days.paid + wanted.days.sick === 0 ? 'unpaid' : l.asked_kind)
  const [extra, setExtra] = useState(''), [note, setNote] = useState('')
  const plan = l.plans.find((p) => p.kind === kind)
  const short = !!plan && !plan.enough
  const allowed = l.balances[0] && num(plan?.kind === 'sick' ? l.balances[0].sick : l.balances[0].paid)
  const none = short && plan.days.paid + plan.days.sick === 0
  const send = useSave(() => api(`/leave/${l.id}/send`, { json: { kind, extra_reason: (short && extra.trim()) || null, note: note.trim() || null } }), { again: AFTER, quiet: true, done: 'Sent for approval' })
  const submit = (e: FormEvent) => { e.preventDefault(); send.mutate() }
  return (
    <form onSubmit={submit} className="check-leave">
      {l.plans.length > 0 && <KindChoice plans={l.plans} value={kind} onChange={setKind} asked={l.asked_kind} />}
      {short && <Note kind="warn">{none ? `All ${allowed} paid days are used.` : `Not enough paid days are left: ${splitText(plan.days)}.`} More paid days need a reason.</Note>}
      {short && <Area label={`Reason to allow more than ${allowed} paid days`} rows={2} required={none} minLength={3} maxLength={500} value={extra} onChange={(e) => setExtra(e.target.value)} hint={none ? 'The person who approves sees this reason' : `Empty: ${splitText(plan.days)}. The person who approves sees this reason`} />}
      <Area label="Note for the person who approves (you can leave it empty)" rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
      {send.error && <Note kind="bad">{send.error.message}</Note>}
      <Button type="submit" kind="main" busy={send.isPending}>Send for approval</Button>
    </form>
  )
}

/** First the person, then the same window as the employee has. */
function WriteLeave({ onClose }: { onClose: () => void }) {
  const me = useMe()
  const [find, setFind] = useState('')
  const [who, setWho] = useState<EmployeesOut['employees'][number] | null>(null)
  const search = useSettled(find.trim())
  const q = useGet<EmployeesOut>(`/employees${query({ search, limit: 20 })}`, { keep: true })
  if (who) return <AskLeave employee={who} partTime={!!who.part_time} onClose={onClose} />
  return (
    <Dialog title="Write a leave" onClose={onClose}>
      <p className="mute intro">Who is on leave? For your own leave, use the page <Link to="/my-leave">My leave</Link>.</p>
      <SearchBox value={find} onChange={setFind} placeholder="Name or ID" />
      <Load q={q} lines={4}>
        {({ employees, total }) => {
          const list = employees.filter((e) => e.id !== me.id)
          return list.length === 0 ? <Empty>Nobody matches.</Empty> : (
            <div className="scroll short"><table className="table pick"><tbody>
              {list.map((e) => <tr key={e.id} onClick={() => setWho(e)}><td><button type="button" className="name">{e.full_name}</button><small>{e.position ?? (e.kind === 'teacher' ? 'Teacher' : 'Employee')}</small></td><td className="mute end">{e.login_id}</td></tr>)}
            </tbody></table>{total > employees.length && <p className="mute">And {many(total - employees.length, 'more person', 'more people')}. Write a part of the name.</p>}</div>
          )
        }}
      </Load>
    </Dialog>
  )
}
