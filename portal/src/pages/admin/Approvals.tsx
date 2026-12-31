/** Section changes and study breaks that an admin has checked. The founder, or management with this right, answers (Stage 12b). */
import { useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { answersLeave, answersRequests } from '../../lib/access'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { fullDate } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { AdminRequestOut, SectionMoves } from '../../lib/types'
import { FormDialog, orNull } from '../../ui/form'
import { Button, Load, Note } from '../../ui/kit'
import { LeaveApprovals } from '../hr/LeaveApprovals'
import { RequestList, type Tab } from '../shared/RequestList'
import { Breaks, fromWhen, Moves, titleOf } from '../shared/requests'

const TABS: Tab[] = [
  { key: 'waiting', name: 'Waiting', search: {}, none: 'No request is waiting for an answer.' },
  { key: 'answered', name: 'Answered', search: { answered: 'true' }, none: 'Nothing answered yet.' },
]

/** Two kinds of answers: what students ask for, and the leave of employees. Who may answer only one of them sees only that one. */
export default function ApprovalsPage() {
  const me = useMe()
  const [params, setParams] = useSearchParams()
  const both = answersRequests(me) && answersLeave(me)
  const leave = answersLeave(me) && (!both || params.get('list') === 'leave')
  const lists = both && <div className="seg text lists" role="radiogroup" aria-label="Which approvals?">{([['', 'Requests of students'], ['leave', 'Leave of employees']] as const).map(([v, name]) => (
    <button key={v} type="button" role="radio" aria-checked={(v === 'leave') === leave} className={(v === 'leave') === leave ? 'on' : ''} onClick={() => setParams(v ? { list: v } : {}, { replace: true })}>{name}</button>
  ))}</div>
  return leave ? <LeaveApprovals lists={lists} /> : <StudentApprovals lists={lists} />
}

function StudentApprovals({ lists }: { lists: ReactNode }) {
  return (
    <RequestList title="Approvals" sub="Section changes and study breaks that an admin has checked. One answer is enough, and nothing changes before it." path="/approvals" tabs={TABS} lists={lists}>
      {(r, close) => <Answer r={r} onClose={close} />}
    </RequestList>
  )
}

function Answer({ r, onClose }: { r: AdminRequestOut; onClose: () => void }) {
  const [asking, setAsking] = useState<'agree' | 'refuse' | null>(null)
  const open = r.status === 'with_office'
  const moves = useGet<SectionMoves>(open && r.kind === 'section_change' ? `/approvals/${r.id}/section-moves` : null)
  const decide = useSave<{ approve: boolean; answer: string | boolean | null }, AdminRequestOut>((v) => api(`/approvals/${r.id}/decision`, { json: v }), {
    again: ['/approvals', '/changes', '/admin', '/students', '/offerings'], quiet: true, done: (x) => `${x.status === 'approved' ? 'Agreed' : 'Refused'}. ${x.student.full_name} gets a notification`,
  })
  const what = r.kind === 'study_break'
    ? 'During the break the student can only read. Running classes end without a grade and stay in the history as “Study break”.'
    : r.takes_effect === 'now' ? 'The classes change at once, as shown on the page.' : 'The student finishes this session in the old section.'
  return (
    <>
      {r.breaks && <><h3>Study breaks of this student</h3><Breaks b={r.breaks} /></>}
      {open && r.kind === 'section_change' && <><h3>What happens: {fromWhen(r).toLowerCase()}</h3><Load q={moves} lines={3}>{(m) => <Moves m={m} takes={r.takes_effect} marks={r.marks_rule} />}</Load></>}
      {r.status === 'taken_back' && <Note>The student has taken this request back.</Note>}
      {r.status === 'waiting' && <Note>This request is with the admin again.</Note>}
      {open && (r.why_not ? <Note kind="warn">{r.why_not}.</Note>
        : <div className="panel-tools"><Button kind="main" onClick={() => setAsking('agree')}>Agree</Button><Button onClick={() => setAsking('refuse')}>Refuse</Button></div>)}
      {r.status === 'approved' && r.kind === 'study_break' && !r.started && <Note>The break starts by itself on {fullDate(r.first_day)}.</Note>}
      {r.change_id && r.answered_at && <p className="mute">Was the answer a mistake? <Link to={`/changes?open=${r.change_id}`}>Revert it in the change history</Link>. Then the request waits again.</p>}
      {asking && (
        <FormDialog title={asking === 'agree' ? 'Agree to this request?' : 'Refuse this request?'} save={asking === 'agree' ? 'Agree' : 'Refuse'} onClose={() => setAsking(null)}
          intro={`${titleOf(r)}, ${r.student.full_name}.${asking === 'agree' ? ` ${what}` : ''}`}
          fields={[asking === 'agree' ? { name: 'answer', label: 'Message to the student (if you want)', type: 'area', maxLength: 500 } : { name: 'answer', label: 'Why?', type: 'area', required: true, maxLength: 500, hint: 'The student reads this' }]}
          onSave={async (v) => { await decide.mutateAsync({ approve: asking === 'agree', answer: orNull(v.answer) }); onClose() }} />
      )}
    </>
  )
}
