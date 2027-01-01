/** Salaries on the page Approvals: HR has sent them, the founder or management agrees or asks (Stage 18). */
import { useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../lib/api'
import { useGet, useOpened, useSave } from '../../lib/data'
import type { SalaryApprovalMonth, SalaryPerson } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FormDialog } from '../../ui/form'
import { Button, Empty, IconButton, Load, Note, PageHead, Person, TabButtons, Tag } from '../../ui/kit'
import { monthName, peopleText, Questions, rs, SALARY, SalaryLines, Special, StateTag, Steps, together } from '../shared/salary'

const agreeJson = (people: SalaryPerson[]) => ({ json: { slip_ids: people.map((p) => p.slip_id), total: together(people) } })

export function SalaryApprovals({ lists }: { lists: ReactNode }) {
  const [params, setParams] = useSearchParams()
  const answered = params.get('show') === 'answered', open = Number(params.get('open')) || null
  const go = (show: boolean, id: number | null) => setParams({ list: 'salary', ...(show && { show: 'answered' }), ...(id && { open: String(id) }) }, { replace: true })
  const q = useGet<SalaryApprovalMonth[]>(`/salary-approvals${answered ? '?answered=true' : ''}`, { every: 60_000 })
  const one = q.data?.flatMap((m) => m.people).find((p) => p.slip_id === open)
  useOpened('salary_approvals')
  return (
    <div className={one ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead title="Approvals" sub="Salaries that HR has sent. The special cases come first. One answer is enough." />
        {lists}
        <TabButtons value={answered ? 'answered' : 'waiting'} items={[['waiting', 'Waiting'], ['answered', 'Answered']]} onChange={(v) => go(v === 'answered', null)} />
        <Load q={q} lines={6}>
          {(months) => months.length === 0 ? <Empty>{answered ? 'Nothing answered yet.' : 'No salary is waiting for an answer.'}</Empty>
            : <>{months.map((m) => <Month key={m.month} m={m} answered={answered} open={open} onOpen={(id) => go(answered, id)} />)}</>}
        </Load>
      </div>
      {one && <aside className="panel roomy" aria-label="One salary"><Answer key={one.slip_id} p={one} onClose={() => go(answered, null)} /></aside>}
    </div>
  )
}

function Month({ m, answered, open, onOpen }: { m: SalaryApprovalMonth; answered: boolean; open: number | null; onOpen: (id: number) => void }) {
  const confirm = useConfirm()
  const mine = m.people.filter((p) => p.may_agree), undoable = m.people.filter((p) => p.may_undo_agree), special = m.people.filter((p) => p.special.length > 0).length
  const agree = useSave(() => api('/salary-approvals/agree', agreeJson(mine)), { again: SALARY, done: 'Agreed. HR gets a notification and can pay' })
  const undo = useSave(() => api('/salary-approvals/undo', { json: { slip_ids: undoable.map((p) => p.slip_id) } }), { again: SALARY, done: 'Taken back. They wait for an answer again' })
  const askAgree = async () => { if (await confirm({ title: `Agree to ${peopleText(mine.length)}?`, text: `${monthName(m.month)}, together ${rs(together(mine))}.${special ? ` ${peopleText(special)} with a special case: did you look at them?` : ''} You can take it back until it is paid.`, yes: 'Agree' })) agree.mutate() }
  const askUndo = async () => { if (await confirm({ title: `Take back your yes to ${peopleText(undoable.length)}?`, text: 'HR is told not to pay yet. The salaries wait for an answer again.', yes: 'Take back' })) undo.mutate() }
  return (
    <section className="block">
      <div className="block-head">
        <h2>{monthName(m.month)} <span className="mute">{peopleText(m.people.length)}, {rs(together(m.people))}</span></h2>
        {!answered && mine.length > 0 && <Button kind="main" icon="approve" busy={agree.isPending} onClick={() => void askAgree()}>Agree to {mine.length === 1 ? 'one' : `all ${mine.length}`}</Button>}
        {answered && undoable.length > 1 && <Button busy={undo.isPending} onClick={() => void askUndo()}>Take back {undoable.length}</Button>}
      </div>
      <div className="scroll">
        <table className="table pick salary-list">
          <thead><tr><th>Name</th><th className="wide-only">{answered ? 'Agreed by' : 'Please look at this'}</th>{answered && <th>State</th>}<th className="end">To pay</th></tr></thead>
          <tbody>
            {m.people.map((p) => (
              <tr key={p.slip_id} className={p.slip_id === open ? 'on' : ''} onClick={() => onOpen(p.slip_id!)}>
                <td><Person person={p.employee} sub={p.position ?? p.employee.login_id} />{!answered && p.special.length > 0 && <span className="phone-only"><Tag kind="warn">Special case</Tag></span>}</td>
                <td className="wide-only call-text">{answered ? p.agreed_by : p.special.map((s) => <small key={s}>{s}</small>)}</td>
                {answered && <td><StateTag p={p} /></td>}
                <td className="end"><button type="button" className="name money" aria-label={`Open the salary of ${p.employee.full_name}`}>{rs(p.total)}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function Answer({ p, onClose }: { p: SalaryPerson; onClose: () => void }) {
  const [asking, setAsking] = useState(false)
  const agree = useSave(() => api('/salary-approvals/agree', agreeJson([p])), { again: SALARY, done: 'Agreed. HR gets a notification and can pay' })
  const undo = useSave(() => api('/salary-approvals/undo', { json: { slip_ids: [p.slip_id] } }), { again: SALARY, done: 'Taken back. It waits for an answer again' })
  const ask = useSave<string>((question) => api(`/salary-approvals/${p.slip_id}/ask`, { json: { question } }), { again: SALARY, quiet: true, done: 'Asked. HR answers and sends this salary again' })
  return (
    <>
      <div className="panel-head"><div><h2>{monthName(p.month)}</h2><p><StateTag p={p} /></p></div><IconButton icon="x" label="Close details" onClick={onClose} /></div>
      <Person person={p.employee} sub={[p.position, p.department].filter(Boolean).join(', ') || p.employee.login_id} />
      <Special list={p.special} />
      <SalaryLines p={p} />
      <Questions list={p.questions} />
      <Steps p={p} />
      {p.why_not_agree && <Note kind="warn">{p.why_not_agree}.</Note>}
      <div className="panel-tools">
        {p.may_agree && <><Button kind="main" busy={agree.isPending} onClick={() => agree.mutate()}>Agree</Button><Button onClick={() => setAsking(true)}>Ask HR</Button></>}
        {p.may_undo_agree && <Button busy={undo.isPending} onClick={() => undo.mutate()}>Take the answer back</Button>}
      </div>
      {asking && <FormDialog title="Ask HR about this salary" save="Ask" onClose={() => setAsking(false)} intro="This person is taken out of the list. HR answers, corrects it when needed, and sends it again. The others are not stopped."
        fields={[{ name: 'question', label: 'Your question', type: 'area', required: true, maxLength: 500 }]} onSave={async (v) => { await ask.mutateAsync(String(v.question)); onClose() }} />}
    </>
  )
}
