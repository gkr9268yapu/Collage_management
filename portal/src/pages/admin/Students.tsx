import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, download, query } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { className, fullDate, many, num } from '../../lib/format'
import { useSessions } from '../../lib/sessions'
import type { EnrollResult, HistoryOut, OfferingOut, StudentDetail, StudentOut } from '../../lib/types'
import { FormDialog } from '../../ui/form'
import { Button, Load, TabButtons } from '../../ui/kit'
import { History } from '../shared/History'
import { AttendanceBar } from '../shared/parts'
import { Facts } from '../shared/Profile'
import { PeoplePage } from './People'

export default function StudentsPage() {
  return <PeoplePage kind="students" bulk={(ids, clear) => <EnrolButton ids={ids} onDone={clear} />} panel={(p, tools) => <StudentPanel s={p as StudentOut} tools={tools} />} />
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

function StudentPanel({ s, tools }: { s: StudentOut; tools: React.ReactNode }) {
  const [tab, setTab] = useState<'now' | 'history' | 'details'>('now')
  const history = useGet<HistoryOut>(`/admin/students/${s.id}/history`)
  const { chosen } = useSessions()
  const now = useGet<StudentDetail>(`/students/${s.id}${query({ academic_session: chosen?.id })}`)
  const pdf = useSave(() => download(`/admin/students/${s.id}/history/pdf`))
  return (
    <>
      <TabButtons value={tab} onChange={setTab} items={[['now', 'Overview'], ['history', 'History'], ['details', 'Details']]} />
      {tab === 'now' && (
        <>
          {history.data && <p className="gpa-line"><b>{history.data.gpa === null ? 'No GPA yet' : `${history.data.gpa.toFixed(2)} GPA`}</b> {num(history.data.credits)}{history.data.program.total_credits !== null && ` of ${num(history.data.program.total_credits)}`} credits</p>}
          <h3>{chosen && chosen.status !== 'current' ? chosen.name : 'This session'}</h3>
          <Load q={now} lines={3}>
            {(d) => d.classes.length === 0 ? <p className="mute">No classes in this session.</p> : <>{d.classes.map((c) => <AttendanceBar key={c.offering.id} title={c.offering.subject.name} score={c.attendance.score} />)}<Link to={`/students/${s.id}`}>All work and marks</Link></>}
          </Load>
          {tools}
        </>
      )}
      {tab === 'history' && <><Load q={history}>{(h) => <History h={h} brief />}</Load><Button icon="save" busy={pdf.isPending} onClick={() => pdf.mutate()}>Download PDF</Button></>}
      {tab === 'details' && (
        <Facts rows={[
          ['Program', s.program.name], ['Section', s.section?.name], ['Batch', s.batch_year], ['Phone', s.phone], ['Email', s.email], ['Date of birth', s.date_of_birth && fullDate(s.date_of_birth)],
          ['Guardian', s.guardian_name], ['Guardian phone', s.guardian_phone], ['Address', s.address],
        ]} />
      )}
    </>
  )
}
