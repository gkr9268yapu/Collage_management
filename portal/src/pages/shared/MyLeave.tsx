/** My leave: the days that are left, everything I asked for, and the button to ask (Stage 16). Everybody who works here. */
import { useState } from 'react'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { when } from '../../lib/format'
import type { LeaveOut, MyLeaveOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { Button, Empty, Load, Note, PageHead, Tag } from '../../ui/kit'
import { AskLeave, Balance, datesOf, daysText, kindText, LEAVE_KIND, LeaveStatus } from './leave'

export default function MyLeavePage() {
  const q = useGet<MyLeaveOut>('/me/leave', { every: 60_000 })
  const [asking, setAsking] = useState(false)
  return (
    <>
      <PageHead title="My leave" sub="Ask for leave, and read the answer here.">
        {q.data && !q.data.why_not_ask && <Button kind="main" icon="plus" onClick={() => setAsking(true)}>Ask for leave</Button>}
      </PageHead>
      <Load q={q}>
        {(d) => (
          <>
            {d.balance ? <Balance b={d.balance} /> : d.part_time && <Note>You work part time and are paid per class. A class that you do not teach is not paid, so there are no paid leave days.</Note>}
            {d.leaves.length === 0 ? <Empty>You have not asked for leave yet.</Empty> : <ul className="requests">{d.leaves.map((l) => <Row key={l.id} l={l} />)}</ul>}
            {asking && <AskLeave partTime={d.part_time} onClose={() => setAsking(false)} />}
          </>
        )}
      </Load>
    </>
  )
}

function Row({ l }: { l: LeaveOut }) {
  const confirm = useConfirm()
  const back = useSave(() => api(`/me/leave/${l.id}/take-back`, { method: 'POST' }), { again: ['/me/leave', '/leave-approvals', '/leave', '/me/home', '/me/timetable'], done: 'Taken back' })
  const changed = l.kind && l.asked_kind && l.kind !== l.asked_kind
  async function ask() {
    if (await confirm({ title: 'Take this leave back?', text: `${datesOf(l)}. You work on these days then${l.employee_kind === 'teacher' ? ', and you teach your classes yourself' : ''}. You can ask again later.`, yes: 'Take back' })) back.mutate()
  }
  return (
    <li>
      <div className="spread"><h2>{datesOf(l)}</h2><span className="tags">{l.sent_late && <Tag kind="grey">Sent late</Tag>}<LeaveStatus l={l} /></span></div>
      <p className="mute">{daysText(l.days)}. {kindText(l)}. {l.asked_by ? `Written by ${l.asked_by}` : 'Sent'}: {when(l.asked_at)}</p>
      <p className="pre">{l.reason}</p>
      {changed && <p className="mute">You asked for: {LEAVE_KIND[l.asked_kind!].toLowerCase()}. HR changed it to: {LEAVE_KIND[l.kind!].toLowerCase()}.</p>}
      {l.answered_at && <div className="answer"><b>Answer of {l.answered_by}, {when(l.answered_at)}</b><p className="pre">{l.answer ?? (l.status === 'approved' ? 'It is approved.' : 'No text was written.')}</p></div>}
      {l.may_take_back && <Button small busy={back.isPending} onClick={() => void ask()}>Take back</Button>}
    </li>
  )
}
