/** Salary: words, the lines of one month with what is behind them, and questions (Stage 18). Used by the employee, HR and who agrees. */
import type { ReactNode } from 'react'
import { day, fullDate, isoDay, many, toDay, when } from '../../lib/format'
import type { SalaryLineOut, SalaryPerson, SalaryQuestionOut } from '../../lib/types'
import { Note, Tag } from '../../ui/kit'

/** After every change of a salary. */
export const SALARY = ['/salaries', '/salary-approvals', '/me/salary', '/employees', '/changes']
const RUPEES = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
/** 150000 -> "1,50,000.00", as it is written in Nepal */
export const money = (n: number) => RUPEES.format(n)
export const rs = (n: number) => `Rs ${money(n)}`
export const together = (people: { total: number }[]) => Math.round(people.reduce((sum, p) => sum + p.total, 0) * 100) / 100
export const monthName = (m: string) => new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric' }).format(toDay(m))
export const PER = { month: 'a month', class: 'a class', day: 'a day' }

const jump = (n: number) => { const d = new Date(); return isoDay(new Date(d.getFullYear(), d.getMonth() + n, 1)) }
export const thisMonth = () => jump(0)
/** For a box to choose a month: so many back, so many ahead. */
export const monthOptions = (back = 12, ahead = 12): [string, string][] => Array.from({ length: back + ahead + 1 }, (_, i) => jump(i - back)).map((m) => [m, monthName(m)])

const STATE = { open: ['warn', 'Open question'], ready: ['', 'Ready'], asked: ['bad', 'Question for HR'], sent: ['warn', 'Waits for the yes'], agreed: ['', 'To pay'], paid: ['good', 'Paid'] } as const
export const StateTag = ({ p }: { p: Pick<SalaryPerson, 'state'> }) => <Tag kind={STATE[p.state][0]}>{STATE[p.state][1]}</Tag>

/** One line; the days or classes behind it open with a click. */
function Line({ x }: { x: SalaryLineOut }) {
  const row = <><span>{x.name}{x.note && <small>{x.note}</small>}</span><b className="money">{money(x.amount)}</b></>
  if (x.details.length === 0) return <li><div className="salary-line">{row}</div></li>
  return (
    <li>
      <details>
        <summary className="salary-line">{row}</summary>
        <ul className="behind">{x.details.map((d, i) => <li key={i}>{d.day && <b>{day(d.day)}</b>} {d.text}</li>)}</ul>
      </details>
    </li>
  )
}

/** All lines and the total. */
export function SalaryLines({ p }: { p: SalaryPerson }) {
  return (
    <>
      {p.lines.length > 0 && <ul className="salary-lines">{p.lines.map((x) => <Line key={x.key} x={x} />)}</ul>}
      <p className="salary-line salary-total"><b>{p.state === 'paid' ? 'Paid out' : 'To pay'}</b><b className="money">{rs(p.total)}</b></p>
      {p.carry < 0 && <p className="mute">{rs(-p.carry)} could not be taken from this month and goes to a later month.</p>}
    </>
  )
}

/** What the founder looks at first. */
export const Special = ({ list }: { list: string[] }) => list.length === 0 ? null : <Note kind="warn"><b>Please look at this</b><ul className="special">{list.map((s) => <li key={s}>{s}</li>)}</ul></Note>

export function Questions({ list, title = 'Questions', tools }: { list: SalaryQuestionOut[]; title?: string; tools?: (q: SalaryQuestionOut) => ReactNode }) {
  if (list.length === 0) return null
  return (
    <>
      <h3>{title}</h3>
      <ul className="lines salary-questions">
        {list.map((q) => (
          <li key={q.id}>
            <p>{q.question}</p><small>{q.asked_by}, {when(q.asked_at)}</small>
            {q.answer && <><p className="answer">{q.answer}</p><small>{q.answered_by}, {when(q.answered_at!)}</small></>}
            {tools?.(q)}
          </li>
        ))}
      </ul>
    </>
  )
}

/** Who sent, agreed and paid. */
export const Steps = ({ p }: { p: SalaryPerson }) => (
  <p className="mute salary-steps">
    {p.sent_by && <span>Sent by {p.sent_by}, {when(p.sent_at!)}</span>}{p.agreed_by && <span>Agreed by {p.agreed_by}, {when(p.agreed_at!)}</span>}{p.paid_on && <span>Paid on {fullDate(p.paid_on)}</span>}
  </p>
)
export const peopleText = (n: number) => many(n, 'person', 'people')
