/** Home of who agrees to salaries: what waits for the answer (Stage 18). */
import { useGet } from '../../lib/data'
import type { SalaryApprovalMonth } from '../../lib/types'
import { LinkButton, Load, Tag } from '../../ui/kit'
import { monthName, peopleText, rs, together } from '../shared/salary'

export function SalaryWaiting() {
  const q = useGet<SalaryApprovalMonth[]>('/salary-approvals', { every: 60_000 })
  const n = q.data?.reduce((sum, m) => sum + m.people.length, 0)
  return (
    <section className="block request-board">
      <div className="block-head"><h2>Salaries {!!n && <Tag kind="warn">{n}</Tag>}</h2><LinkButton small icon="approve" to="/approvals?list=salary">Open the salaries</LinkButton></div>
      <Load q={q} lines={2}>
        {(months) => months.length === 0 ? <p className="mute">No salary waits for an answer now.</p> : (
          <table className="table"><tbody>
            {months.map((m) => {
              const special = m.people.filter((p) => p.special.length > 0).length
              return <tr key={m.month}><td><b>{monthName(m.month)}</b><small>{peopleText(m.people.length)}{special > 0 && `, ${special} to look at first`}</small></td><td className="end money">{rs(together(m.people))}</td></tr>
            })}
          </tbody></table>
        )}
      </Load>
    </section>
  )
}
