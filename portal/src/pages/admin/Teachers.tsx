import { Link } from 'react-router-dom'
import { query } from '../../lib/api'
import { useGet } from '../../lib/data'
import { sectionName } from '../../lib/format'
import { useSessions } from '../../lib/sessions'
import type { OfferingOut, TeacherOut } from '../../lib/types'
import { Load } from '../../ui/kit'
import { Facts } from '../shared/Profile'
import { PeoplePage } from './People'

export default function TeachersPage() {
  return <PeoplePage kind="teachers" panel={(p, tools) => <TeacherPanel t={p as TeacherOut} tools={tools} />} />
}

function TeacherPanel({ t, tools }: { t: TeacherOut; tools: React.ReactNode }) {
  const { param, chosen } = useSessions()
  const q = useGet<OfferingOut[]>(`/offerings/mine${query({ academic_session: param })}`)
  return (
    <>
      <Facts rows={[['Position', t.designation], ['Program', t.program?.name], ['Phone', t.phone], ['Email', t.email]]} />
      <p><Link to={`/employees/${t.id}`}>Open the full page: details and timetable</Link></p>
      <h3>Classes{chosen && `, ${chosen.name}`}</h3>
      <Load q={q} lines={2}>
        {(all) => {
          const mine = all.filter((o) => o.teachers.some((x) => x.id === t.id))
          return mine.length === 0 ? <p className="mute">No classes in this session.</p> : (
            <ul className="lines">{mine.map((o) => <li key={o.id}><Link className="line" to={`/classes/${o.id}`}><b>{o.subject.name}</b><small>{sectionName(o)}</small></Link></li>)}</ul>
          )
        }}
      </Load>
      {tools}
    </>
  )
}
