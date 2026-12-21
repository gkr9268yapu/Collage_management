import { Link, useParams } from 'react-router-dom'
import { download, query } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { num } from '../../lib/format'
import { SessionPicker, useSessions } from '../../lib/sessions'
import type { HistoryOut, MyGradeSummary, StudentGrades } from '../../lib/types'
import { Button, Empty, Load, Note, PageHead } from '../../ui/kit'
import { History } from '../shared/History'
import { ItemTable } from '../shared/ItemTable'
import { PartsTable } from '../shared/parts'
import { ClassHead, ClassTabs } from './Work'

export function GradesPage() {
  const { param } = useSessions()
  const q = useGet<MyGradeSummary[]>(`/me/grades${query({ academic_session: param })}`)
  return (
    <>
      <PageHead title="My grades"><SessionPicker /></PageHead>
      <Load q={q}>
        {(rows) => rows.length === 0 ? <Empty>You have no classes in this session yet.</Empty> : (
          <div className="scroll">
            <table className="table">
              <thead><tr><th>Subject</th><th className="n">Total</th><th className="n">Percent</th><th>Grade</th></tr></thead>
              <tbody>
                {rows.map(({ offering: o, grade: g }) => (
                  <tr key={o.id}>
                    <td><Link to={`/classes/${o.id}/grades`}><b>{o.subject.name}</b></Link><small>{o.subject.code}</small></td>
                    {g ? <><td className="n">{num(g.total)} / {num(g.max_total)}</td><td className="n">{num(g.percent)}%</td><td><b>{g.letter ?? '–'}</b></td></> : <td colSpan={3} className="mute">Total not published yet. Open to see the marks you have.</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Load>
    </>
  )
}

export function ClassGradesPage() {
  const { id } = useParams()
  const q = useGet<StudentGrades>(`/me/grades/${id}`)
  return (
    <Load q={q}>
      {(g) => (
        <>
          <ClassHead o={g.offering} />
          <ClassTabs id={g.offering.id} />
          <div className="split">
            <div>
              <ItemTable title="Assignments" items={g.assignments} link />
              <ItemTable title="Discussion questions (DQ)" items={g.dqs} link />
            </div>
            <aside>
              <h2>Subject total</h2>
              <PartsTable parts={g.parts} grade={g.grade} hidden={g.session_ended ? 'Your teacher will publish the total soon.' : 'The attendance mark and the total show after the session ends.'} />
              {!g.grade && <Note>Your assignment and DQ marks show as soon as your teacher gives them.</Note>}
            </aside>
          </div>
        </>
      )}
    </Load>
  )
}

export function HistoryPage() {
  const q = useGet<HistoryOut>('/me/history')
  const pdf = useSave(() => download('/me/history/pdf'))
  return (
    <>
      <PageHead title="Academic history" sub="All your sessions, credits and GPA"><Button icon="save" busy={pdf.isPending} onClick={() => pdf.mutate()}>Download PDF</Button></PageHead>
      <Load q={q}>{(h) => <History h={h} />}</Load>
    </>
  )
}
