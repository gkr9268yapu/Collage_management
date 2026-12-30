import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { many, num, sectionName } from '../../lib/format'
import type { EnrollImportResult, EnrollResult, OfferingOut, SettingOut, SummaryOut, UserBrief } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FormDialog, numOrNull } from '../../ui/form'
import { Button, Dialog, Empty, IconButton, Load, Person, SearchBox, useSettled } from '../../ui/kit'
import { MarksOfClass } from '../staff/ClassParts'
import { Joined, SoFar } from '../staff/Classes'
import { ImportDialog } from './common'
import { TimesOfClass } from './ClassTimes'
import { usePeople, type Kind } from './People'

/** Admin: the teachers and students of one class. */
export function ManageClass({ o }: { o: OfferingOut }) {
  const base = `/admin/offerings/${o.id}`
  const go = useNavigate()
  const confirm = useConfirm()
  const [open, setOpen] = useState<'students' | 'import' | 'marks' | null>(null)
  const [find, setFind] = useState('')
  const close = () => setOpen(null)
  const again = ['/offerings', '/admin/offerings', '/students']
  const roster = useGet<SummaryOut>(`/offerings/${o.id}/attendance/summary`)
  const enrolled = roster.data?.students.filter((s) => s.enrolled) ?? []
  const said = (r: EnrollResult) => `${many(r.enrolled, 'student')} enrolled${r.already_enrolled ? `, ${r.already_enrolled} were already in the class` : ''}`

  const addStudent = useSave((id: number) => api<EnrollResult>(`${base}/enrollments`, { json: { student_ids: [id] } }), { again, done: said })
  const whole = useSave(() => api<EnrollResult>(`${base}/enrollments/whole-section`, { method: 'POST' }), { again, done: said })
  const dropStudent = useSave((id: number) => api(`${base}/enrollments/${id}`, { method: 'DELETE' }), { again, done: 'Removed from the class' })
  const remove = useSave(() => api(base, { method: 'DELETE' }), { again: ['/offerings', '/admin/offerings', '/announcements'], done: 'Class deleted', then: () => go('/courses') })
  const marks = useSave((n: number | null) => api(base, { method: 'PUT', json: { subject_id: o.subject.id, section_id: o.section.id, academic_session_id: o.academic_session.id, attendance_max_marks: n } }), { again, done: 'Saved', quiet: true })
  const usual = useGet<SettingOut[]>('/admin/settings').data?.find((s) => s.key === 'attendance_max_marks')?.value

  return (
    <div className="split">
      <section>
        <div className="block-head">
          <h2>Students</h2>
          <div className="actions">
            <Button small busy={whole.isPending} onClick={() => whole.mutate()}>Enrol all of section {o.section.name}</Button>
            <Button small icon="plus" onClick={() => setOpen('students')}>Add students</Button>
            <Button small icon="up" onClick={() => setOpen('import')}>Import</Button>
          </div>
        </div>
        <Load q={roster}>
          {() => enrolled.length === 0 ? <Empty>No students are in this class yet.</Empty> : (
            <>
              <div className="filters"><SearchBox value={find} onChange={setFind} placeholder="Find a student" /><span className="mute total">{many(enrolled.length, 'student')}</span></div>
              <div className="scroll">
                <table className="table id-first">
                  <thead><tr><th>ID</th><th>Student</th><th>Joined</th><th className="n">Present so far</th><th /></tr></thead>
                  <tbody>
                    {enrolled.filter((s) => `${s.full_name} ${s.student_no}`.toLowerCase().includes(find.trim().toLowerCase())).map((s) => (
                      <tr key={s.student_id}>
                        <td className="mute">{s.student_no}</td><td><Person person={{ id: s.student_id, full_name: s.full_name, photo_id: s.photo_id }} to={`/students/${s.student_id}`} /></td><td><Joined s={s} start={roster.data!.session_start} /></td><td className="n"><SoFar s={s} /></td>
                        <td className="end"><IconButton icon="x" label={`Remove ${s.full_name} from the class`} onClick={async () => { if (await confirm({ title: `Remove ${s.full_name} from this class?`, text: 'Attendance, answers and marks are kept, and come back if you enrol the student again.', yes: 'Remove', danger: true })) dropStudent.mutate(s.student_id) }} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </Load>
      </section>
      <aside>
        <ClassTeachers o={o} base={base} />
        <TimesOfClass o={o} />
        <MarksOfClass o={o} canEdit />
        <h2>Attendance marks</h2>
        <p>Full attendance gives {num(o.attendance_max_marks ?? Number(usual))} marks{o.attendance_max_marks === null ? ', like every class' : ' in this class'}.</p>
        <Button small onClick={() => setOpen('marks')}>Change</Button>
        <div className="danger-zone"><Button kind="quiet" className="bad-text" busy={remove.isPending} onClick={async () => { if (await confirm({ title: 'Delete this class?', text: 'Only a class without students and records can be deleted. You can bring it back on the page Change history.', yes: 'Delete', danger: true })) remove.mutate() }}>Delete class</Button></div>
      </aside>
      {open === 'students' && <PickPerson kind="students" title={`Add students to ${o.subject.name}`} taken={enrolled.map((s) => s.student_id)} onPick={(id) => addStudent.mutate(id)} onClose={close} />}
      {open === 'import' && (
        <ImportDialog<EnrollImportResult> title={`Enrol students, ${sectionName(o)}`} path={`${base}/enrollments/import`} columns="student_no" example="115472"
          help={<p>One student ID per row. The students must have accounts already.</p>} preview={(r) => <p><b>{many(r.enrolled, 'student')} will be enrolled</b>{r.already_enrolled > 0 && `, ${r.already_enrolled} are already in the class`}</p>}
          result={(r) => <p><b>{said(r)}</b></p>} onDone={() => void roster.refetch()} onClose={close} />
      )}
      {open === 'marks' && (
        <FormDialog title="Attendance marks for this class" onClose={close} fields={[{ name: 'max', label: 'Marks for full attendance', type: 'number', min: 1, max: 1000, value: o.attendance_max_marks, hint: `Empty: the college’s usual ${num(Number(usual))}` }]}
          onSave={(v) => marks.mutateAsync(numOrNull(v.max))} />
      )}
    </div>
  )
}

/** The teachers of one class. The admin searches all teachers; a head of program (`choices`) chooses from a list. */
export function ClassTeachers({ o, base, choices }: { o: OfferingOut; base: string; choices?: boolean }) {
  const confirm = useConfirm()
  const [open, setOpen] = useState(false)
  const again = ['/offerings', '/admin/offerings', '/students']
  const add = useSave((id: number) => api(`${base}/teachers`, { json: { teacher_id: id } }), { again, done: 'Teacher added', then: () => setOpen(false) })
  const drop = useSave((id: number) => api(`${base}/teachers/${id}`, { method: 'DELETE' }), { again, done: 'Teacher removed' })
  const pick = { title: 'Add teacher', taken: o.teachers.map((t) => t.id), onPick: (id: number) => add.mutate(id), onClose: () => setOpen(false) }
  return (
    <section>
      <div className="block-head"><h2>Teachers</h2><Button small icon="plus" onClick={() => setOpen(true)}>Add teacher</Button></div>
      {o.teachers.length === 0 && <p className="soon">No teacher yet.</p>}
      <ul className="lines">
        {o.teachers.map((t) => (
          <li key={t.id} className="spread"><Person person={t} sub={t.login_id} />
            <IconButton icon="x" label={`Remove ${t.full_name}`} onClick={async () => { if (await confirm({ title: `Remove ${t.full_name} from this class?`, text: 'They will no longer see this class.', yes: 'Remove', danger: true })) drop.mutate(t.id) }} />
          </li>
        ))}
      </ul>
      {open && (choices ? <PickTeacher path={`${base}/teacher-choices`} {...pick} /> : <PickPerson kind="teachers" {...pick} />)}
    </section>
  )
}

interface Pick { title: string; taken: number[]; onPick: (id: number) => void; onClose: () => void }
function PickTeacher({ path, title, taken, onPick, onClose }: Pick & { path: string }) {
  const [find, setFind] = useState('')
  const q = useGet<UserBrief[]>(path)
  return (
    <Dialog title={title} onClose={onClose}>
      <SearchBox value={find} onChange={setFind} placeholder="Name or ID" />
      <Load q={q}>{(all) => <PickList people={all.filter((p) => `${p.full_name} ${p.login_id}`.toLowerCase().includes(find.trim().toLowerCase())).map((p) => ({ ...p, sub: p.login_id }))} taken={taken} onPick={onPick} />}</Load>
      <div className="dialog-actions"><Button kind="main" onClick={onClose}>Done</Button></div>
    </Dialog>
  )
}

const PickList = ({ people, taken, onPick }: { people: { id: number; full_name: string; photo_id?: number | null; sub: string }[] } & Omit<Pick, 'title' | 'onClose'>) => (
  <ul className="lines pick-list">
    {people.map((p) => <li key={p.id} className="spread"><Person person={p} sub={p.sub} />{taken.includes(p.id) ? <span className="mute">In the class</span> : <Button small onClick={() => onPick(p.id)}>Add</Button>}</li>)}
    {!people.length && <li className="mute">Nobody found.</li>}
  </ul>
)

/** Search a person and add them; the window stays open so several can be added. */
function PickPerson({ kind, title, taken, onPick, onClose }: Pick & { kind: Kind }) {
  const [find, setFind] = useState('')
  const q = usePeople(kind, { search: useSettled(find.trim()), limit: 30 })
  return (
    <Dialog title={title} onClose={onClose}>
      <SearchBox value={find} onChange={setFind} placeholder="Name or ID" />
      <Load q={q}>
        {({ people }) => <PickList people={people.map((p) => ({ ...p, sub: `${p.login_id}${p.program ? `, ${p.program.code}` : ''}` }))} taken={taken} onPick={onPick} />}
      </Load>
      <div className="dialog-actions"><Button kind="main" onClick={onClose}>Done</Button></div>
    </Dialog>
  )
}
