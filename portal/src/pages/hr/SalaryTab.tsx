/** The tab Salary of one employee: the amount, the lines of every month, the bank account and the months (Stage 18). */
import { useState, type FormEvent } from 'react'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import type { EmployeeSalaryOut, SalaryFixedOut, SalaryPerson, SalaryTermOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FormDialog } from '../../ui/form'
import { Button, Dialog, Input, Load, Note, Select } from '../../ui/kit'
import { monthName, monthOptions, money, PER, Questions, rs, SALARY, SalaryLines, Special, StateTag, Steps, thisMonth } from '../shared/salary'
import { Facts } from '../shared/Profile'

const KIND = { add: 'Addition', deduct: 'Deduction', tax: 'Tax' }
const lasts = (x: SalaryFixedOut) => x.last_month === x.first_month ? `Only ${monthName(x.first_month)}` : `From ${monthName(x.first_month)}${x.last_month ? ` to ${monthName(x.last_month)}` : ', every month'}`

export function SalaryTab({ id }: { id: number }) {
  const q = useGet<EmployeeSalaryOut>(`/employees/${id}/salary`)
  return <Load q={q} lines={8}>{(d) => <Salary d={d} />}</Load>
}

function Salary({ d }: { d: EmployeeSalaryOut }) {
  const confirm = useConfirm()
  const [open, setOpen] = useState<'term' | 'line' | 'account' | SalaryFixedOut | null>(null)
  const [shown, setShown] = useState<number | null>(null)
  const may = !d.why_not_change, url = `/employees/${d.employee.id}`
  const now = d.terms.find((t) => t.from_month <= thisMonth())
  const drop = useSave<string>((path) => api(path, { method: 'DELETE' }), { again: SALARY, done: 'Deleted' })
  const askDrop = async (title: string, path: string) => { if (await confirm({ title, text: 'HR can bring it back in the change history.', yes: 'Delete' })) drop.mutate(path) }
  const line = typeof open === 'object' ? open : null
  const one = d.months.find((m) => m.slip_id === shown)
  return (
    <>
      {d.why_not_change && <p className="mute">{d.why_not_change}.</p>}
      <div className="split">
        <div>
          <section className="block">
            <div className="block-head"><h2>Amount {now && <span className="mute">{rs(now.amount)} {PER[now.pay_kind]}</span>}</h2>{may && <Button small icon="edit" onClick={() => setOpen('term')}>{d.terms.length ? 'Write a new amount' : 'Write the amount'}</Button>}</div>
            {now && now.pay_kind !== d.pay_kind && <Note kind="warn">This person is paid {PER[d.pay_kind]} now. Please write a new amount.</Note>}
            {d.terms.length === 0 ? <p className="mute">No amount is written yet.</p> : (
              <table className="table"><tbody>
                {d.terms.map((t) => (
                  <tr key={t.id}>
                    <td><b>From {monthName(t.from_month)}</b>{t.rates.map((r) => <small key={r.subject_id}>{r.subject}: {money(r.amount)} a class</small>)}</td>
                    <td className="end money">{rs(t.amount)}<small>{PER[t.pay_kind]}</small></td>
                    {may && <td className="end">{t.may_delete && <Button small onClick={() => void askDrop(`Delete the amount from ${monthName(t.from_month)}?`, `${url}/salary/${t.id}`)}>Delete</Button>}</td>}
                  </tr>
                ))}
              </tbody></table>
            )}
          </section>
          <section className="block">
            <div className="block-head"><h2>Additions, deductions and tax</h2>{may && <Button small icon="plus" onClick={() => setOpen('line')}>Add a line</Button>}</div>
            {d.fixed.length === 0 ? <p className="mute">Nothing. For example an allowance or the tax of every month.</p> : (
              <table className="table"><tbody>
                {d.fixed.map((x) => (
                  <tr key={x.id} className={x.last_month && x.last_month < thisMonth() ? 'away' : undefined}>
                    <td><b>{x.name}</b><small>{KIND[x.kind]}. {lasts(x)}</small></td><td className="end money">{x.kind === 'add' ? rs(x.amount) : `− ${rs(x.amount)}`}</td>
                    {may && <td className="end"><div className="actions"><Button small onClick={() => setOpen(x)}>Change</Button>{x.may_delete && <Button small onClick={() => void askDrop(`Delete ${x.name}?`, `/salaries/lines/${x.id}`)}>Delete</Button>}</div></td>}
                  </tr>
                ))}
              </tbody></table>
            )}
          </section>
          <section className="block">
            <h2>Months</h2>
            {d.months.length === 0 ? <p className="mute">No salary was sent yet.</p> : (
              <table className="table pick"><tbody>
                {d.months.map((m) => (
                  <tr key={m.slip_id} onClick={() => setShown(m.slip_id)}><td><b>{monthName(m.month)}</b></td><td><StateTag p={m} /></td><td className="end"><button type="button" className="name money" aria-label={`Open ${monthName(m.month)}`}>{rs(m.total)}</button></td></tr>
                ))}
              </tbody></table>
            )}
          </section>
        </div>
        {d.shows_account && (
          <aside>
            <h2>Bank account</h2>
            {d.account ? <Facts rows={[['Bank', d.account.bank], ['Name', d.account.account_name], ['Number', d.account.account_number]]} /> : <p className="mute">Not written yet.</p>}
            {may && <div className="actions"><Button small icon="edit" onClick={() => setOpen('account')}>{d.account ? 'Change' : 'Write it'}</Button>{d.account && <Button small onClick={() => void askDrop('Delete the bank account?', `${url}/bank-account`)}>Delete</Button>}</div>}
          </aside>
        )}
      </div>
      {open === 'term' && <TermDialog d={d} last={d.terms[0]} onClose={() => setOpen(null)} />}
      {(open === 'line' || line) && <LineDialog d={d} x={line} onClose={() => setOpen(null)} />}
      {open === 'account' && <AccountDialog d={d} onClose={() => setOpen(null)} />}
      {one && <MonthDialog m={one} onClose={() => setShown(null)} />}
    </>
  )
}

