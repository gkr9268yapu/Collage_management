import { Link } from 'react-router-dom'
import { many, num } from '../../lib/format'
import { weekList } from '../../lib/sessions'
import type { ItemMark, StudentGrades } from '../../lib/types'
import { Status } from '../../ui/kit'

/** A mark was given, or the work was never handed in and is closed (0). Otherwise there is nothing to add yet. */
const missed = (i: ItemMark) => i.marks === null && i.counted && i.status === 'missing'
const sum = (items: ItemMark[]) => (items.some((i) => i.marks !== null || missed(i)) ? num(items.reduce((n, i) => n + (i.marks ?? 0), 0)) : '–')
const full = (items: ItemMark[]) => (items.length ? num(items.reduce((n, i) => n + i.max_marks, 0)) : '–')

/** Every week of the session with its DQs and assignment: full marks, and the marks this student got. */
export function WeekMarks({ g }: { g: StudentGrades }) {
  const all = [...g.dqs, ...g.assignments]
  return (
    <div className="scroll">
      <table className="table weeks">
        <thead><tr><th>Work</th><th className="st">Status</th><th className="n">Full marks</th><th className="n">Obtained</th></tr></thead>
        {weekList(g.offering.academic_session.weeks, all).map((w) => (
          <tbody key={w}>
            <tr><th scope="rowgroup">Week {w}</th><td className="st" /><td /><td /></tr>
            <Kind name="DQs" items={g.dqs.filter((i) => i.week_no === w)} />
            <Kind name="Assignment" items={g.assignments.filter((i) => i.week_no === w)} />
          </tbody>
        ))}
        <tfoot><tr><td>All weeks</td><td className="st" /><td className="n">{full(all)}</td><td className="n">{sum(all)}</td></tr></tfoot>
      </table>
    </div>
  )
}

function Kind({ name, items }: { name: string; items: ItemMark[] }) {
  const one = items.length === 1 ? items[0]! : null
  return (
    <tr>
      <td>
        <b>{name}</b>
        {items.map((i) => (
          <small key={i.assignment_id}><Link to={`/work/${i.assignment_id}`}>{i.title}</Link>{!one && `, ${i.marks === null ? (missed(i) ? 0 : '–') : num(i.marks)} of ${num(i.max_marks)}`}{i.outside_app && ', marked outside the app'}</small>
        ))}
      </td>
      <td className="st">
        {!items.length ? <span className="mute">Not added yet</span>
          : one ? (missed(one) ? <span className="tag bad">Missed</span> : <Status value={one.status} />)
          : <span className="mute">{many(items.filter((i) => i.marks !== null).length, 'mark')} given, {items.length} {name}</span>}
      </td>
      <td className="n">{full(items)}</td>
      <td className="n"><b>{sum(items)}</b></td>
    </tr>
  )
}
