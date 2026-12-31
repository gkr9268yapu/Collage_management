/** Home of who approves leave: what waits for the answer (Stage 16). */
import { Link } from 'react-router-dom'
import { useGet } from '../../lib/data'
import { ago, dayMonth } from '../../lib/format'
import type { LeaveOut } from '../../lib/types'
import { LinkButton, Load, Person, Tag } from '../../ui/kit'
import { datesOf, daysText } from '../shared/leave'

const SHOWN = 5
export function LeaveWaiting() {
  const q = useGet<LeaveOut[]>('/leave-approvals?limit=50', { every: 60_000 })
  return (
    <section className="block request-board">
      <div className="block-head"><h2>Leave of employees {!!q.data?.length && <Tag kind="warn">{q.data.length === 50 ? '50 or more' : q.data.length}</Tag>}</h2><LinkButton small icon="approve" to="/approvals?list=leave">Open the leave list</LinkButton></div>
      <Load q={q} lines={2}>
        {(list) => list.length === 0 ? <p className="mute">No leave waits for an answer now.</p> : (
          <>
            <table className="table"><tbody>
              {list.slice(0, SHOWN).map((l) => (
                <tr key={l.id}>
                  <td><Person person={l.employee} sub={l.position ?? l.employee.login_id} /></td>
                  <td>{datesOf(l, dayMonth)}<small>{daysText(l.days)}</small></td>
                  <td className="mute wide-only">{l.checked_by ? <>Checked by {l.checked_by}<small>{ago(l.checked_at!)}</small></> : 'Came directly'}</td>
                  <td className="end"><LinkButton small kind={l === list.find((x) => x.may_answer) ? 'main' : 'plain'} to={`/approvals?list=leave&open=${l.id}`}>{l.may_answer ? 'Answer' : 'Open'}</LinkButton></td>
                </tr>
              ))}
            </tbody></table>
            {list.length > SHOWN && <p><Link to="/approvals?list=leave">See all</Link></p>}
          </>
        )}
      </Load>
    </section>
  )
}
