/** Absent today: who was absent without leave, their phone numbers, and what each call gave. For Reception and the admin (Stage 12b). */
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { isAdmin } from '../../lib/access'
import { api, query } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { longDay, many, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { AbsentDay, AbsentStudent, CallIn, CallOut } from '../../lib/types'
import { useUnsaved } from '../../lib/unsaved'
import { useConfirm } from '../../ui/feedback'
import { Area, Avatar, Button, Empty, IconButton, Load, Note, PageHead, Person, SearchBox, TabButtons, Tag } from '../../ui/kit'
import { PickDate } from '../staff/Attendance'

type State = AbsentStudent['state']
const TABS: [State, string, string][] = [
  ['to_call', 'To call', 'Nobody to call.'],
  ['leave_waits', 'Leave waits', 'No leave request is waiting for these absences.'],
  ['called', 'Called', 'No call is written down yet.'],
]
const section = (s: AbsentStudent) => `${s.program}${s.section ? `-${s.section}` : ''}`
const resultOf = (c: CallOut) => (c.result === 'no_answer' ? 'No answer' : c.reason)
const Phone = ({ n }: { n: string }) => <a className="nowrap" href={`tel:${n.replace(/[^\d+]/g, '')}`} onClick={(e) => e.stopPropagation()}>{n}</a>

export default function AbsentPage() {
  const [params, setParams] = useSearchParams()
  const [find, setFind] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({}) // half-written reasons stay when another student is opened
  const date = params.get('day'), open = Number(params.get('open')) || null
  const tab = TABS.find(([k]) => k === params.get('show'))?.[0] ?? 'to_call'
  const q = useGet<AbsentDay>(`/absent${query({ day: date })}`, { every: 30_000 })
  useUnsaved(Object.values(drafts).some((x) => x.trim()))
  const go = (more: { day?: string | null; show?: State; open?: number | null }) => {
    const next = { day: date, show: tab, open, ...more }
    setParams({ ...(next.day && { day: next.day }), ...(next.show !== 'to_call' && { show: next.show }), ...(next.open && { open: String(next.open) }) }, { replace: true })
  }
  const d = q.data
  const chosen = d?.students.find((s) => s.id === open)
  const other = !!d && d.day !== d.today
  return (
    <div className={chosen ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead title={other ? `Absent on ${longDay(d.day)}` : 'Absent today'}
          sub={d && (d.classes_total === 0 ? 'No classes on this day.' : `${d.classes_taken} of ${many(d.classes_total, 'class', 'classes')} ${d.classes_total === 1 ? 'has' : 'have'} taken attendance. Only students without an approved leave are here.`)}>
          {other && <Button onClick={() => go({ day: null, open: null })}>Today</Button>}
          <PickDate value={d?.day ?? date ?? ''} max={d?.today} onPick={(v) => go({ day: v === d?.today ? null : v, open: null })} />
        </PageHead>
        <Load q={q} lines={6}>
          {({ students }) => {
            const list = students.filter((s) => s.state === tab), words = find.trim().toLowerCase()
            const shown = list.filter((s) => `${s.full_name} ${s.login_id} ${section(s)}`.toLowerCase().includes(words))
            return (
              <>
                <TabButtons value={tab} onChange={(v) => go({ show: v, open: null })} items={TABS.map(([k, name]) => [k, `${name} (${students.filter((s) => s.state === k).length})`])} />
                {tab === 'leave_waits' && list.length > 0 && <Note>Do not call yet. The admin answers these leave requests first. If one is refused, the student comes to “To call”.</Note>}
                {list.length > 0 && <div className="filters"><SearchBox value={find} onChange={setFind} placeholder="Name, ID or section" /></div>}
                {shown.length === 0 ? <Empty>{list.length ? 'No student matches.' : TABS.find(([k]) => k === tab)![2]}</Empty> : (
                  <div className="scroll">
                    <table className="table pick absent">
                      <thead><tr><th>Student</th><th>Phone</th><th className="wide-only">Missed classes</th>{tab === 'called' && <th>Result</th>}</tr></thead>
                      <tbody>
                        {shown.map((s) => (
                          <tr key={s.id} className={s.id === open ? 'on' : ''} onClick={() => go({ open: s.id })}>
                            <td><div className="person"><Avatar person={s} size={34} /><div><button type="button" className="name">{s.full_name}</button><small>{s.login_id}, <span className="nowrap">{section(s)}</span></small></div></div></td>
                            <td>{s.phones[0] ? <><Phone n={s.phones[0].phone} />{s.phones.length > 1 && <small>and {s.phones.length - 1} more</small>}</> : <span className="mute">No number</span>}</td>
                            <td className="wide-only">{s.missed.map((c) => c.subject).join(', ') || <span className="mute">Not absent any more</span>}{tab === 'to_call' && s.missed.some((c) => c.leave === 'refused') && <small>Leave refused</small>}</td>
                            {tab === 'called' && <td className="call-text">{resultOf(s.call!)}<small>{s.call!.called_by}, {whenIn(s.call!.called_at)}</small></td>}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )
          }}
        </Load>
      </div>
      {d && chosen && (
        <aside className="panel" aria-label="One student">
          <OneStudent key={`${chosen.id} ${d.day}`} s={chosen} day={d.day} draft={drafts[`${chosen.id} ${d.day}`] ?? ''} onDraft={(v) => setDrafts((old) => ({ ...old, [`${chosen.id} ${d.day}`]: v }))} onClose={() => go({ open: null })} />
        </aside>
      )}
    </div>
  )
}

const LEAVE = { none: null, waiting: <Tag kind="warn">Leave waits</Tag>, refused: <Tag kind="bad">Leave refused</Tag> }

function OneStudent({ s, day, draft, onDraft, onClose }: { s: AbsentStudent; day: string; draft: string; onDraft: (v: string) => void; onClose: () => void }) {
  const admin = isAdmin(useMe())
  const confirm = useConfirm()
  const [correcting, setCorrecting] = useState(false)
  const path = `/absent/${s.id}/call`
  const save = useSave<Pick<CallIn, 'result' | 'reason'>>((v) => api(path, { method: 'PUT', json: { day, correct: !!s.call, ...v } }), {
    again: ['/absent', '/changes'], done: 'Saved', then: () => { onDraft(''); setCorrecting(false) },
  })
  const remove = useSave(() => api(`${path}${query({ day })}`, { method: 'DELETE' }), { again: ['/absent', '/changes'], done: `${s.full_name} is on the list again` })
  const askRemove = async () => {
    if (await confirm({ title: 'Remove this result?', text: `Use this when it was written for the wrong student. ${s.full_name} comes on the list again. The text stays in the history.`, yes: 'Remove' })) remove.mutate()
  }
  const busy = save.isPending || remove.isPending
  const writing = s.state === 'to_call' || (!!s.call && correcting)
  return (
    <>
      <div className="panel-head">
        <div><h2>{s.full_name}</h2><p className="mute">{s.login_id}, {section(s)}</p></div>
        <IconButton icon="x" label="Close details" onClick={onClose} />
      </div>
      {admin && <Person person={s} to={`/students/${s.id}`} sub="Open the page of the student" />}
      <h3>Phone numbers</h3>
      {s.phones.length === 0 ? <p className="mute">No phone number is saved for this student.</p>
        : <dl className="facts">{s.phones.map((p) => <div key={p.who + p.phone}><dt>{p.who}</dt><dd><Phone n={p.phone} /></dd></div>)}</dl>}
      <h3>Missed on {longDay(day)}</h3>
      {s.missed.length === 0 ? <p className="mute">Not absent without leave any more. The attendance was corrected, or the leave was approved.</p>
        : <ul className="lines missed">{s.missed.map((c) => <li key={c.subject + c.section} className="spread"><span>{c.subject}, section {c.section}</span>{LEAVE[c.leave]}</li>)}</ul>}
      {s.state === 'leave_waits' && <Note>The leave request still waits for the admin. Do not call yet.</Note>}
      {s.call && !correcting && (
        <>
          <h3>Result of the call</h3>
          <p className="pre">{resultOf(s.call)}</p>
          <p className="mute">{s.call.called_by}, {whenIn(s.call.called_at)}</p>
          {s.why_not ? <Note>{s.why_not}.</Note> : (
            <div className="panel-tools">
              <Button icon="edit" disabled={busy} onClick={() => { onDraft(draft || (s.call!.reason ?? '')); setCorrecting(true) }}>Correct it</Button>
              <Button icon="trash" busy={remove.isPending} disabled={busy} onClick={askRemove}>Written for the wrong student</Button>
            </div>
          )}
        </>
      )}
      {writing && (
        <form onSubmit={(e) => { e.preventDefault(); save.mutate({ result: 'reason', reason: draft.trim() }) }}>
          <h3>{s.call ? 'Correct the result' : 'Result of the call'}</h3>
          <Area label="Why was the student absent?" value={draft} maxLength={500} onChange={(e) => onDraft(e.target.value)} />
          <div className="panel-tools">
            <Button type="submit" kind="main" busy={save.isPending} disabled={busy || !draft.trim()}>Save the reason</Button>
            <Button disabled={busy || s.call?.result === 'no_answer'} onClick={() => save.mutate({ result: 'no_answer', reason: null })}>No answer</Button>
            {s.call && <Button disabled={busy} onClick={() => { onDraft(''); setCorrecting(false) }}>Cancel</Button>}
          </div>
        </form>
      )}
      {s.earlier.length > 0 && (
        <>
          <h3>Written before</h3>
          <ul className="status-changes">{s.earlier.map((e, i) => <li key={i}><b>{resultOf(e)}</b><small>{e.called_by}, {whenIn(e.called_at)}</small></li>)}</ul>
        </>
      )}
    </>
  )
}
