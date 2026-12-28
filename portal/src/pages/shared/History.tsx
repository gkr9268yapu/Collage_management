import { fullDate, num, STUDY } from '../../lib/format'
import type { HistoryOut } from '../../lib/types'
import { Bar, Empty, Note, Tag } from '../../ui/kit'

const STATE = { enrolled: 'Studying now', waiting: 'Waiting for grade', completed: 'Completed', dropped_out: 'Dropped out', not_finished: 'Not finished', study_break: 'Study break' }

/** GPA, credits and every session. */
export function History({ h }: { h: HistoryOut }) {
  return (
    <>
      <div className="gpa">
        <p className="big">{h.gpa === null ? 'No GPA yet' : `${h.gpa.toFixed(2)} GPA`}{h.letter && <span className="tag">{h.letter}</span>}</p>
        <p className="mute">{num(h.credits)}{h.program.total_credits !== null && ` of ${num(h.program.total_credits)}`} credits, {h.program.name}{h.program.started && `. Started ${fullDate(h.program.started)}`}{h.program.status_on && `. ${STUDY[h.program.status]} on ${fullDate(h.program.status_on)}`}</p>
        {h.program.total_credits !== null && <Bar percent={(h.credits / h.program.total_credits) * 100} color="var(--link)" />}
      </div>
      {h.credits_missing && <Note>Courses without credits are not in the GPA. The college office can add the credits.</Note>}
      {h.sessions.length === 0 && <Empty>No sessions yet.</Empty>}
      {[...h.sessions].reverse().map((s) => (
        <section key={s.name + s.start_date} className="block">
          <div className="block-head"><h2>{s.name}</h2><span className="mute">{s.gpa === null ? '' : `GPA ${s.gpa.toFixed(2)}, `}{num(s.credits)} credits earned</span></div>
          <div className="scroll">
            <table className="table history">
              <thead><tr><th>Course</th><th>Status</th><th className="n">Credits</th><th>Grade</th><th className="n">Points</th></tr></thead>
              <tbody>
                {s.courses.map((c) => (
                  <tr key={c.code}>
                    <td><b>{c.name}</b><small>{c.code}</small></td>
                    <td><Tag kind={c.status === 'completed' ? 'good' : c.status === 'waiting' ? 'warn' : c.status === 'enrolled' ? '' : 'grey'}>{STATE[c.status]}</Tag></td>
                    <td className="n">{num(c.credits)}</td><td><b>{c.letter ?? '–'}</b></td><td className="n">{c.points === null ? '–' : c.points.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </>
  )
}
