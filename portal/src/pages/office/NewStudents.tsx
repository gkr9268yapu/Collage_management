/** New students: accepted by admission, or back after dropping out. The admin chooses the section, then Enrollment makes the
 * login (Stage 14). The founder only looks. */
import { useState } from 'react'
import { api, ApiError } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { many, when } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { NewStudent, NewStudentsOut, PlacedOut, PlacedStudent, SectionChoice } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { Button, Empty, Load, Note, PageHead, TabButtons, Tag } from '../../ui/kit'
import { Phone, useChosen } from './common'

const again = ['/new-students', '/student-logins', '/applications', '/admin/students', '/students', '/offerings', '/changes', '/reports']
const keyOf = (s: NewStudent) => (s.applicant_id ? `a${s.applicant_id}` : `s${s.student_id}`)

export default function NewStudentsPage() {
  const works = useMe().levels.includes('admin')
  const { get, choose } = useChosen()
  const q = useGet<NewStudentsOut>('/new-students')
  return (
    <>
      <PageHead title="New students" sub={works ? 'Accepted students without a section. Tick them, then choose the section.' : 'Accepted students, and their sections. You can only look here.'} />
      <Load q={q} lines={8}>
        {(d) => {
          const program = d.programs.find((p) => String(p.id) === get('program')) ?? d.programs.find((p) => p.waiting > 0) ?? d.programs[0]
          if (!program) return <Empty>No programs yet.</Empty>
          return (
            <>
              <TabButtons value={String(program.id)} onChange={(v) => choose({ program: v })} items={d.programs.map((p) => [String(p.id), `${p.code} (${p.waiting})`])} />
              <Waiting key={program.id} works={works} students={d.students.filter((s) => s.program_id === program.id)} sections={d.sections.filter((s) => s.program_id === program.id)} program={program.code} />
              <Placed works={works} list={d.placed} />
            </>
          )
        }}
      </Load>
    </>
  )
}

