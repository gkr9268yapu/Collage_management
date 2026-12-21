import { Link } from 'react-router-dom'
import { num } from '../../lib/format'
import type { ItemMark } from '../../lib/types'
import { Status } from '../../ui/kit'

/** The assignments or DQs behind a student's total. */
export function ItemTable({ title, items, link }: { title: string; items: ItemMark[]; link?: boolean }) {
  return (
    <section className="block">
      <h2>{title}</h2>
      {items.length === 0 ? <p className="mute">None yet.</p> : (
        <div className="scroll">
          <table className="table">
            <thead><tr><th>Work</th><th>Status</th><th className="n">Marks</th></tr></thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.assignment_id}>
                  <td>{link ? <Link to={`/work/${i.assignment_id}`}><b>{i.title}</b></Link> : <b>{i.title}</b>}<small>{i.label}{i.outside_app && ', marked outside the app'}</small></td>
                  <td>{i.marks === null && i.counted ? <span className="tag bad">Missed</span> : <Status value={i.status} />}</td>
                  <td className="n">{i.marks === null ? (i.counted ? '0' : '–') : num(i.marks)} / {num(i.max_marks)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
