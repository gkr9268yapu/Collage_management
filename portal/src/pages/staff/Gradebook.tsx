import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, download } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { num, when } from '../../lib/format'
import type { ComponentOut, Gradebook, GradebookRow, StudentGrades } from '../../lib/types'
import { useUnsaved } from '../../lib/unsaved'
import { useConfirm } from '../../ui/feedback'
import { Back, Button, Empty, Load, Note, PageHead, Tag } from '../../ui/kit'
import { AttendanceBar, PartsTable } from '../shared/parts'
import { WeekMarks } from '../shared/WeekMarks'
import { ClassPartsDialog } from './ClassParts'
import { ClassCrumb, classTitle } from './Classes'

export function GradebookPage() {
  const { id } = useParams()
  const q = useGet<Gradebook>(`/offerings/${id}/grades`)
  return <Load q={q}>{(g) => <Book g={g} />}</Load>
}

function Book({ g }: { g: Gradebook }) {
  const id = g.offering.id
  const confirm = useConfirm()
  const [typing, setTyping] = useState<ComponentOut | null>(null)
  const [parts, setParts] = useState(false)
  const publish = useSave((on: boolean) => api(`/offerings/${id}/grades/publish`, { json: { publish: on } }), {
    again: [`/offerings/${id}/grades`], done: (_, on) => (on ? 'Published. Students can see their total now.' : 'Hidden from students'),
  })
  const exported = useSave(() => download(`/offerings/${id}/grades/export`))
  async function ask() {
    const text = 'Every student of this class sees their own final total and grade, and gets a notification.'
    if (await confirm({ title: 'Publish the grades?', text, yes: 'Publish' })) publish.mutate(true)
  }
  return (
    <>
      <PageHead crumb={<ClassCrumb o={g.offering} />} title="Gradebook"
        sub={g.published ? <Tag kind="good">Published {g.published_at && when(g.published_at)}</Tag> : g.session_ended ? <Tag kind="warn">Not published</Tag> : undefined}>
        {g.can_change_parts && !typing && <Button icon="plus" onClick={() => setParts(true)}>Extra parts</Button>}
        <Button busy={exported.isPending} onClick={() => exported.mutate()}>Export</Button>
        {g.can_publish && (g.published
          ? <Button busy={publish.isPending} onClick={() => publish.mutate(false)}>Hide from students</Button>
          : <Button kind="main" busy={publish.isPending} onClick={ask}>Publish grades</Button>)}
      </PageHead>
      {!g.session_ended && <Note>These are the totals so far. They grow by themselves with every mark and every class day. The letter grade comes when the college office ends the session.</Note>}
      {parts && <ClassPartsDialog id={id} onClose={() => setParts(false)} />}
      {g.students.length === 0 ? <Empty>No students are in this class yet.</Empty> : (
        <div className="scroll">
          <table className="table grades id-first">
            <thead>
              <tr>
                <th>ID</th><th>Student</th>
                {g.parts.map((p, i) => (
                  <th key={i} className="n">{p.name}<small>of {num(p.max_marks)}</small>{p.typed && g.can_edit && !typing && <Button small onClick={() => setTyping(p)}>Type marks</Button>}</th>
                ))}
                <th className="n">{g.session_ended ? 'Total' : 'Total so far'}<small>of {num(g.parts.reduce((n, p) => n + p.max_marks, 0))}</small></th><th>Grade</th>
              </tr>
            </thead>
            {typing ? <TypeMarks g={g} part={typing} onClose={() => setTyping(null)} /> : (
              <tbody>
                {g.students.map((r) => (
                  <tr key={r.student.id}>
                    <td className="mute">{r.student.student_no}</td>
                    <td><Link to={`/classes/${id}/grades/${r.student.id}`}>{r.student.full_name}</Link></td>
                    {r.parts.map((n, i) => <td key={i} className="n">{num(n)}<By r={r} i={i} /></td>)}
                    <Total r={r} />
                  </tr>
                ))}
              </tbody>
            )}
          </table>
        </div>
      )}
    </>
  )
}

const By = ({ r, i }: { r: GradebookRow; i: number }) => r.corrections[i] && <small>Set by {r.corrections[i].by}</small>