const MonthDialog = ({ m, onClose }: { m: SalaryPerson; onClose: () => void }) => (
  <Dialog title={`${monthName(m.month)}, ${m.employee.full_name}`} onClose={onClose}><p><StateTag p={m} /></p><SalaryLines p={m} /><Special list={m.special} /><Questions list={m.questions} /><Steps p={m} /></Dialog>
)

const Later = ({ d, month }: { d: EmployeeSalaryOut; month: string }) => d.sent_until && month <= d.sent_until ? <Note kind="warn">The salary of {monthName(d.sent_until)} was sent already. Its numbers stay, and the difference comes as a correction into the next month.</Note> : null

/** A new amount from a month on. A part-time teacher can have another one for a subject. */
function TermDialog({ d, last, onClose }: { d: EmployeeSalaryOut; last?: SalaryTermOut; onClose: () => void }) {
  const fits = last?.pay_kind === d.pay_kind ? last : undefined
  const [month, setMonth] = useState(thisMonth()), [amount, setAmount] = useState(fits ? String(fits.amount) : '')
  const [rates, setRates] = useState<{ subject: string; amount: string }[]>(fits?.rates.map((r) => ({ subject: String(r.subject_id), amount: String(r.amount) })) ?? [])
  const save = useSave(() => api(`/employees/${d.employee.id}/salary`, { method: 'PUT', json: { from_month: month, amount: Number(amount), rates: rates.map((r) => ({ subject_id: Number(r.subject), amount: Number(r.amount) })) } }), { again: SALARY, quiet: true, done: 'Saved', then: onClose })
  const set = (i: number, change: Partial<{ subject: string; amount: string }>) => setRates(rates.map((r, n) => (n === i ? { ...r, ...change } : r)))
  return (
    <Dialog title={last ? 'Write a new amount' : 'Write the amount'} onClose={onClose}>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
        <p className="mute intro">{d.pay_kind === 'month' ? 'The basic salary of a month, before additions, deductions and tax.' : d.pay_kind === 'class' ? 'Part time: paid for each class that was taught.' : 'Part time: paid for each day worked.'} The founder sees a new amount as a special case in the list of the month. 0 means: no salary here.</p>
        <div className="form-grid">
          <div className="half"><Select label="From" value={month} onChange={(e) => setMonth(e.target.value)}>{monthOptions().map(([v, t]) => <option key={v} value={v}>{t}</option>)}</Select></div>
          <div className="half"><Input label={`Amount in Rs for ${PER[d.pay_kind]}`} type="number" required min={0} step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} /></div>
        </div>
        {d.pay_kind === 'class' && (
          <>
            {rates.map((r, i) => (
              <div key={i} className="rate-row">
                <Select label="Subject" required value={r.subject} onChange={(e) => set(i, { subject: e.target.value })}><option value="">Choose</option>{d.subjects.map((s) => <option key={s.id} value={s.id} disabled={rates.some((o, n) => n !== i && o.subject === String(s.id))}>{s.name} ({s.code})</option>)}</Select>
                <Input label="Rs for a class" type="number" required min={0} step="0.01" value={r.amount} onChange={(e) => set(i, { amount: e.target.value })} />
                <Button onClick={() => setRates(rates.filter((_, n) => n !== i))}>Remove</Button>
              </div>
            ))}
            <Button small icon="plus" onClick={() => setRates([...rates, { subject: '', amount: '' }])}>Another amount for one subject</Button>
          </>
        )}
        <Later d={d} month={month} />
        {save.error && <Note kind="bad">{save.error.message}</Note>}
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={save.isPending}>Save</Button></div>
      </form>
    </Dialog>
  )
}

