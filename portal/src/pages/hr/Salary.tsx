/** The page Salary: the list of one month (Stage 18). HR prepares it, sends it and writes that it was paid; the founder and management look. */
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { isHr, seesEmployees } from '../../lib/access'
import { api, download, query } from '../../lib/api'
import { useGet, useOpened, useSave } from '../../lib/data'
import { day, isoDay } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { SalaryAsked, SalaryChoice, SalaryMonthOut, SalaryOpenQuestion, SalaryPerson } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FormDialog } from '../../ui/form'
import { Button, Check, Dialog, Empty, IconButton, Input, Load, Note, PageHead, Person, SearchBox, Select, TabButtons } from '../../ui/kit'
import { monthName, monthOptions, peopleText, Questions, rs, SALARY, SalaryLines, Special, StateTag, Steps, together } from '../shared/salary'
import { MonthArrows } from '../shared/times'

type State = SalaryPerson['state']
const TABS: [string, string, State[], string][] = [
  ['all', 'All', ['open', 'asked', 'ready', 'sent', 'agreed', 'paid'], 'Nobody is in the list of this month.'],
  ['open', 'Open questions', ['open', 'asked'], 'No open question in this month.'], ['ready', 'Ready to send', ['ready'], 'Nobody is ready to send now.'],
  ['sent', 'Waits for the yes', ['sent'], 'Nothing waits for an answer now.'], ['agreed', 'To pay', ['agreed'], 'Nobody has to be paid now.'], ['paid', 'Paid', ['paid'], 'Nobody is paid yet for this month.'],
]
const KIND = { month: 'Monthly', class: 'Per class', day: 'Per day' }

