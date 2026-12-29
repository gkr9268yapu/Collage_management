/** Results: how far the people came, for each session and program. Only numbers, for Inquiry and Admission (Stage 14). */
import { useGet } from '../../lib/data'
import type { ResultRow } from '../../lib/types'
import { Empty, Load, PageHead } from '../../ui/kit'

const STEPS = ['asked', 'applied', 'accepted', 'enrolled'] as const
const sum = (rows: ResultRow[]) => STEPS.map((k) => rows.reduce((n, r) => n + r[k], 0))
const share = ([asked = 0, , , enrolled = 0]: number[]) => (asked ? `${Math.round((enrolled / asked) * 100)}%` : '–')

export default function ResultsPage() {
  const q = useGet<ResultRow[]>('/applicants/results')
  return (
    <>
      <PageHead title="Results" sub="How far the people came who asked or applied, by the session they want to start in." />
      <Load q={q}>
        {(rows) => {
          if (!rows.length) return <Empty>Nobody has asked yet.</Empty>
          const sessions = [...new Set(rows.map((r) => r.session))]
          return sessions.map((s) => {
            const mine = rows.filter((r) => r.session === s), all = sum(mine)
            return (
              <section key={s ?? ''} className="block">
                <h2>{s ?? 'No session chosen'}</h2>
                <div className="scroll">
                  <table className="table results">
                    <thead><tr><th>Program</th><th className="n">Asked</th><th className="n">Applied</th><th className="n">Accepted</th><th className="n">Enrolled</th><th className="n">Share enrolled</th></tr></thead>
                    <tbody>{mine.map((r) => <tr key={r.program}><td><b>{r.program}</b></td>{sum([r]).map((n, i) => <td key={STEPS[i]} className="n">{n}</td>)}<td className="n">{share(sum([r]))}</td></tr>)}</tbody>
                    {mine.length > 1 && <tfoot><tr><td>All programs</td>{all.map((n, i) => <td key={STEPS[i]} className="n">{n}</td>)}<td className="n">{share(all)}</td></tr></tfoot>}
                  </table>
                </div>
              </section>
            )
          })
        }}
      </Load>
    </>
  )
}
