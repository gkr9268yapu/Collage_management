/** The student asks the college for something (Stage 12b): leave for one day, several days or some classes of a day. */
import { useState, type FormEvent } from 'react'
import { api, formOf } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { fileSize, when } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { MyRequestsOut, RequestOut, TodayClassOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FileList, MAX_BYTES } from '../../ui/files'
import { Area, Button, Check, Dialog, Empty, FileButton, Input, Load, Note, PageHead, Tag } from '../../ui/kit'
import { classesOf, daysOf, REQUEST, RequestStatus } from '../shared/requests'

const PATH = '/me/requests'
const PROOF = '.pdf,.jpg,.jpeg,.png,.heic'

export function RequestsPage() {
  const studying = useMe().student?.study_status === 'studying'
  const q = useGet<MyRequestsOut>(PATH, { every: 60_000 })
  const [asking, setAsking] = useState(false)
  return (
    <>
      <PageHead title="Requests" sub="Ask the college for leave, and read the answer here.">
        {studying && q.data && <Button kind="main" icon="plus" onClick={() => setAsking(true)}>Ask for leave</Button>}
      </PageHead>
      <Load q={q}>
        {(d) => (
          <>
            {d.requests.length === 0 ? <Empty>You have not asked for anything yet.</Empty> : <ul className="requests">{d.requests.map((r) => <Row key={r.id} r={r} />)}</ul>}
            {asking && <LeaveForm d={d} onClose={() => setAsking(false)} />}
          </>
        )}
      </Load>
    </>
  )
}

function Row({ r }: { r: RequestOut }) {
  const confirm = useConfirm()
  const back = useSave(() => api<MyRequestsOut>(`${PATH}/${r.id}/take-back`, { method: 'POST' }), { again: [PATH], done: 'Taken back' })
  async function ask() {
    if (await confirm({ title: 'Take this request back?', text: `${REQUEST[r.kind]}, ${daysOf(r)}. The college will not look at it any more. You can send a new one.`, yes: 'Take back' })) back.mutate()
  }
  return (
    <li>
      <div className="spread">
        <h2>{REQUEST[r.kind]}, {daysOf(r)}</h2>
        <span className="tags">{r.sent_late && <Tag kind="grey">Sent late</Tag>}<RequestStatus r={r} /></span>
      </div>
      <p className="mute">{classesOf(r)}. Sent: {when(r.sent_at)}</p>
      <p className="pre">{r.reason}</p>
      {r.file && <FileList files={[r.file]} />}
      {r.answered_at && <div className="answer"><b>Answer of the college, {when(r.answered_at)}</b><p className="pre">{r.answer ?? (r.status === 'approved' ? 'Your leave is approved.' : 'No text was written.')}</p></div>}
      {r.status === 'waiting' && <Button small busy={back.isPending} onClick={() => void ask()}>Take back</Button>}
    </li>
  )
}

function LeaveForm({ d, onClose }: { d: MyRequestsOut; onClose: () => void }) {
  const [part, setPart] = useState(false) // only some classes of one day
  const [first, setFirst] = useState(d.today)
  const [last, setLast] = useState(d.today)
  const [ids, setIds] = useState<number[]>([])
  const [reason, setReason] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const classes = useGet<TodayClassOut[]>(first ? `${PATH}/classes?day=${first}` : null)
  const list = classes.data ?? []
  const late = first < d.today || (first === d.today && list.some((c) => c.taken && (!part || ids.includes(c.offering_id))))
  const send = useSave(
    () => api<MyRequestsOut>(`${PATH}/leave`, { form: formOf({ first_day: first, last_day: part ? first : last, reason: reason.trim(), classes: part ? ids.join(',') : '', file }) }),
    { again: [PATH], done: 'Sent. The college answers here, and you get a notification', quiet: true, then: onClose },
  )
  function day(v: string) {
    setFirst(v)
    setIds([])
    if (last < v) setLast(v)
  }
  function choose(f: File | undefined) {
    if (!f) return
    const wrong = !PROOF.split(',').some((end) => f.name.toLowerCase().endsWith(end)) ? 'Add a photo or a PDF.' : f.size > MAX_BYTES ? `${f.name} is bigger than ${MAX_BYTES / 1024 / 1024} MB.` : null
    setProblem(wrong)
    if (!wrong) setFile(f)
  }
  function submit(e: FormEvent) {
    e.preventDefault()
    if (part && !ids.length) return setProblem('Choose at least one class.')
    setProblem(null)
    send.mutate()
  }
  return (
    <Dialog title="Ask for leave" onClose={() => !send.isPending && onClose()}>
      <form onSubmit={submit}>
        <p className="mute intro">Approved leave shows on the attendance sheet. A day you miss still counts as absent in the attendance marks.</p>
        <div className="seg text" role="radiogroup" aria-label="How long?">
          {([[false, 'Whole days'], [true, 'Some classes of one day']] as const).map(([v, name]) => (
            <button key={name} type="button" role="radio" aria-checked={part === v} className={part === v ? 'on' : ''} onClick={() => setPart(v)}>{name}</button>
          ))}
        </div>
        <div className="form-grid leave-days">
          <div className="half"><Input label={part ? 'Day' : 'First day'} type="date" required min={d.earliest} value={first} onChange={(e) => day(e.target.value)} /></div>
          {!part && <div className="half"><Input label="Last day" type="date" required min={first || d.earliest} value={last} onChange={(e) => setLast(e.target.value)} /></div>}
        </div>
        {part && (
          <fieldset className="also">
            <legend>Which classes?</legend>
            {classes.isFetching && !classes.data ? <p className="mute">Loading…</p> : classes.error ? <p className="mute">{classes.error.message}</p> : list.length === 0 ? <p className="mute">You have no classes on this day.</p>
              : list.map((c) => <Check key={c.offering_id} label={`${c.subject_name}, section ${c.section_name}`} checked={ids.includes(c.offering_id)} onChange={(e) => setIds(e.target.checked ? [...ids, c.offering_id] : ids.filter((x) => x !== c.offering_id))} />)}
          </fieldset>
        )}
        <Area label="Reason" required rows={3} maxLength={1000} hint="Only the college office reads it. Your teachers see only “Approved leave”." value={reason} onChange={(e) => setReason(e.target.value)} />
        <div className="attach pick">
          <div className="spread">
            <span>{file ? <><b>{file.name}</b> <small>{fileSize(file.size)}</small></> : <><b>Photo or PDF</b> <small>If you have one, for example a doctor’s note</small></>}</span>
            <span className="row-actions">
              {file && <Button small kind="quiet" onClick={() => setFile(null)}>Remove</Button>}
              <FileButton small icon="clip" accept={PROOF} disabled={send.isPending} onFiles={(f) => choose(f[0])}>{file ? 'Choose another' : 'Choose a file'}</FileButton>
            </span>
          </div>
        </div>
        {late && <Note kind="warn">The class has already started, so your request is marked “Sent late”. The college decides.</Note>}
        {(problem ?? send.error) && <Note kind="bad">{problem ?? send.error!.message}</Note>}
        <div className="dialog-actions"><Button disabled={send.isPending} onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={send.isPending}>Send</Button></div>
      </form>
    </Dialog>
  )
}