function LineDialog({ d, x, onClose }: { d: EmployeeSalaryOut; x: SalaryFixedOut | null; onClose: () => void }) {
  const save = useSave<Record<string, string | boolean>>((v) => {
    const last = v.last === 'one' ? (x?.first_month ?? v.first) : v.last || null
    return x ? api(`/salaries/lines/${x.id}`, { method: 'PATCH', json: { ...(x.may_delete && { name: v.name, amount: Number(v.amount) }), last_month: last } })
      : api('/salaries/lines', { json: { user_ids: [d.employee.id], kind: v.kind, name: v.name, amount: Number(v.amount), first_month: v.first, last_month: last } })
  }, { again: SALARY, quiet: true, done: 'Saved' })
  const last = !x || x.last_month === null ? '' : x.last_month === x.first_month ? 'one' : x.last_month
  const months = monthOptions().filter(([v]) => !x || v > x.first_month)
  if (x?.last_month && last !== 'one' && !months.some(([v]) => v === x.last_month)) months.unshift([x.last_month, monthName(x.last_month)])
  const locked = !!x && !x.may_delete
  return (
    <FormDialog title={x ? `Change ${x.name}` : 'Add a line'} onClose={onClose} onSave={save.mutateAsync}
      intro={locked ? 'It is in a salary that was sent, so only its end can change. For another amount, end this line and add a new one.' : undefined}
      fields={[
        ...(x ? [] : [{ name: 'kind', label: 'What is it?', type: 'select' as const, value: 'add', options: Object.entries(KIND) as [string, string][], half: true }, { name: 'first', label: 'From', type: 'select' as const, value: thisMonth(), options: monthOptions(), half: true }]),
        { name: 'name', label: 'Name', required: true, maxLength: 80, value: x?.name, disabled: locked, half: true, hint: 'The employee reads this' },
        { name: 'amount', label: 'Amount in Rs', type: 'number', required: true, min: 0.01, step: 0.01, value: x?.amount, disabled: locked, half: true },
        { name: 'last', label: 'How long?', type: 'select', value: last, options: [['', 'Every month'], ['one', 'Only one month'], ...months.map(([v, t]) => [v, `Until ${t}`] as [string, string])] },
      ]} />
  )
}

function AccountDialog({ d, onClose }: { d: EmployeeSalaryOut; onClose: () => void }) {
  const save = useSave<Record<string, string | boolean>>((v) => api(`/employees/${d.employee.id}/bank-account`, { method: 'PUT', json: v }), { again: SALARY, quiet: true, done: `Saved. ${d.employee.full_name} gets a notification` })
  return (
    <FormDialog title="Bank account" onClose={onClose} onSave={save.mutateAsync} intro="Only HR, the founder and the person see it. The person is told about every change."
      fields={[
        { name: 'bank', label: 'Bank', required: true, maxLength: 100, value: d.account?.bank },
        { name: 'account_name', label: 'Name of the account', required: true, maxLength: 150, value: d.account?.account_name ?? d.employee.full_name },
        { name: 'account_number', label: 'Account number', required: true, maxLength: 40, value: d.account?.account_number, hint: 'Please check every digit' },
      ]} />
  )
}
