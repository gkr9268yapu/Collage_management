import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { mayCorrect, mayRun } from '../../lib/access'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { ago, kindName, leftText, many, num, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { AssignmentOut, OfferingOut, RosterRow, SubmissionOut } from '../../lib/types'
import { RichView } from '../../rich/RichView'
import { FormDialog } from '../../ui/form'
import { useConfirm } from '../../ui/feedback'
import { FileList } from '../../ui/files'
import { Area, Avatar, Back, Button, Check, Empty, Input, LinkButton, Load, Note, PageHead, TabButtons, Tag } from '../../ui/kit'
import { Discussion, Marks, WorkFacts, WorkStatus, WorkText } from '../shared/parts'
import { classTitle } from './Classes'

type Show = 'answers' | 'task' | 'talk'

export function MarkingPage() {
  const { work } = useParams()
  const q = useGet<AssignmentOut>(`/assignments/${work}`)
  const o = useGet<OfferingOut>(q.data ? `/offerings/${q.data.offering_id}` : null)
  return <Load q={q}>{(a) => <Marking key={a.id} a={a} o={o.data} />}</Load>
}

function Marking({ a, o }: { a: AssignmentOut; o?: OfferingOut }) {
  const go = useNavigate()
  const me = useMe()
  const runs = !!o && mayRun(me, o) // a head of program only reads, or corrects marks
  const confirm = useConfirm()
  const roster = useGet<RosterRow[]>(a.published ? `/assignments/${a.id}/submissions` : null, { every: 60_000 })
  const [show, setShow] = useState<Show>(a.published ? 'answers' : 'task')
  const again = [`/offerings/${a.offering_id}`, `/assignments/${a.id}`, '/me/home']
  const publish = useSave((on: boolean) => api(`/assignments/${a.id}/publish`, { json: { publish: on } }), {
    again, done: (_, on) => (on ? 'Published. Students can see it now.' : 'It is a draft again'), then: (_, on) => setShow(on ? 'answers' : 'task'),
  })
  const remove = useSave(() => api(`/assignments/${a.id}`, { method: 'DELETE' }), {
    again: [`/offerings/${a.offering_id}`, '/me/home'], done: 'Deleted', then: () => go(`/classes/${a.offering_id}/work`),
  })
  const answered = (a.counts?.submitted ?? 0) > 0
  return (
    <>
      <PageHead crumb={<Back to={`/classes/${a.offering_id}/work`}>{o ? classTitle(o) : 'Class'}</Back>} title={a.title}
        sub={<>{kindName(a.kind)}, week {a.week_no}. {num(a.max_marks)} marks. {a.due_at ? `Due ${whenIn(a.due_at)}` : 'No due date'} {!a.published && <Tag kind="warn">Draft</Tag>}</>}>
        {runs && !a.published && <Button kind="main" busy={publish.isPending} onClick={() => publish.mutate(true)}>Publish</Button>}
        {runs && <LinkButton icon="edit" to={`/work/${a.id}/edit`}>Edit</LinkButton>}
        {runs && a.published && !answered && <Button busy={publish.isPending} onClick={() => publish.mutate(false)}>Back to draft</Button>}
        {runs && !answered && (
          <Button icon="trash" busy={remove.isPending} onClick={async () => { if (await confirm({ title: `Delete “${a.title}”?`, text: 'You can get it back in the change history of the class.', yes: 'Delete', danger: true })) remove.mutate() }}>Delete</Button>
        )}
      </PageHead>
      <TabButtons value={show} onChange={setShow} items={[
        ...(a.published ? [['answers', `Answers (${a.counts?.submitted ?? 0} of ${a.counts?.students ?? 0})`] as [Show, string]] : []),
        ['task', 'The task'],
        ...(a.published && a.kind === 'discussion' ? [['talk', 'Discussion'] as [Show, string]] : []),
      ]} />
      {show === 'task' ? <div className="narrow-page"><WorkFacts a={a} /><WorkText a={a} /></div>
        : show === 'talk' ? <Discussion assignment={a} readOnly={!runs} />
        : <Load q={roster}>{(rows) => (rows.length ? <Desk a={a} rows={rows} again={again} canMark={!!o && mayCorrect(me, o)} running={o?.academic_session.status === 'current'} /> : <Empty>No students are in this class yet.</Empty>)}</Load>}
    </>
  )
}

/** The class on the left, one student's answer and marks on the right. */
function Desk({ a, rows, again, canMark, running }: { a: AssignmentOut; rows: RosterRow[]; again: string[]; canMark: boolean; running: boolean }) {
  const [params, setParams] = useSearchParams()
  const [filter, setFilter] = useState<'all' | 'mark' | 'missing'>('all')
  const waits = (r: RosterRow) => r.submission_id !== null && r.result.marks === null && !r.result.returned // given back: waits for the student
  const chosen = rows.find((r) => String(r.student.id) === params.get('student')) ?? null
  const open = (r: RosterRow | null) => setParams(r ? { student: String(r.student.id) } : {}, { replace: true })
  const shown = rows.filter((r) => r === chosen || filter === 'all' || (filter === 'mark' ? waits(r) : r.submission_id === null))
  const next = chosen && (rows.slice(rows.indexOf(chosen) + 1).find(waits) ?? rows.find((r) => r !== chosen && waits(r)) ?? null)
  const filters = [['all', `All ${rows.length}`], ['mark', `To mark ${rows.filter(waits).length}`], ['missing', `Nothing yet ${rows.filter((r) => r.submission_id === null).length}`]] as const
  return (
    <div className={chosen ? 'desk open' : 'desk'}>
      <div>
        <div className="seg text">
          {filters.map(([k, label]) => (
            <button key={k} type="button" aria-pressed={filter === k} className={filter === k ? 'on' : ''} onClick={() => setFilter(k)}>{label}</button>
          ))}
        </div>
        <ul className="roster">
          {shown.map((r) => (
            <li key={r.student.id}>
              <button type="button" className={r === chosen ? 'on' : ''} aria-current={r === chosen || undefined} onClick={() => open(r)}>
                <Avatar person={r.student} size={34} />
                <span><b>{r.student.full_name}</b><small>{r.student.login_id}{!r.enrolled && `, ${leftText(r).toLowerCase()}`}</small></span>
                {r.result.final_marks !== null ? <b className="n">{num(r.result.final_marks)} / {num(a.max_marks)}</b> : <WorkStatus r={r.result} />}
              </button>
            </li>
          ))}
          {!shown.length && <li className="mute pad">Nobody here.</li>}
        </ul>
      </div>
      <section className="desk-main">
        {chosen ? <Answer key={chosen.student.id} a={a} row={chosen} again={again} canMark={canMark} running={running} onNext={next ? () => open(next) : undefined} onBack={() => open(null)} /> : <Empty>Choose a student to read the answer and give marks.</Empty>}
      </section>
    </div>
  )
}

function Answer({ a, row, again, canMark, running, onNext, onBack }: { a: AssignmentOut; row: RosterRow; again: string[]; canMark: boolean; running: boolean; onNext?: () => void; onBack: () => void }) {
  const top = useRef<HTMLDivElement>(null)
  const r = row.result
  const inPortal = row.submission_id !== null && !r.outside_app
  const sub = useGet<SubmissionOut>(inPortal ? `/submissions/${row.submission_id}` : null)
  useEffect(() => { top.current?.scrollIntoView?.({ block: 'nearest' }) }, []) // braces: new browsers return a promise here, and React would call it when the page closes
  const state = !inPortal ? (r.outside_app ? 'Marked for work outside the app' : 'Nothing handed in') : `Handed in ${whenIn(r.submitted_at!)}${r.late_days ? `, ${many(r.late_days, 'day')} late` : ''}`
  return (
    <div ref={top}>
      <div className="answer-head">
        <Button small icon="left" className="desk-back" onClick={onBack}>Class</Button>
        <Avatar person={row.student} size={44} />
        <div><h2>{row.student.full_name}</h2><p className="mute">{row.student.login_id}. {state}</p></div>
      </div>
      {inPortal && (
        <Load q={sub} lines={3}>
          {(s) => (
            <>
              <div className="paper">{s.answer_text ? <RichView text={s.answer_text} format={s.answer_format} /> : <p className="mute">No written answer, only files.</p>}</div>
              <FileList files={s.files} />
              {a.kind === 'discussion' && (
                <details className="replies-written">
                  <summary>{many(s.replies_written.length, 'reply', 'replies')} written to classmates</summary>
                  {s.replies_written.map((x) => <p key={x.id} className="pre">{x.body}<small>{ago(x.created_at)}</small></p>)}
                </details>
              )}
            </>
          )}
        </Load>
      )}
      {r.returned && (
        <Note kind="warn">
          <b>You gave this work back.</b> It stays here until {row.student.full_name} hands in again.
          {r.return_note && <p className="pre">{r.return_note}</p>}
        </Note>
      )}
      {r.correction && <Note>{r.correction.by} set this mark{canMark && r.correction.locked ? `, so it stays. Ask ${r.correction.by} if it is wrong` : ''}.</Note>}
      {canMark && !r.correction?.locked ? <MarkForm key={String(r.returned)} a={a} row={row} again={again} canGiveBack={inPortal && running && !r.returned} onNext={onNext} /> : <Marks r={r} max={a.max_marks} />}
    </div>
  )
}

function MarkForm({ a, row, again, canGiveBack, onNext }: { a: AssignmentOut; row: RosterRow; again: string[]; canGiveBack: boolean; onNext?: () => void }) {
  const r = row.result
  const confirm = useConfirm()
  const outside = row.submission_id === null || r.outside_app
  const [marks, setMarks] = useState(r.marks === null ? '' : num(r.marks))
  const [feedback, setFeedback] = useState(r.feedback ?? '')
  const [waive, setWaive] = useState(r.penalty_waived)
  const [why, setWhy] = useState(r.waive_reason ?? '')
  const [giving, setGiving] = useState(false)
  const next = useRef(false)
  const grade = `/assignments/${a.id}/students/${row.student.id}/grade`
  const save = useSave(
    () => api<SubmissionOut>(outside ? grade : `/submissions/${row.submission_id}/grade`, {
      method: 'PUT', json: { marks, feedback: feedback.trim() || null, waive_penalty: waive, waive_reason: waive ? why.trim() : null },
    }),
    { again: [...again, '/submissions'], done: `Marks saved for ${row.student.full_name}`, then: () => next.current && onNext?.() },
  )
  const giveBack = useSave((note: string) => api<SubmissionOut>(`/submissions/${row.submission_id}/give-back`, { json: { note: note || null } }), {
    again: [...again, '/submissions'], done: `Given back to ${row.student.full_name}`, quiet: true,
  })
  const clear = useSave(() => api(grade, { method: 'DELETE' }), { again, done: 'Mark removed', then: () => { setMarks(''); setFeedback('') } })
  const late = r.penalty_percent > 0 && !outside
  const cut = late && !waive && marks !== '' ? Number(marks) * (1 - r.penalty_percent / 100) : null
  return (
    <form className="mark-form" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      {outside && <Note>{row.student.full_name} has nothing in the portal. If the work came another way (paper, email), you can still give marks for it.</Note>}
      <div className="form-grid">
        <div className="half">
          <Input label={`Marks out of ${num(a.max_marks)}`} type="number" min={0} max={a.max_marks} step="any" required value={marks} onChange={(e) => setMarks(e.target.value)}
            hint={cut !== null ? `${num(cut)} after ${num(r.penalty_percent)}% is cut for being late` : undefined} />
        </div>
        <div><Area label="Feedback (the student sees it)" rows={3} maxLength={5000} value={feedback} onChange={(e) => setFeedback(e.target.value)} /></div>
        {(late || waive) && (
          <div>
            <Check label="Don’t cut marks for being late" checked={waive} onChange={(e) => setWaive(e.target.checked)} />
            {waive && <Input label="Reason" required maxLength={255} value={why} onChange={(e) => setWhy(e.target.value)} placeholder="For example: was ill, brought a letter" />}
          </div>
        )}
      </div>
      <div className="actions left">
        {onNext && <Button type="submit" kind="main" busy={save.isPending} onClick={() => { next.current = true }}>Save and next</Button>}
        <Button type="submit" kind={onNext ? 'plain' : 'main'} busy={save.isPending} onClick={() => { next.current = false }}>Save marks</Button>
        {r.outside_app && r.marks !== null && (
          <Button kind="quiet" busy={clear.isPending} onClick={async () => { if (await confirm({ title: 'Remove this mark?', yes: 'Remove', danger: true })) clear.mutate() }}>Remove mark</Button>
        )}
        {canGiveBack && <Button kind="quiet" icon="reply" onClick={() => setGiving(true)}>Give back</Button>}
      </div>
      {giving && (
        <FormDialog title="Give the work back?" save="Give back" onClose={() => setGiving(false)} onSave={(v) => giveBack.mutateAsync(String(v.note))}
          intro={<p>{row.student.full_name} can then hand in again, also after the closing time.{r.marks !== null && ' The mark and the feedback are taken away.'} You can revert this in the change history of the class.</p>}
          fields={[{ name: 'note', label: 'Message to the student (optional)', type: 'area', maxLength: 500, hint: 'For example: this is the wrong file' }]} />
      )}
    </form>
  )
}
