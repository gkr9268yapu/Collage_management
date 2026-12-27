import { useState } from 'react'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { className, many } from '../../lib/format'
import { useSessions } from '../../lib/sessions'
import type { EnrollResult, OfferingOut } from '../../lib/types'
import { FormDialog } from '../../ui/form'
import { Button } from '../../ui/kit'
import { PeoplePage } from './People'
import { LeaveDialog } from './StudentStatus'

export default function StudentsPage() {
  return <PeoplePage kind="students" bulk={(ids, clear) => <><EnrolButton ids={ids} onDone={clear} /><PassOutButton ids={ids} onDone={clear} /></>} />
}

function PassOutButton({ ids, onDone }: { ids: number[]; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button small onClick={() => setOpen(true)}>Mark as passed out</Button>
      {open && <LeaveDialog status="passed_out" ids={ids} onClose={() => setOpen(false)} onDone={onDone} />}
    </>
  )
}

function EnrolButton({ ids, onDone }: { ids: number[]; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const { sessions } = useSessions()
  const { data } = useGet<OfferingOut[]>(open ? '/admin/offerings' : null)
  const usable = (data ?? []).filter((o) => sessions.find((s) => s.id === o.academic_session.id)?.status !== 'completed')
  const enrol = useSave((id: string) => api<EnrollResult>(`/admin/offerings/${id}/enrollments`, { json: { student_ids: ids } }), {
    again: ['/admin/offerings', '/offerings', '/students'], quiet: true,
    done: (r) => `${many(r.enrolled, 'student')} enrolled${r.already_enrolled ? `, ${r.already_enrolled} were already in the class` : ''}`,
  })
  return (
    <>
      <Button small onClick={() => setOpen(true)}>Enrol in a class</Button>
      {open && data && (
        <FormDialog title={`Enrol ${many(ids.length, 'student')}`} save="Enrol" onClose={() => setOpen(false)}
          fields={[{ name: 'class', label: 'Class', type: 'select', required: true, options: [['', 'Choose a class'], ...usable.map((o) => [o.id, `${className(o)}, ${o.academic_session.name}`] as [number, string])] }]}
          onSave={async (v) => { await enrol.mutateAsync(String(v.class)); onDone() }} />
      )}
    </>
  )
}
