import { Link, useParams } from 'react-router-dom'
import { download, query } from '../../lib/api'
import { useGet, useOpened, useSave } from '../../lib/data'
import { num } from '../../lib/format'
import { SessionPicker, useSessions } from '../../lib/sessions'
import type { HistoryOut, MyGradeSummary, StudentGrades } from '../../lib/types'
import { Button, Empty, Load, Note, PageHead, Tag } from '../../ui/kit'
import { History } from '../shared/History'
import { PartsTable } from '../shared/parts'
import { WeekMarks } from '../shared/WeekMarks'
import { ClassHead, ClassTabs } from './Work'

export function GradesPage() {
  const { param } = useSessions()
  const q = useGet<MyGradeSummary[]>(`/me/grades${query({ academic_session: param })}`)
  useOpened(q.data ? 'grades' : null, q.data?.map((r) => r.offering.id)) // the grades of all these subjects stand here
  return (
    <>
      <PageHead title="My grades"><SessionPicker /></PageHead>
      <Load q={q}>
        {(rows) => rows.length === 0 ? <Empty>You have no classes in this session yet.</Empty> : (
          <>
          <div className="scroll">
            <table className="table same-width">
              <thead><tr><th>Subject</th><th className="n">Total</th><th className="n">Percent</th><th>Grade</th><th>Status</th></tr></thead>
              <tbody>
                {rows.map(({ offering: o, grade: g, so_far: now }) => (
                  <tr key={o.id}>
                    <td><Link to={`/classes/${o.id}/grades`}><b>{o.subject.name}</b></Link><small>{o.subject.code}</small></td>
                    <td className="n"><Total of={g ?? now} /></td>
                    <td className="n">{g ? `${num(g.percent)}%` : '–'}</td>
                    <td><b>{g?.letter ?? '–'}</b></td>
                    <td>{g ? <Tag kind="good">Final</Tag> : <Tag>So far</Tag>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.some((r) => !r.grade) && <p className="under-list">So far: the total grows with every mark and every class day. Percent and final grade come after the session.</p>}
          <div className="parts-of">
            {rows.map(({ offering: o }) => <PartsOf key={o.id} id={o.id} name={o.subject.name} />)}
          </div>
          </>
        )}
      </Load>
    </>
  )
}

/** What the total of one subject is made of. */
function PartsOf({ id, name }: { id: number; name: string }) {
  const q = useGet<StudentGrades>(`/me/grades/${id}`)
  return <section className="block"><h2>{name}</h2><Load q={q} lines={3}>{(g) => <PartsTable parts={g.parts} soFar={g.so_far} grade={g.grade} />}</Load></section>
}

const Total = ({ of: t }: { of: { total: number | null; max_total: number } }) => (
  <span className="under"><b>{num(t.total)} / {num(t.max_total)}</b><span className="track"><i style={{ width: `${t.max_total ? Math.min(100, ((t.total ?? 0) / t.max_total) * 100) : 0}%` }} /></span></span>
)

export function ClassGradesPage() {
  const { id } = useParams()
  const q = useGet<StudentGrades>(`/me/grades/${id}`)
  return (
    <Load q={q}>
      {(g) => (
        <>
          <ClassHead o={g.offering} />
          <ClassTabs id={g.offering.id} />
          <div className="split total-first">
            <div>
              <WeekMarks g={g} />
            </div>
            <aside>
              <h2>Subject total</h2>
              <PartsTable parts={g.parts} soFar={g.so_far} grade={g.grade} />
              {!g.grade && <Note>{g.session_ended ? 'Your teacher checks the marks and then publishes your final grade.' : 'The total grows with every mark your teacher gives and every day you are present. The final grade comes after the session ends.'}</Note>}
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
