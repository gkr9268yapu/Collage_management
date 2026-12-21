import { useGet } from '../../lib/data'
import type { MyTeacherOut } from '../../lib/types'
import { Avatar, Empty, Load, PageHead } from '../../ui/kit'

export function MyTeachersPage() {
  const q = useGet<MyTeacherOut[]>('/me/teachers')
  return (
    <>
      <PageHead title="My teachers" sub="This session" />
      <Load q={q}>
        {(rows) => {
          if (!rows.length) return <Empty>No teachers yet. They show here when your classes start.</Empty>
          const people = [...new Map(rows.map((r) => [r.teacher_id, r])).values()]
          return (
            <ul className="people">
              {people.map((t) => (
                <li key={t.teacher_id}>
                  <Avatar person={{ id: t.teacher_id, full_name: t.full_name, photo_id: t.photo_id }} size={64} />
                  <div>
                    <h2>{t.full_name}</h2>
                    {t.designation && <p className="mute">{t.designation}</p>}
                    {rows.filter((r) => r.teacher_id === t.teacher_id).map((r) => <p key={r.offering_id}>{r.subject_name}</p>)}
                    {t.email && <a href={`mailto:${t.email}`}>{t.email}</a>}
                  </div>
                </li>
              ))}
            </ul>
          )
        }}
      </Load>
    </>
  )
}