const Total = ({ r: { grade: g, so_far: now } }: { r: GradebookRow }) => (
  <>
    <td className="n">{g ? <><b>{num(g.total)}</b><small>{num(g.percent)}%</small></> : <b>{num(now.total)}</b>}</td>
    <td><b>{g?.letter ?? '–'}</b></td>
  </>
)

/** One column (for example Final exam) as boxes. Enter or arrow down goes to the next student. */
function TypeMarks({ g, part, onClose }: { g: Gradebook; part: ComponentOut; onClose: () => void }) {
  const col = g.parts.findIndex((p) => p.id === part.id)
  const start = (r: GradebookRow) => (r.parts[col] == null ? '' : num(r.parts[col]))
  const [v, setV] = useState<Record<number, string>>(() => Object.fromEntries(g.students.map((r) => [r.student.id, start(r)])))
  const locked = (r: GradebookRow) => !!r.corrections[col]?.locked // set by somebody above this person: it stays
  const first = g.students.find((r) => !locked(r))
  const typed = (r: GradebookRow) => v[r.student.id] ?? ''
  const wrong = (s: string) => s !== '' && !(Number(s) >= 0 && Number(s) <= part.max_marks)
  const changed = g.students.filter((r) => typed(r) !== start(r))
  const bad = changed.some((r) => wrong(typed(r)))
  useUnsaved(changed.length > 0)
  const save = useSave(
    () => api(`/offerings/${g.offering.id}/grades`, { method: 'PUT', json: { component_id: part.id, marks: changed.map((r) => ({ student_id: r.student.id, marks: typed(r) || null })) } }),
    { again: [`/offerings/${g.offering.id}/grades`], done: `${part.name} saved`, then: onClose },
  )
  return (
    <>
      <tbody>
        {g.students.map((r) => (
          <tr key={r.student.id}>
            <td className="mute">{r.student.student_no}</td><td>{r.student.full_name}</td>
            {r.parts.map((n, i) => (
              <td key={i} className="n">
                {i !== col || locked(r) ? <>{num(n)}<By r={r} i={i} /></> : (
                  <input className={wrong(typed(r)) ? 'cell wrong' : 'cell'} inputMode="decimal" aria-label={`${part.name}, ${r.student.full_name}`} aria-invalid={wrong(typed(r))} value={typed(r)}
                    autoFocus={r === first} onFocus={(e) => e.target.select()}
                    onChange={(e) => setV({ ...v, [r.student.id]: e.target.value.trim().replace(',', '.') })}
                    onKeyDown={(e) => {
                      if (!['Enter', 'ArrowDown', 'ArrowUp'].includes(e.key)) return
                      e.preventDefault()
                      const boxes = [...e.currentTarget.closest('tbody')!.querySelectorAll('input')]
                      boxes[boxes.indexOf(e.currentTarget) + (e.key === 'ArrowUp' ? -1 : 1)]?.focus()
                    }} />
                )}
              </td>
            ))}
            <Total r={r} />
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr>
          <td colSpan={g.parts.length + 4}>
            <div className="actions left">
              <Button kind="main" busy={save.isPending} disabled={!changed.length || bad} onClick={() => save.mutate()}>Save {part.name}</Button>
              <Button onClick={onClose}>Cancel</Button>
              {bad && <span className="bad-text">Marks go from 0 to {num(part.max_marks)}.</span>}
            </div>
          </td>
        </tr>
      </tfoot>
    </>
  )
}

export function StudentGradesPage() {
  const { id, student } = useParams()
  const q = useGet<StudentGrades>(`/offerings/${id}/grades/students/${student}`)
  return (
    <Load q={q}>
      {(g) => (
        <>
          <PageHead crumb={<Back to={`/classes/${id}/grades`}>Gradebook, {classTitle(g.offering)}</Back>} title={g.student.full_name} sub={g.student.student_no} />
          <div className="split total-first">
            <div>
              <WeekMarks g={g} />
            </div>
            <aside>
              <h2>Subject total</h2>
              <PartsTable parts={g.parts} soFar={g.so_far} grade={g.grade} />
              <AttendanceBar score={g.attendance} />
            </aside>
          </div>
        </>
      )}
    </Load>
  )
}
