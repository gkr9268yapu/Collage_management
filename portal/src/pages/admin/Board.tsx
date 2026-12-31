/** Home of the founder, and of management with this right: which requests of students have come, and which wait for their answer. */
import { Link } from 'react-router-dom'
import { isAdmin } from '../../lib/access'
import { useGet } from '../../lib/data'
import { ago, dayMonth, many } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { ApprovalsBoardOut, RequestStudent } from '../../lib/types'
import { LinkButton, Load, Person, Tag } from '../../ui/kit'
import { aboutOf, REQUEST, RequestStatus, type AboutWhat } from '../shared/requests'

const who = (s: RequestStudent) => `${s.login_id}, ${s.program}${s.section ? `-${s.section}` : ''}`
const What = ({ r }: { r: AboutWhat }) => <>{REQUEST[r.kind]}<small>{aboutOf(r, dayMonth)}</small></>
const page = (id: number, more = '') => `/approvals?${more}open=${id}`

export function RequestBoard() {
  const admin = isAdmin(useMe())
  const q = useGet<ApprovalsBoardOut>('/approvals/board', { every: 60_000 })
  return (
    <div className="request-board">
      <Load q={q} lines={4}>
        {(b) => (
          <>
            <section className="block">
              <div className="block-head">
                <h2>Waiting for your approval {b.waiting_total > 0 && <Tag kind="warn">{b.waiting_total}</Tag>}</h2>
                <LinkButton small icon="approve" to="/approvals">Open Approvals</LinkButton>
              </div>
              {b.waiting_total === 0 ? <p className="mute">Nothing waits for your approval now.</p> : (
                <table className="table">
                  <tbody>
                    {b.waiting.map((r, i) => (
                      <tr key={r.id}>
                        <td><Person person={r.student} sub={who(r.student)} /></td>
                        <td><What r={r} /></td>
                        <td className="mute wide-only">Checked by {r.checked_by}<small>{ago(r.checked_at!)}</small></td>
                        <td className="end"><LinkButton small kind={i === 0 ? 'main' : 'plain'} to={page(r.id)}>Answer</LinkButton></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {b.waiting_total > b.waiting.length && <p><Link to="/approvals">See all {b.waiting_total}</Link></p>}
              {b.for_others > 0 && <p className="mute">{many(b.for_others, 'more request')} {b.for_others === 1 ? 'waits' : 'wait'} for somebody else. <Link to="/approvals">Open Approvals</Link> to see why.</p>}
            </section>
            <div className="pair">
              <section className="block">
                <h2>New, still with the admin {b.with_admin_total > 0 && <Tag kind="grey">{b.with_admin_total}</Tag>}</h2>
                <p className="mute">The admin checks these first. Then they come to you.</p>
                {b.with_admin.length > 0 && (
                  <table className="table">
                    <tbody>
                      {b.with_admin.map((r) => (
                        <tr key={r.id}>
                          <td>{admin ? <Link to={`/requests?open=${r.id}`}><b>{r.student.full_name}</b></Link> : <b>{r.student.full_name}</b>}<small>{who(r.student)}</small></td>
                          <td><What r={r} /></td>
                          <td className="end mute">{ago(r.sent_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                {b.with_admin_total > b.with_admin.length && <p className="mute">And {b.with_admin_total - b.with_admin.length} more.</p>}
              </section>
              <section className="block">
                <h2>Answered lately</h2>
                {b.answered.length === 0 ? <p className="mute">Nothing answered yet.</p> : (
                  <table className="table">
                    <tbody>
                      {b.answered.map((r) => (
                        <tr key={r.id}>
                          <td><Link to={page(r.id, 'show=answered&')}><b>{r.student.full_name}</b></Link><small>{who(r.student)}</small></td>
                          <td><What r={r} /></td>
                          <td className="end"><RequestStatus r={r} /><small>{r.answered_by}, {ago(r.answered_at!)}</small></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
            </div>
          </>
        )}
      </Load>
    </div>
  )
}