export default function SalaryPage() {
  const me = useMe()
  const [params, setParams] = useSearchParams()
  const works = isHr(me) || me.levels.includes('founder') // who may answer questions of employees
  const q = useGet<SalaryMonthOut>(`/salaries${query({ month: params.get('month') })}`, { every: 120_000, keep: true })
  const asked = useGet<SalaryAsked[]>(works ? '/salaries/questions?limit=100' : null, { every: 120_000 })
  const [adding, setAdding] = useState(false)
  useOpened('salary')
  const set = (change: Record<string, string>) => setParams((old) => { for (const [k, v] of Object.entries(change)) if (v) old.set(k, v); else old.delete(k); return old }, { replace: true })
  const show = params.get('show') === 'questions' && works ? 'questions' : (TABS.find(([k]) => k === params.get('show')) ?? TABS[0]!)[0]
  const open = Number(params.get('open')) || null
  const one = q.data?.people.find((p) => p.employee.id === open)
  return (
    <div className={one ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead title="Salary" sub={isHr(me) ? 'Send the list when the month is over. After the yes you pay with the bank of the college, and write it here.' : 'The salaries of one month. HR prepares them.'}>
          {q.data?.may_prepare && <Button icon="plus" onClick={() => setAdding(true)}>Add a line for many</Button>}
        </PageHead>
        <Load q={q} lines={8}>
          {(m) => (
            <>
              <div className="month-bar"><MonthArrows month={m.month} onMonth={(month) => set({ month, open: '' })} /></div>
              <dl className="numbers">
                <div><dt>People</dt><dd>{m.people.length}</dd></div>
                <div><dt>Together</dt><dd className="money">{rs(together(m.people))}</dd></div>
                <div><dt>Open questions</dt><dd>{m.people.filter((p) => p.state === 'open' || p.state === 'asked').length}</dd></div>
                <div><dt>Paid</dt><dd>{m.people.filter((p) => p.state === 'paid').length}</dd></div>
              </dl>
              {!m.over && <Note>{monthName(m.month)} is not over. The numbers still change, and the list can be sent from the first day of the next month.</Note>}
              <TabButtons value={show} onChange={(v) => set({ show: v === 'all' ? '' : v, open: '' })}
                items={[...TABS.map(([k, name, states]) => [k, <>{name} <span className="mute">{m.people.filter((p) => states.includes(p.state)).length}</span></>] as [string, ReactNode]), ...(works ? [['questions', <>From employees <span className="mute">{asked.data?.length ?? ''}</span></>] as [string, ReactNode]] : [])]} />
              {show === 'questions' ? <AskedList /> : <People key={`${m.month} ${show}`} m={m} tab={TABS.find(([k]) => k === show)!} open={open} onOpen={(id) => set({ open: String(id) })} />}
              {adding && <ManyLines m={m} onClose={() => setAdding(false)} />}
            </>
          )}
        </Load>
      </div>
      {one && <aside className="panel roomy" aria-label="One salary"><One key={one.employee.id} p={one} onClose={() => set({ open: '' })} /></aside>}
    </div>
  )
}

/** The list; on the tabs with a next step, everybody is ticked and can be taken out. */
function People({ m, tab: [tab, , states, none], open, onOpen }: { m: SalaryMonthOut; tab: (typeof TABS)[number]; open: number | null; onOpen: (id: number) => void }) {
  const confirm = useConfirm()
  const [find, setFind] = useState('')
  const [out, setOut] = useState<Set<number>>(new Set())
  const [paying, setPaying] = useState(false)
  const all = m.people.filter((p) => states.includes(p.state))
  const words = find.trim().toLowerCase()
  const list = all.filter((p) => `${p.employee.full_name} ${p.employee.login_id} ${p.position ?? ''} ${p.department ?? ''}`.toLowerCase().includes(words))
  const may = (p: SalaryPerson) => (tab === 'ready' ? p.may_send : tab === 'agreed' ? p.may_pay : tab === 'sent' ? p.may_take_back : false)
  const able = list.filter(may), chosen = able.filter((p) => !out.has(p.employee.id)), sum = together(chosen)
  const ids = () => chosen.map((p) => p.slip_id!)
  const send = useSave(() => api('/salaries/send', { json: { month: m.month, user_ids: chosen.map((p) => p.employee.id), total: sum } }), { again: SALARY, done: 'Sent. Who agrees gets a notification' })
  const back = useSave(() => api('/salaries/take-back', { json: { slip_ids: ids() } }), { again: SALARY, done: 'Taken back. The numbers are calculated again' })
  const excel = useSave(() => download(`/salaries/excel?month=${m.month}`), { again: ['/changes'] })
  const askSend = async () => { if (await confirm({ title: `Send the salary of ${peopleText(chosen.length)}?`, text: `${monthName(m.month)}, together ${rs(sum)}. From now on these numbers do not change. Until the yes you can take them back.`, yes: 'Send' })) send.mutate() }
  const askBack = async () => { if (await confirm({ title: `Take back the salary of ${peopleText(chosen.length)}?`, text: 'Nobody has agreed yet. The numbers are calculated again, and you can send them later.', yes: 'Take back' })) back.mutate() }
  const toggle = (id: number) => setOut((old) => { const next = new Set(old); if (!next.delete(id)) next.add(id); return next })
  return (
    <>
      <div className="filters">
        <SearchBox value={find} onChange={setFind} placeholder="Name, ID or position" />
        <span className="total salary-tools">
          {able.length > 0 && <span className="mute">{peopleText(chosen.length)}, {rs(sum)}</span>}
          {m.may_download && (tab === 'agreed' || tab === 'paid') && all.length > 0 && <Button icon="save" busy={excel.isPending} onClick={() => excel.mutate()}>Excel list</Button>}
          {tab === 'ready' && able.length > 0 && <Button kind="main" icon="send" disabled={!chosen.length} busy={send.isPending} onClick={() => void askSend()}>Send to be agreed</Button>}
          {tab === 'sent' && able.length > 0 && <Button disabled={!chosen.length} busy={back.isPending} onClick={() => void askBack()}>Take back</Button>}
          {tab === 'agreed' && able.length > 0 && <Button kind="main" icon="check" disabled={!chosen.length} onClick={() => setPaying(true)}>Mark as paid</Button>}
        </span>
      </div>
      {list.length === 0 ? <Empty>{find ? 'Nobody matches.' : none}</Empty> : (
        <div className="scroll">
          <table className="table pick salary-list with-state">
            <thead><tr>
              {able.length > 0 && <th className="tick"><input type="checkbox" aria-label="Everybody" checked={chosen.length === able.length} onChange={(e) => setOut(e.target.checked ? new Set() : new Set(able.map((p) => p.employee.id)))} /></th>}
              <th>Name</th><th className="wide-only">Paid</th><th>State</th><th className="end">To pay</th>
            </tr></thead>
            <tbody>
              {list.map((p) => (
                <tr key={p.employee.id} className={p.employee.id === open ? 'on' : ''} onClick={() => onOpen(p.employee.id)}>
                  {able.length > 0 && <td className="tick" onClick={(e) => e.stopPropagation()}>{may(p) && <input type="checkbox" aria-label={p.employee.full_name} checked={!out.has(p.employee.id)} onChange={() => toggle(p.employee.id)} />}</td>}
                  <td><Person person={p.employee} sub={p.position ?? p.employee.login_id} /></td>
                  <td className="wide-only">{p.pay_kind ? KIND[p.pay_kind] : '–'}</td>
                  <td className="state"><StateTag p={p} />{p.open.length > 0 && <small>{p.open[0]!.text}{p.open.length > 1 && `, and ${p.open.length - 1} more`}</small>}</td>
                  <td className="end"><button type="button" className="name money" aria-label={`Open the salary of ${p.employee.full_name}`}>{rs(p.total)}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {paying && <PaidDialog people={chosen} onClose={() => setPaying(false)} />}
    </>
  )
}

function PaidDialog({ people, onClose }: { people: SalaryPerson[]; onClose: () => void }) {
  const save = useSave<string>((paid_on) => api('/salaries/paid', { json: { slip_ids: people.map((p) => p.slip_id), paid_on } }), { again: SALARY, quiet: true, done: 'Saved. The people get a notification' })
  return (
    <FormDialog title="Mark as paid" save="Mark as paid" onClose={onClose}
      intro={`${peopleText(people.length)}, together ${rs(together(people))}. Do this after the bank has paid: the app sends no money. Each person gets a notification and sees the own salary.`}
      fields={[{ name: 'paid_on', label: 'Paid on', type: 'date', required: true, value: isoDay(new Date()), max: isoDay(new Date()) }]}
      onSave={(v) => save.mutateAsync(String(v.paid_on))} />
  )
}

// ---------- one person ----------
const WHERE: Partial<Record<SalaryOpenQuestion['kind'], [string, (id: number, days: string[]) => string]>> = {
  no_amount: ['Write the amount', (id) => `/employees/${id}?tab=salary`], other_kind: ['Write a new amount', (id) => `/employees/${id}?tab=salary`],
  time_request: ['Answer it', (_, d) => `/missing?month=${d[0]!.slice(0, 7)}-01`], scan: ['Missing records', (_, d) => `/missing?month=${d[0]!.slice(0, 7)}-01`],
  class: ['Missing records', (_, d) => `/missing?month=${d[0]!.slice(0, 7)}-01`], leave: ['Open the leave', () => '/leave'],
}

function One({ p, onClose }: { p: SalaryPerson; onClose: () => void }) {
  const me = useMe()
  const confirm = useConfirm()
  const hr = isHr(me)
  const [asking, setAsking] = useState<'paid' | 'undo' | null>(null)
  const id = p.employee.id
  const send = useSave(() => api('/salaries/send', { json: { month: p.month, user_ids: [id], total: p.total, anyway: true } }), { again: SALARY, done: 'Sent. Who agrees gets a notification' })
  const back = useSave(() => api('/salaries/take-back', { json: { slip_ids: [p.slip_id] } }), { again: SALARY, done: 'Taken back. The numbers are calculated again' })
  const undo = useSave<string>((reason) => api('/salaries/paid/undo', { json: { slip_ids: [p.slip_id], reason } }), { again: SALARY, quiet: true, done: 'It is not marked as paid any more' })
  const pdf = useSave(() => download(`/salaries/${p.slip_id}/pdf`))
  const askSend = async () => {
    if (!p.open.length || (await confirm({ title: 'Send it with open questions?', text: `${p.open.map((x) => x.text).join('. ')}. Who agrees sees this. What changes later comes into the next month.`, yes: 'Send anyway' }))) send.mutate()
  }
  const fixed = ['sent', 'agreed', 'paid'].includes(p.state)
  return (
    <>
      <div className="panel-head"><div><h2>{monthName(p.month)}</h2><p><StateTag p={p} /></p></div><IconButton icon="x" label="Close details" onClick={onClose} /></div>
      <Person person={p.employee} to={seesEmployees(me) ? `/employees/${id}?tab=salary` : undefined} sub={[p.position, p.department].filter(Boolean).join(', ') || p.employee.login_id} />
      {p.open.length > 0 && (
        <Note kind="warn"><b>Open questions</b>
          <ul className="problems">{p.open.map((x) => <li key={x.kind}>{x.text}{x.kind !== 'leave' && x.days.length > 0 && <>: {x.days.slice(0, 6).map((d) => day(d)).join(', ')}{x.days.length > 6 && ` and ${x.days.length - 6} more`}</>}. {hr && WHERE[x.kind] && <Link to={WHERE[x.kind]![1](id, x.days)}>{WHERE[x.kind]![0]}</Link>}</li>)}</ul>
        </Note>
      )}
      <SalaryLines p={p} />
      {p.choices.length > 0 && <Choices list={p.choices} />}
      <Special list={p.special} />
      <Questions list={p.questions} tools={(x) => hr && !x.of_employee && (p.state === 'asked' || p.state === 'open' || !x.answer) && !fixed && <AnswerButton id={x.id} answer={x.answer} />} />
      <Steps p={p} />
      <div className="panel-tools">
        {p.may_send && p.state !== 'asked' && <Button kind={p.open.length ? 'plain' : 'main'} icon="send" busy={send.isPending} onClick={() => void askSend()}>{p.open.length ? 'Send anyway' : 'Send to be agreed'}</Button>}
        {p.may_take_back && <Button busy={back.isPending} onClick={() => back.mutate()}>Take back</Button>}
        {p.may_pay && <Button kind="main" icon="check" onClick={() => setAsking('paid')}>Mark as paid</Button>}
        {fixed && (hr || me.levels.includes('founder')) && <Button icon="save" busy={pdf.isPending} onClick={() => pdf.mutate()}>Salary slip as PDF</Button>}
        {p.may_undo_paid && <Button onClick={() => setAsking('undo')}>It was not paid</Button>}
      </div>
      {asking === 'paid' && <PaidDialog people={[p]} onClose={() => setAsking(null)} />}
      {asking === 'undo' && <FormDialog title="It was not paid?" save="Take back" onClose={() => setAsking(null)} intro={`Only when it was marked by mistake. ${p.employee.full_name} and the founder get a notification. Was the money paid, but the amount is wrong? Then leave this: the difference comes into the next month.`}
        fields={[{ name: 'reason', label: 'Reason', type: 'area', required: true, maxLength: 500 }]} onSave={(v) => undo.mutateAsync(String(v.reason))} />}
    </>
  )
}

/** A class of two teachers, whose attendance the admin took. */
function Choices({ list }: { list: SalaryChoice[] }) {
  const hr = isHr(useMe())
  const save = useSave<{ c: SalaryChoice; teacher: number }>(({ c, teacher }) => api('/salaries/teacher', { json: { offering_id: c.offering_id, for_day: c.for_day, teacher_id: teacher } }), { again: SALARY, done: 'Saved' })
  return (
    <>
      <h3>Who taught these classes?</h3>
      <p className="mute">They have two teachers, and the admin took the attendance.</p>
      {list.map((c) => (
        <Select key={`${c.offering_id} ${c.for_day}`} label={`${c.text}, ${day(c.day)}`} disabled={!hr || save.isPending} value={c.teacher_id ?? ''} onChange={(e) => e.target.value && save.mutate({ c, teacher: Number(e.target.value) })}>
          <option value="">Choose</option>{c.teachers.map((t) => <option key={t.id} value={t.id}>{t.full_name}</option>)}
        </Select>
      ))}
    </>
  )
}

export function AnswerButton({ id, answer }: { id: number; answer: string | null }) {
  const [open, setOpen] = useState(false)
  const save = useSave<string>((text) => api(`/salaries/questions/${id}/answer`, { json: { answer: text } }), { again: SALARY, quiet: true, done: 'Answer saved' })
  return (
    <>
      <Button small kind={answer ? 'plain' : 'main'} onClick={() => setOpen(true)}>{answer ? 'Correct the answer' : 'Answer'}</Button>
      {open && <FormDialog title="Your answer" onClose={() => setOpen(false)} fields={[{ name: 'answer', label: 'Answer', type: 'area', required: true, maxLength: 500, value: answer }]} onSave={(v) => save.mutateAsync(String(v.answer))} />}
    </>
  )
}

/** What employees ask about their own salary. */
function AskedList() {
  const [answered, setAnswered] = useState(false)
  const q = useGet<SalaryAsked[]>(`/salaries/questions?${answered ? 'answered=true&' : ''}limit=100`)
  return (
    <>
      <div className="filters"><Check label="Show answered questions" checked={answered} onChange={(e) => setAnswered(e.target.checked)} /></div>
      <Load q={q}>
        {(list) => list.length === 0 ? <Empty>{answered ? 'Nothing answered yet.' : 'No question waits for an answer.'}</Empty> : (
          <section className="block">
            <table className="table missing-rows"><tbody>
              {list.map(({ employee, month, question: x, may_answer }) => (
                <tr key={x.id}>
                  <td><Person person={employee} sub={employee.login_id} /></td><td><b>{monthName(month)}</b></td>
                  <td className="call-text">{x.question}{x.answer && <small>{x.answered_by}: {x.answer}</small>}</td>
                  <td className="end">{may_answer ? <AnswerButton id={x.id} answer={x.answer} /> : <small className="mute">Somebody else answers this</small>}</td>
                </tr>
              ))}
            </tbody></table>
          </section>
        )}
      </Load>
    </>
  )
}

/** The same line for many people: a festival allowance, for example. */
function ManyLines({ m, onClose }: { m: SalaryMonthOut; onClose: () => void }) {
  const me = useMe()
  const people = m.people.filter((p) => p.employee.id !== me.id)
  const [find, setFind] = useState(''), [chosen, setChosen] = useState<Set<number>>(new Set(people.map((p) => p.employee.id)))
  const [kind, setKind] = useState('add'), [name, setName] = useState(''), [amount, setAmount] = useState(''), [month, setMonth] = useState(m.month), [repeats, setRepeats] = useState(false)
  const save = useSave(() => api('/salaries/lines', { json: { user_ids: [...chosen], kind, name: name.trim(), amount: Number(amount), first_month: month, last_month: repeats ? null : month } }), { again: SALARY, quiet: true, done: `Added for ${peopleText(chosen.size)}`, then: onClose })
  const shown = people.filter((p) => `${p.employee.full_name} ${p.employee.login_id} ${p.position ?? ''}`.toLowerCase().includes(find.trim().toLowerCase()))
  const all = shown.length > 0 && shown.every((p) => chosen.has(p.employee.id))
  const change = (ids: number[], on: boolean) => setChosen((old) => { const next = new Set(old); for (const i of ids) if (on) next.add(i); else next.delete(i); return next })
  return (
    <Dialog title="Add a line for many people" onClose={onClose}>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
        <p className="mute intro">For example a festival allowance. Everybody gets the same amount; for one person you can change or delete it on their page.</p>
        <div className="form-grid">
          <div className="half"><Select label="What is it?" value={kind} onChange={(e) => setKind(e.target.value)}><option value="add">Addition</option><option value="deduct">Deduction</option><option value="tax">Tax</option></Select></div>
          <div className="half"><Input label="Amount in Rs" type="number" required min={0.01} step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} /></div>
          <div className="half"><Input label="Name" required minLength={2} maxLength={80} value={name} onChange={(e) => setName(e.target.value)} hint="The employee reads this" /></div>
          <div className="half"><Select label="Month" value={month} onChange={(e) => setMonth(e.target.value)}>{monthOptions().map(([v, t]) => <option key={v} value={v}>{t}</option>)}</Select></div>
        </div>
        <Check label="Every month from then on" checked={repeats} onChange={(e) => setRepeats(e.target.checked)} />
        <h3>People <span className="mute">{chosen.size}</span></h3>
        <SearchBox value={find} onChange={setFind} placeholder="Name, ID or position" />
        <ul className="lines pick-list many-people">
          <li><Check label={<b>Everybody in this list</b>} checked={all} onChange={(e) => change(shown.map((p) => p.employee.id), e.target.checked)} /></li>
          {shown.map((p) => <li key={p.employee.id}><Check label={<>{p.employee.full_name} <span className="mute">{p.position ?? p.employee.login_id}</span></>} checked={chosen.has(p.employee.id)} onChange={(e) => change([p.employee.id], e.target.checked)} /></li>)}
        </ul>
        {save.error && <Note kind="bad">{save.error.message}</Note>}
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" disabled={!chosen.size} busy={save.isPending}>Add for {peopleText(chosen.size)}</Button></div>
      </form>
    </Dialog>
  )
}
