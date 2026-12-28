/** What the students ask for (Stage 12b). The admin answers leave and coming back, and checks the rest and sends it on. */
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { fullDate, STUDY } from '../../lib/format'
import type { AdminRequestOut, SectionOut, StudentOut } from '../../lib/types'
import { FormDialog, orNull, type FieldSpec } from '../../ui/form'
import { Button, Dialog, Load, Note } from '../../ui/kit'
import { RequestList, type Tab } from '../shared/RequestList'
import { Breaks, titleOf, twoSteps } from '../shared/requests'
import { SendOnDialog } from './SendOn'

const TABS: Tab[] = [
  { key: 'waiting', name: 'Waiting', search: {}, none: 'No request is waiting.' },
  { key: 'with_office', name: 'With the office', search: { state: 'with_office' }, none: 'The founder and management have nothing to answer.' },
  { key: 'answered', name: 'Answered', search: { state: 'answered' }, none: 'Nothing answered yet.' },
]

export default function RequestsPage() {
  return (
    <RequestList title="Requests" sub="What the students ask for. The student gets your answer as a notification." path="/admin/requests" tabs={TABS} link>
      {(r, close) => <Tools r={r} onClose={close} />}
    </RequestList>
  )
}

function Tools({ r, onClose }: { r: AdminRequestOut; onClose: () => void }) {
  const [asking, setAsking] = useState<'approve' | 'refuse' | 'send' | null>(null)
  const back = r.kind === 'come_back'
  const student = useGet<StudentOut>(back && asking === 'approve' ? `/admin/students/${r.student.id}` : null)
  const sections = useGet<SectionOut[]>(student.data ? `/admin/programs/${student.data.program.id}/sections` : null)
  const decide = useSave<{ approve: boolean; answer: string | boolean | null; section_id?: number }, AdminRequestOut>((v) => api(`/admin/requests/${r.id}/decision`, { json: v }), {
    again: ['/admin', '/approvals', '/students', '/offerings', '/changes'], quiet: true, done: (x) => `${x.status === 'approved' ? 'Approved' : 'Refused'}. ${x.student.full_name} gets a notification`,
  })
  const expected = back ? 'on_break' : 'studying'
  const message: FieldSpec = { name: 'answer', label: 'Message to the student (if you want)', type: 'area', maxLength: 500 }
  const usable = (sections.data ?? []).filter((x) => x.is_active)
  const own = !twoSteps(r) || !r.checked_by // the admin gave this answer, not the office
  return (
    <>
      {r.breaks && <><h3>Study breaks of this student</h3><Breaks b={r.breaks} /></>}
      {r.sent_late && <Note kind="warn">Sent late: the class had already started. You decide if it is still accepted.</Note>}
      {r.status !== 'approved' && r.student.study_status !== expected && <Note kind="warn">The status of this student is “{STUDY[r.student.study_status]}” by now.</Note>}
      {r.status === 'taken_back' && <Note>The student has taken this request back.</Note>}
      {r.status === 'with_office' && <Note>The founder or management answers this. Nothing changes before that.</Note>}
      {r.status === 'approved' && r.kind === 'study_break' && !r.started && <Note>The break starts by itself on {fullDate(r.first_day)}.</Note>}
      {r.status === 'waiting' && (
        <div className="panel-tools">
          {twoSteps(r) ? <Button kind="main" onClick={() => setAsking('send')}>Check and send on</Button> : <Button kind="main" onClick={() => setAsking('approve')}>Approve</Button>}
          <Button onClick={() => setAsking('refuse')}>Refuse</Button>
        </div>
      )}
      {r.change_id && r.answered_at && own && <p className="mute">Was the answer a mistake? <Link to={`/changes?open=${r.change_id}`}>Revert it in the change history</Link>. Then the request waits again.</p>}
      {r.change_id && r.status === 'with_office' && <p className="mute">Sent on by mistake? <Link to={`/changes?open=${r.change_id}`}>Revert it in the change history</Link>.</p>}
      {asking === 'send' && <SendOnDialog studentId={r.student.id} name={r.student.full_name} kind={r.kind as 'section_change' | 'study_break'} request={r} onClose={() => setAsking(null)} onDone={onClose} />}
      {asking === 'approve' && back && !sections.data && <Dialog title="Approve this request?" onClose={() => setAsking(null)}>{student.error ? <Load q={student}>{() => null}</Load> : <Load q={sections}>{() => null}</Load>}</Dialog>}
      {(asking === 'refuse' || (asking === 'approve' && (!back || sections.data))) && (
        <FormDialog title={asking === 'approve' ? 'Approve this request?' : 'Refuse this request?'} save={asking === 'approve' ? 'Approve' : 'Refuse'} onClose={() => setAsking(null)}
          intro={`${titleOf(r)}, ${r.student.full_name}.${asking === 'approve' && back ? ' The student studies again at once, with the same ID and record. Then add them to the classes of the session.' : ''}`}
          fields={asking === 'refuse' ? [{ name: 'answer', label: 'Why?', type: 'area', required: true, maxLength: 500, hint: 'The student reads this' }]
            : back ? [{ name: 'section', label: 'Section', type: 'select', required: true, value: usable.some((x) => x.id === student.data?.section?.id) ? student.data!.section!.id : '', options: [['', 'Choose a section'], ...usable.map((x) => [x.id, `${r.student.program}-${x.name}${x.batch_year ? ` (${x.batch_year})` : ''}`] as [number, string])] }, message]
              : [{ ...message, hint: 'Attendance is not changed. The teacher sees “Approved leave” on the sheet and still marks the student.' }]}
          onSave={async (v) => { await decide.mutateAsync({ approve: asking === 'approve', answer: orNull(v.answer), ...(v.section && { section_id: Number(v.section) }) }); onClose() }} />
      )}
    </>
  )
}