function Waiting({ works, students, sections, program }: { works: boolean; students: NewStudent[]; sections: SectionChoice[]; program: string }) {
  const confirm = useConfirm()
  const [ticked, setTicked] = useState<string[]>([])
  const [chosen, setChosen] = useState<number | null>(null)
  const picked = students.filter((s) => ticked.includes(keyOf(s))) // who was placed meanwhile falls out
  const section = sections.find((s) => s.id === chosen)
  const place = useSave(async (): Promise<PlacedOut | null> => {
    const send = (full_ok: boolean) => api<PlacedOut>('/new-students/section', { json: {
      applicant_ids: picked.flatMap((s) => s.applicant_id ?? []), student_ids: picked.flatMap((s) => (s.applicant_id ? [] : s.student_id ?? [])), section_id: chosen, full_ok } })
    try {
      return await send(false)
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 409 && / has \d+ seats? and /.test(e.message))) throw e
      return await confirm({ title: 'The section is full', text: `${e.message}. Put them in anyway?`, yes: 'Put them in' }) ? send(true) : null
    }
  }, { again, done: (r) => (r ? `${many(r.students.length, 'student')} joined section ${r.section}. ${r.classes.length ? '' : 'They are in no class yet. '}Enrollment got a notification` : undefined), then: (r) => { if (r) setTicked([]) } })
  const notBack = useSave((s: NewStudent) => api(`/new-students/${s.student_id}`, { method: 'DELETE' }), { again, done: (_, s) => `${s.full_name} stays dropped out` })
  const askNotBack = async (s: NewStudent) => {
    if (await confirm({ title: `${s.full_name} does not come back?`, text: 'The student leaves this list and stays dropped out. You can bring the student back again later.', yes: 'Does not come back' })) notBack.mutate(s)
  }
  if (!students.length) return <Empty>Nobody of {program} waits for a section.</Empty>
  const list = (
    <section className="block">
      <div className="block-head"><h2>Wait for a section</h2><span className="mute">{many(students.length, 'student')}</span></div>
      <div className="scroll">
        <table className={works ? 'table pick' : 'table'}>
          <thead><tr>
            {works && <th className="tick"><input type="checkbox" aria-label="Tick everybody" checked={picked.length === students.length} onChange={(e) => setTicked(e.target.checked ? students.map(keyOf) : [])} /></th>}
            <th>Name</th><th>Wants to start in</th><th className="wide-only">Wish</th><th className="wide-only">Phone</th>
          </tr></thead>
          <tbody>
            {students.map((s) => {
              const key = keyOf(s), on = ticked.includes(key), turn = () => setTicked(on ? ticked.filter((x) => x !== key) : [...ticked, key])
              return (
                <tr key={key} className={on ? 'on' : ''} onClick={works ? turn : undefined}>
                  {works && <td className="tick" onClick={(e) => e.stopPropagation()}><input type="checkbox" aria-label={`Tick ${s.full_name}`} checked={on} onChange={turn} /></td>}
                  <td><b>{s.full_name}</b>{s.student_id
                    ? <small><Tag kind="warn">Comes back</Tag> ID {s.student_no}{s.old_section && `, was in ${s.old_section}`}. {s.reason}{works && <> <button type="button" className="link" disabled={notBack.isPending} onClick={(e) => { e.stopPropagation(); void askNotBack(s) }}>Does not come back</button></>}</small>
                    : <small>Accepted {when(s.since)}</small>}</td>
                  <td>{s.session ?? <span className="mute">{s.student_id ? '–' : 'Not known'}</span>}</td><td className="wide-only">{s.wish ?? <span className="mute">–</span>}</td><td className="wide-only"><Phone n={s.phone} /></td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
  if (!works) return list
  return (
    <div className="split">
      {list}
      <aside>
        <h2>Choose the section</h2>
        {!sections.length ? <p className="mute">{program} has no section yet. Add one under Programs.</p> : (
          <form onSubmit={(e) => { e.preventDefault(); place.mutate() }}>
            <fieldset className="section-choices"><legend className="unseen">Section</legend>
              {sections.map((s) => {
                const full = s.seats !== null && s.students >= s.seats
                return (
                  <label key={s.id} className={s.id === chosen ? 'on' : ''}>
                    <input type="radio" name="section" checked={s.id === chosen} onChange={() => setChosen(s.id)} />
                    <span><b>Section {s.name}</b><small>{s.classes.length ? s.classes.map((c) => <span key={c}>{c}</span>) : 'No classes yet'}</small></span>
                    <span className="seats">{s.seats === null ? many(s.students, 'student') : `${s.students} of ${s.seats}`}{full && <Tag kind="bad">Full</Tag>}</span>
                  </label>
                )
              })}
            </fieldset>
            {section && !section.classes.length && <Note>Section {section.name} has no classes now. When you add classes for the whole section, these students are in them.</Note>}
            <Button type="submit" kind="main" busy={place.isPending} disabled={!picked.length || !section}>{picked.length && section ? `Put ${many(picked.length, 'student')} in section ${section.name}` : 'Put them in the section'}</Button>
            {!picked.length && <p className="mute small-print">Tick the students first.</p>}
          </form>
        )}
      </aside>
    </div>
  )
}

function Placed({ works, list }: { works: boolean; list: PlacedStudent[] }) {
  const confirm = useConfirm()
  const back = useSave((p: PlacedStudent) => api(`/new-students/${p.student_id}/put-back`, { method: 'POST' }), { again, done: (_, p) => `${p.full_name} waits for a section again` })
  const ask = async (p: PlacedStudent) => {
    if (await confirm({ title: `Put ${p.full_name} back in the list?`, text: `Use this when section ${p.section} was wrong. The student leaves its classes, and you choose the section again.`, yes: 'Put back' })) back.mutate(p)
  }
  if (!list.length) return null
  return (
    <section className="block placed">
      <h2>Have a section, wait for the login</h2>
      <p className="mute">They are in the classes of the section, from the session they chose on. Enrollment makes the ID and the login.</p>
      <div className="scroll">
        <table className="table">
          <thead><tr><th>Name</th><th>Section</th><th>Section chosen</th>{works && <th />}</tr></thead>
          <tbody>
            {list.map((p) => (
              <tr key={p.student_id}>
                <td><b>{p.full_name}</b>{p.came_back && <small>Came back</small>}</td><td>{p.program}-{p.section}</td><td>{when(p.placed_at)}</td>
                {works && <td className="end">{p.stays ? <span className="mute">{p.stays}</span> : <Button small disabled={back.isPending} onClick={() => ask(p)}>Put back in the list</Button>}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
