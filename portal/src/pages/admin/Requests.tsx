/** What the students ask for (Stage 12b). The admin approves or refuses; the student gets a notification. */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, query, request, type ApiError } from '../../lib/api'
import { keyOf, useGet, useSave } from '../../lib/data'
import { dayMonth, STUDY, when } from '../../lib/format'
import type { AdminRequestOut } from '../../lib/types'
import { FileList } from '../../ui/files'
import { FormDialog, orNull } from '../../ui/form'
import { Avatar, Button, Empty, IconButton, Load, Note, PageHead, Person, SearchBox, TabButtons, Tag, useSettled } from '../../ui/kit'
import { classesOf, daysOf, REQUEST, RequestStatus } from '../shared/requests'

const PAGE = 50
type Found = { list: AdminRequestOut[]; total: number }
const section = (r: AdminRequestOut) => `${r.student.program}${r.student.section ? `-${r.student.section}` : ''}`
const short = (r: AdminRequestOut) => (r.first_day === r.last_day ? dayMonth(r.first_day) : `${dayMonth(r.first_day)} to ${dayMonth(r.last_day)}`)

export default function RequestsPage() {
  const [params, setParams] = useSearchParams()
  const answered = params.get('show') === 'answered'
  const open = Number(params.get('open')) || null
  const [find, setFind] = useState('')
  const [page, setPage] = useState(0)
  const show = (id: number | null) => setParams({ ...(answered && { show: 'answered' }), ...(id && { open: String(id) }) }, { replace: true })
  const path = `/admin/requests${query({ answered: answered ? 'true' : '', search: useSettled(find.trim()), limit: PAGE, offset: page * PAGE })}`
  const q = useQuery<Found, ApiError>({
    queryKey: keyOf(path),
    queryFn: async ({ signal }) => {
      const r = await request(path, { signal })
      return { list: await r.json(), total: Number(r.headers.get('X-Total-Count')) }
    },
    staleTime: 0,
    refetchInterval: 60_000,
  })
  const total = q.data?.total ?? 0
  return (
    <div className={open ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead title="Requests" sub="What the students ask for. The student gets your answer as a notification." />
        <TabButtons value={answered ? 'answered' : 'waiting'} onChange={(v) => { setPage(0); setParams(v === 'answered' ? { show: v } : {}, { replace: true }) }} items={[['waiting', 'Waiting'], ['answered', 'Answered']]} />
        <div className="filters">
          <SearchBox value={find} onChange={(v) => { setFind(v); setPage(0) }} placeholder="Name or student ID" />
          <span className="mute total">{q.data && `${total} ${answered ? 'answered' : 'waiting'}`}</span>
        </div>
        <Load q={q} lines={6}>
          {({ list }) => list.length === 0 ? <Empty>{find ? 'No request matches.' : answered ? 'Nothing answered yet.' : 'No request is waiting.'}</Empty> : (
            <div className="scroll">
              <table className="table pick">
                <thead><tr><th>Student</th><th>Request</th><th className="wide-only">Sent</th>{answered && <th>Answer</th>}</tr></thead>
                <tbody>
                  {list.map((r) => (
                    <tr key={r.id} className={r.id === open ? 'on' : ''} onClick={() => show(r.id)}>
                      <td><div className="person"><Avatar person={r.student} size={34} /><div><button type="button" className="name">{r.student.full_name}</button><small>{r.student.login_id}, {section(r)}</small></div></div></td>
                      <td>{REQUEST[r.kind]}, {short(r)}{r.sent_late && <> <Tag kind="grey">Sent late</Tag></>}<small>{classesOf(r)}</small></td>
                      <td className="mute wide-only">{when(r.sent_at)}</td>
                      {answered && <td><RequestStatus r={r} /></td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Load>
        {total > PAGE && (
          <div className="pages">
            <Button small icon="left" disabled={page === 0} onClick={() => setPage(page - 1)}>Back</Button>
            <span className="mute">{page * PAGE + 1} to {Math.min(total, (page + 1) * PAGE)} of {total}</span>
            <Button small disabled={(page + 1) * PAGE >= total} onClick={() => setPage(page + 1)}>Next</Button>
          </div>
        )}
      </div>
      {open && <aside className="panel" aria-label="One request"><Details key={open} id={open} onClose={() => show(null)} /></aside>}
    </div>
  )
}

/** Read by itself, so that a notification opens it in whatever list it is by now. */
function Details({ id, onClose }: { id: number; onClose: () => void }) {
  const q = useGet<AdminRequestOut>(`/admin/requests/${id}`)
  return (
    <>
      <Load q={q}>{(r) => <Request r={r} onClose={onClose} />}</Load>
      {q.error && !q.data && <Button onClick={onClose}>Close</Button>}
    </>
  )
}

function Request({ r, onClose }: { r: AdminRequestOut; onClose: () => void }) {
  const [asking, setAsking] = useState<'approve' | 'refuse' | null>(null)
  const decide = useSave((v: { approve: boolean; answer: string | boolean | null }) => api<AdminRequestOut>(`/admin/requests/${r.id}/decision`, { json: v }), {
    again: ['/admin/requests', '/offerings', '/changes'], quiet: true, done: (x) => `${x.status === 'approved' ? 'Approved' : 'Refused'}. ${x.student.full_name} gets a notification`,
  })
  const what = `${REQUEST[r.kind]} of ${r.student.full_name}, ${daysOf(r)}`
  return (
    <>
      <div className="panel-head">
        <div><h2>{REQUEST[r.kind]}</h2><p className="mute">Sent: {when(r.sent_at)}</p></div>
        <IconButton icon="x" label="Close details" onClick={onClose} />
      </div>
      <Person person={r.student} to={`/students/${r.student.id}`} sub={`${r.student.login_id}, ${section(r)}`} />
      <dl className="facts request-facts">
        <div><dt>Days</dt><dd>{daysOf(r)}</dd></div>
        <div><dt>Classes</dt><dd>{r.whole_days ? 'All' : r.classes.map((c) => c.subject).join(', ')}</dd></div>
        <div><dt>Reason</dt><dd className="pre">{r.reason}</dd></div>
        {r.answered_at && <div><dt>Answer</dt><dd><RequestStatus r={r} /> {r.answered_by}, {when(r.answered_at)}{r.answer && <p className="pre">{r.answer}</p>}</dd></div>}
      </dl>
      {r.file && <FileList files={[r.file]} />}
      {r.sent_late && <Note kind="warn">Sent late: the class had already started. You decide if it is still accepted.</Note>}
      {r.student.study_status !== 'studying' && <Note kind="warn">This student is marked as {STUDY[r.student.study_status].toLowerCase()} by now.</Note>}
      {r.status === 'taken_back' && <Note>The student has taken this request back.</Note>}
      {r.status === 'waiting' && <div className="panel-tools"><Button kind="main" onClick={() => setAsking('approve')}>Approve</Button><Button onClick={() => setAsking('refuse')}>Refuse</Button></div>}
      {r.change_id && r.answered_at && <p className="mute">Was the answer a mistake? <Link to={`/changes?open=${r.change_id}`}>Revert it in the change history</Link>. Then the request waits again.</p>}
      {asking && (
        <FormDialog title={asking === 'approve' ? 'Approve this request?' : 'Refuse this request?'} save={asking === 'approve' ? 'Approve' : 'Refuse'} intro={what} onClose={() => setAsking(null)}
          fields={[asking === 'approve'
            ? { name: 'answer', label: 'Message to the student (if you want)', type: 'area', maxLength: 500, hint: 'Attendance is not changed. The teacher sees “Approved leave” on the sheet and still marks the student.' }
            : { name: 'answer', label: 'Why?', type: 'area', required: true, maxLength: 500, hint: 'The student reads this' }]}
          onSave={async (v) => { await decide.mutateAsync({ approve: asking === 'approve', answer: orNull(v.answer) }); onClose() }} />
      )}
    </>
  )
}
