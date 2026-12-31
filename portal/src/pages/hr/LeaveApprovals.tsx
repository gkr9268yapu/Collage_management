/** Leave of employees on the page Approvals: HR has checked it, the founder or management answers (Stage 16). */
import { useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { seesEmployees } from '../../lib/access'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { dayMonth, many } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { LeaveFull } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FormDialog, orNull } from '../../ui/form'
import { Button, Dialog, IconButton, Load, Note, PageHead, Person, TabButtons } from '../../ui/kit'
import { datesOf, DayBoxes, LeaveClasses, LeaveFacts, LeaveStatus, splitText } from '../shared/leave'
import { LeaveTable } from './LeaveList'

const AFTER = ['/leave-approvals', '/leave', '/employees', '/changes', '/class-control', '/timetable', '/me']

export function LeaveApprovals({ lists }: { lists: ReactNode }) {
  const [params, setParams] = useSearchParams()
  const answered = params.get('show') === 'answered'
  const open = Number(params.get('open')) || null
  const go = (show: boolean, id: number | null) => setParams({ list: 'leave', ...(show && { show: 'answered' }), ...(id && { open: String(id) }) }, { replace: true })
  return (
    <div className={open ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead title="Approvals" sub="Leave of employees that HR has checked. One answer is enough." />
        {lists}
        <TabButtons value={answered ? 'answered' : 'waiting'} items={[['waiting', 'Waiting'], ['answered', 'Answered']]} onChange={(v) => go(v === 'answered', null)} />
        <LeaveTable key={String(answered)} path="/leave-approvals" search={answered ? { answered: 'true' } : {}} waiting={!answered} open={open} onOpen={(id) => go(answered, id)} none={answered ? 'Nothing answered yet.' : 'No leave is waiting for an answer.'} />
      </div>
      {open && <aside className="panel roomy" aria-label="One leave"><Answer key={open} id={open} onClose={() => go(answered, null)} /></aside>}
    </div>
  )
}

function Answer({ id, onClose }: { id: number; onClose: () => void }) {
  const me = useMe()
  const confirm = useConfirm()
  const [asking, setAsking] = useState<'approve' | 'refuse' | 'days' | null>(null)
  const q = useGet<LeaveFull>(`/leave-approvals/${id}`)
  const decide = useSave((v: { approve: boolean; answer: string | boolean | null }) => api<LeaveFull>(`/leave-approvals/${id}/decision`, { json: v }), {
    again: AFTER, quiet: true, done: (l) => `${l.status === 'approved' ? 'Approved' : 'Refused'}. ${l.employee.full_name} gets a notification`,
  })
  const undo = useSave(() => api(`/leave-approvals/${id}/undo`, { method: 'POST' }), { again: AFTER, done: 'The answer is taken back. The leave waits again' })
  return (
    <>
      <Load q={q}>
        {(l) => {
          const uncovered = l.classes.filter((c) => !c.substitute).length
          const takeBack = async () => {
            if (await confirm({ title: 'Take your answer back?', text: `The leave of ${l.employee.full_name} waits for an answer again, and the paid days are counted again.${l.status === 'approved' && l.classes.some((c) => c.substitute) ? ' Substitutes who were chosen for it stay until you answer.' : ''}`, yes: 'Take back' })) undo.mutate()
          }
          return (
            <>
              <div className="panel-head"><div><h2>Leave, {datesOf(l, dayMonth)}</h2><p><LeaveStatus l={l} /></p></div><IconButton icon="x" label="Close details" onClick={onClose} /></div>
              <Person person={l.employee} to={seesEmployees(me) ? `/employees/${l.employee.id}?tab=leave` : undefined} sub={[l.position, l.part_time ? 'part time' : 'full time'].filter(Boolean).join(', ')} />
              <LeaveFacts l={l} balances={l.balances} />
              {(l.status === 'sent' || l.may_answer) && (l.why_not_answer ? <Note kind="warn">{l.why_not_answer}.</Note>
                : l.may_answer && <div className="panel-tools"><Button kind="main" onClick={() => setAsking('approve')}>Approve</Button><Button onClick={() => setAsking('refuse')}>Refuse</Button></div>)}
              <LeaveClasses list={l.classes} />
              {l.may_undo_answer && (
                <div className="panel-tools">
                  {l.status === 'approved' && <Button onClick={() => setAsking('days')}>Correct the days</Button>}
                  <Button busy={undo.isPending} onClick={() => void takeBack()}>Take the answer back</Button>
                </div>
              )}
              {l.status === 'taken_back' && <Note>This leave was taken back.</Note>}
              {(asking === 'approve' || asking === 'refuse') && (
                <FormDialog title={asking === 'approve' ? 'Approve this leave?' : 'Refuse this leave?'} save={asking === 'approve' ? 'Approve' : 'Refuse'} onClose={() => setAsking(null)}
                  intro={`${l.employee.full_name}, ${datesOf(l)}.${asking === 'approve' ? `${splitText(l.split) ? ` ${splitText(l.split)}.` : ''}${uncovered ? ` The admin chooses a substitute for ${many(uncovered, 'class', 'classes')}.` : ''}` : ''}`}
                  fields={[asking === 'approve' ? { name: 'answer', label: 'Message to the employee (if you want)', type: 'area', maxLength: 500 } : { name: 'answer', label: 'Why?', type: 'area', required: true, maxLength: 500, hint: 'The employee and HR read this' }]}
                  onSave={(v) => decide.mutateAsync({ approve: asking === 'approve', answer: orNull(v.answer) })} />
              )}
              {asking === 'days' && <CorrectDays l={l} onClose={() => setAsking(null)} />}
            </>
          )
        }}
      </Load>
      {q.error && !q.data && <Button onClick={onClose}>Close</Button>}
    </>
  )
}

/** Somebody came back earlier, or was ill for longer. The server counts the days and gives the classes back. */
function CorrectDays({ l, onClose }: { l: LeaveFull; onClose: () => void }) {
  const [first, setFirst] = useState(l.first_day), [last, setLast] = useState(l.last_day), [part, setPart] = useState(l.part)
  const save = useSave(() => api(`/leave-approvals/${l.id}/days`, { json: { first_day: first, last_day: part === 'day' ? last : first, part } }), { again: AFTER, quiet: true, done: `The days are corrected. ${l.employee.full_name} gets a notification`, then: onClose })
  return (
    <Dialog title="Correct the days" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        <p className="mute intro">For example when {l.employee.full_name} came back earlier. The paid days are counted again.</p>
        <DayBoxes {...{ first, last, part, setFirst, setLast, setPart }} />
        {save.error && <Note kind="bad">{save.error.message}</Note>}
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={save.isPending}>Save the days</Button></div>
      </form>
    </Dialog>
  )
}
