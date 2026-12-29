/** Dropped out, passed out, and bringing back from both or from a study break (Stage 12a, 12b). The server checks everything again. */
import { useQuery } from '@tanstack/react-query'
import { api, type ApiError } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { isoDay, many } from '../../lib/format'
import type { SectionOut, StatusCheck, StudentFullOut, StudentOut } from '../../lib/types'
import { FormDialog, orNull } from '../../ui/form'
import { Dialog, Load, Note } from '../../ui/kit'

export type Leaving = 'dropped_out' | 'passed_out'
const again = ['/new-students', '/students', '/admin/students', '/admin/requests', '/admin/offerings', '/offerings']

/** Every class with the number of these students in it. */
function countedClasses(list: StatusCheck[]) {
  const count = new Map<string, number>()
  for (const c of list.flatMap((s) => s.classes)) count.set(c, (count.get(c) ?? 0) + 1)
  return [...count]
}

export function LeaveDialog({ status, ids, onClose, onDone }: { status: Leaving; ids: number[]; onClose: () => void; onDone?: () => void }) {
  const today = isoDay(new Date())
  const check = useQuery<StatusCheck[], ApiError>({
    queryKey: ['status-check', status, ...ids], gcTime: 0, retry: false,
    queryFn: () => api<StatusCheck[]>('/admin/students/status?preview=true', { json: { student_ids: ids, status, on_date: today } }),
  })
  const dropped = status === 'dropped_out'
  const word = dropped ? 'dropped out' : 'passed out'
  const save = useSave((v: Record<string, string | boolean>) => api<StatusCheck[]>('/admin/students/status', { json: { student_ids: ids, status, on_date: v.date, reason: orNull(v.reason) } }), {
    again, quiet: true, done: (r) => (r.length === 1 ? `${r[0]!.full_name} is marked as ${word}` : `${r.length} students are marked as ${word}`),
  })
  if (!check.data) return <Dialog title={`Mark as ${word}`} onClose={onClose}><Load q={check}>{() => null}</Load></Dialog>
  const one = check.data.length === 1 ? check.data[0]! : null
  const classes = countedClasses(check.data)
  const who = one?.full_name ?? many(check.data.length, 'student')
  return (
    <FormDialog title={`Mark ${who} as ${word}`} save={`Mark as ${word}`} onClose={onClose}
      intro={dropped
        ? 'The login closes at once. Attendance, marks and work stay in the record. Is it only a stop for some time? Then ask for a study break instead.'
        : `${one ? 'The login stays, but it' : 'The logins stay, but they'} can only read: old classes, marks, messages and the academic history.`}
      before={classes.length > 0 && (
        <Note kind="warn">
          {dropped ? `${who} leaves these classes, without a grade:` : `${one ? `${who} is` : 'Some students are'} still in classes that are not finished. ${one ? 'They leave' : 'These students leave'} them without a grade:`}
          <ul className="plain-list">{classes.map(([c, n]) => <li key={c}>{c}{!one && ` (${many(n, 'student')})`}</li>)}</ul>
        </Note>
      )}
      fields={[
        { name: 'date', label: dropped ? 'Last day' : 'Date of passing out', type: 'date', value: today, max: today, required: true },
        { name: 'reason', label: dropped ? 'Reason' : 'Note (if you want)', type: 'area', required: dropped, maxLength: 500, hint: 'Only the office sees this, not the student and not the teachers.' },
      ]}
      onSave={async (v) => { await save.mutateAsync(v); onDone?.() }} />
  )
}

export function BringBackDialog(props: { student: StudentOut; onClose: () => void }) {
  return props.student.study_status === 'dropped_out' ? <ToNewStudents {...props} /> : <StudyAgain {...props} />
}

/** After dropping out: the same way as a new student, with the same ID (3.5). */
function ToNewStudents({ student: s, onClose }: { student: StudentOut; onClose: () => void }) {
  const save = useSave((v: Record<string, string | boolean>) => api<StudentFullOut>(`/admin/students/${s.id}/bring-back`, { json: { reason: v.reason } }), {
    again, quiet: true, done: `${s.full_name} waits on the page New students now`,
  })
  return (
    <FormDialog title={`Bring ${s.full_name} back`} save="Bring back" onClose={onClose}
      intro="The student goes to the page New students. You choose a section there, then Enrollment opens the login. The ID and the whole record stay the same. Was it only a mistake? Then revert it on the page Change history: that also puts the classes back."
      fields={[{ name: 'reason', label: 'Reason', type: 'area', required: true, maxLength: 500 }]}
      onSave={(v) => save.mutateAsync(v)} />
  )
}

function StudyAgain({ student: s, onClose }: { student: StudentOut; onClose: () => void }) {
  const sections = useGet<SectionOut[]>(`/admin/programs/${s.program.id}/sections`)
  const save = useSave((v: Record<string, string | boolean>) => api<StudentFullOut>(`/admin/students/${s.id}/bring-back`, { json: { section_id: Number(v.section), reason: v.reason } }), {
    again, quiet: true, done: `${s.full_name} studies again. Now add them to the classes of the session`,
  })
  if (!sections.data) return <Dialog title={`Bring ${s.full_name} back`} onClose={onClose}><Load q={sections}>{() => null}</Load></Dialog>
  const usable = sections.data.filter((x) => x.is_active)
  return (
    <FormDialog title={`Bring ${s.full_name} back`} save="Bring back" onClose={onClose}
      intro="The student studies again with the same ID and the same record, and the login opens. Was it only a mistake? Then revert it on the page Change history: that also puts the classes back."
      fields={[
        { name: 'section', label: 'Section', type: 'select', required: true, value: usable.some((x) => x.id === s.section?.id) ? s.section!.id : '', options: [['', 'Choose a section'], ...usable.map((x) => [x.id, `${s.program.code}-${x.name}${x.batch_year ? ` (${x.batch_year})` : ''}`] as [number, string])] },
        { name: 'reason', label: 'Reason', type: 'area', required: true, maxLength: 500 },
      ]}
      onSave={(v) => save.mutateAsync(v)} />
  )
}
