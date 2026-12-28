/** The student asks the college for something (Stage 12b): leave, another section, a study break, or coming back from it. */
import { useState, type FormEvent } from 'react'
import { api, formOf } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { fileSize, fullDate, when } from '../../lib/format'
import type { MyRequestsOut, RequestOut, TodayClassOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FileList, MAX_BYTES } from '../../ui/files'
import { FormDialog, type FieldSpec, type Values } from '../../ui/form'
import { Area, Button, Check, Dialog, Empty, FileButton, Input, Load, Note, PageHead, Tag } from '../../ui/kit'
import { classesOf, RequestStatus, titleOf } from '../shared/requests'

const PATH = '/me/requests'
const ASK: Record<RequestOut['kind'], string> = { leave: 'Ask for leave', section_change: 'Section change', study_break: 'Study break', come_back: 'Ask to come back' }
const PROOF = '.pdf,.jpg,.jpeg,.png,.heic'

export function RequestsPage() {
  const q = useGet<MyRequestsOut>(PATH, { every: 60_000 })
  const [asking, setAsking] = useState<RequestOut['kind'] | null>(null)
  return (
    <>
      <PageHead title="Requests" sub="Ask the college for something, and read the answer here.">
        {q.data && <div className="actions">{q.data.may_ask.map((k, i) => <Button key={k} kind={i === 0 ? 'main' : undefined} icon={i === 0 ? 'plus' : undefined} onClick={() => setAsking(k)}>{ASK[k]}</Button>)}</div>}
      </PageHead>
      <Load q={q}>
        {(d) => (
          <>
            {d.requests.length === 0 ? <Empty>You have not asked for anything yet.</Empty> : <ul className="requests">{d.requests.map((r) => <Row key={r.id} r={r} />)}</ul>}
            {asking === 'leave' ? <LeaveForm d={d} onClose={() => setAsking(null)} /> : asking && <OtherForm kind={asking} d={d} onClose={() => setAsking(null)} />}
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
    if (await confirm({ title: 'Take this request back?', text: `${titleOf(r)}. The college will not look at it any more. You can send a new one.`, yes: 'Take back' })) back.mutate()
  }
  return (
    <li>
      <div className="spread">
        <h2>{titleOf(r)}</h2>
        <span className="tags">{r.sent_late && <Tag kind="grey">Sent late</Tag>}<RequestStatus r={r} /></span>
      </div>
      <p className="mute">{r.kind === 'leave' && `${classesOf(r)}. `}{r.by_office ? 'The college asked for this' : 'Sent'}: {when(r.sent_at)}</p>
      <p className="pre">{r.reason}</p>
      {r.file && <FileList files={[r.file]} />}
      {r.advice && <div className="answer"><b>What you should do</b><p className="pre">{r.advice}</p></div>}
      {r.answered_at && <div className="answer"><b>Answer of the college, {when(r.answered_at)}</b><p className="pre">{r.answer ?? (r.status === 'approved' ? 'It is approved.' : 'No text was written.')}</p></div>}
      {r.status === 'approved' && r.kind === 'section_change' && <p className="mute">{r.takes_effect === 'now' ? `Your classes changed to ${r.to_section}.` : `Until the end of the session you stay in the classes of ${r.from_section}.`}</p>}
      {r.status === 'approved' && r.kind === 'study_break' && !r.started && <p className="mute">It starts on {fullDate(r.first_day)}. From then on you can only read here.</p>}
      {(r.status === 'waiting' || r.status === 'with_office') && !r.by_office && <Button small busy={back.isPending} onClick={() => void ask()}>Take back</Button>}
    </li>
  )
}

/** Section change, study break and coming back: a few boxes. The rules are checked by the server. */
function OtherForm({ kind, d, onClose }: { kind: 'section_change' | 'study_break' | 'come_back'; d: MyRequestsOut; onClose: () => void }) {
  const send = useSave((v: Values) => api<MyRequestsOut>(`${PATH}/${kind.replace('_', '-')}`, {
    json: { reason: v.reason, ...(kind === 'section_change' ? { section_id: v.section ? Number(v.section) : null } : { back_on: v.back }), ...(kind === 'study_break' && { first_day: v.first }) },
  }), { again: [PATH], quiet: true, done: 'Sent. The college answers here, and you get a notification' })
  const reason: FieldSpec = { name: 'reason', label: 'Reason', type: 'area', required: true, maxLength: 1000, hint: 'Your teachers don’t see it.' }
  const back: FieldSpec = { name: 'back', label: 'Day you want to come back', type: 'date', required: true, half: true, value: kind === 'come_back' ? d.today : '' }
  const fields: FieldSpec[] = kind === 'section_change'
    ? [{ name: 'section', label: 'New section', type: 'select', options: [['', 'The college chooses'], ...d.sections.map((s) => [s.id, `Section ${s.name}${s.batch_year ? ` (${s.batch_year})` : ''}`] as [number, string])] }, reason]
    : kind === 'study_break' ? [{ name: 'first', label: 'First day', type: 'date', required: true, half: true, value: d.today }, { ...back, hint: d.max_break_days ? `At most ${d.max_break_days} days` : undefined }, reason]
      : [back, reason]
  const intro = {
    section_change: 'First the college office checks it, then the founder or management answers. Normally it starts with the next session, and you finish this session in your section.',
    study_break: 'First the college office checks it and tells you what to do, then the founder or management answers. During the break you can only read here. Classes you are in now end without a grade.',
    come_back: 'The college office answers. You keep your ID and your record, and the office chooses your section.',
  }[kind]
  return <FormDialog title={{ section_change: 'Ask for a section change', study_break: 'Ask for a study break', come_back: 'Ask to come back' }[kind]} save="Send" intro={intro} fields={fields} onClose={onClose} onSave={(v) => send.mutateAsync(v)} />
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
