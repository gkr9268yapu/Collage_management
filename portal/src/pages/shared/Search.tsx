import { Link, useSearchParams } from 'react-router-dom'
import { query } from '../../lib/api'
import { everything, isAdmin } from '../../lib/access'
import { useGet } from '../../lib/data'
import { useMe } from '../../lib/session'
import type { SearchHit, SearchOut } from '../../lib/types'
import { Empty, Load, PageHead } from '../../ui/kit'

export const KIND_NAME: Record<string, string> = { class: 'Class', assignment: 'Assignment', dq: 'DQ', student: 'Student', teacher: 'Teacher', subject: 'Subject' }
const PLURAL: Record<string, string> = { class: 'Classes', assignment: 'Assignments', dq: 'Discussion questions', student: 'Students', teacher: 'Teachers', subject: 'Subjects' }

export function hitLink(h: SearchHit, admin: boolean): string {
  if (h.kind === 'class') return `/classes/${h.id}`
  if (h.kind === 'assignment' || h.kind === 'dq') return `/work/${h.id}`
  if (h.kind === 'student') return admin ? `/students?open=${h.id}` : `/students/${h.id}`
  if (h.kind === 'teacher') return `/teachers?open=${h.id}`
  return `/courses/programs/${h.program_id}`
}

export function SearchPage() {
  const me = useMe()
  const q = useSearchParams()[0].get('q') ?? ''
  const found = useGet<SearchOut>(`/search${query({ q, everything: everything(me) })}`)
  return (
    <>
      <PageHead title={`Results for “${q}”`} />
      <Load q={found}>
        {({ hits }) =>
          hits.length === 0 ? <Empty>Nothing found. Try a name, an ID or a subject code.</Empty> : (
            Object.keys(PLURAL).filter((k) => hits.some((h) => h.kind === k)).map((k) => (
              <section key={k} className="block">
                <h2>{PLURAL[k]}</h2>
                <ul className="lines">
                  {hits.filter((h) => h.kind === k).map((h) => (
                    <li key={h.id}><Link className="line" to={hitLink(h, isAdmin(me))}><b>{h.title}</b><small>{h.subtitle}</small></Link></li>
                  ))}
                </ul>
              </section>
            ))
          )
        }
      </Load>
    </>
  )
}
