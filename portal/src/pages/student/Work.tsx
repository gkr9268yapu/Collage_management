import { useId, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, formOf, query } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { kindName, lateDays, many, num, when, whenIn } from '../../lib/format'
import { SessionPicker, useSessions, weekDays, weekList, weekOf } from '../../lib/sessions'
import type { AssignmentOut, FileOut, OfferingOut, SubmissionOut, VersionOut } from '../../lib/types'
import type { Piece } from '../../rich/model'
import { lazy, Suspense } from 'react'
import type { EditorHandle } from '../../rich/RichEditor'
import { RichView } from '../../rich/RichView'
import { useConfirm, useToast } from '../../ui/feedback'
import { FILE_KINDS, FileList, MAX_BYTES } from '../../ui/files'
import { Icon } from '../../ui/icons'
import { Back, Button, Empty, FileButton, LinkButton, Load, Note, PageHead, TabButtons, Tabs, Tag } from '../../ui/kit'
import { Discussion, Marks, WorkFacts, WorkStatus, WorkText } from '../shared/parts'
import { isLate, isToDo, toDo, useMyWork } from './Home'
import { subjectOrder } from './subject'

const RichEditor = lazy(() => import('../../rich/RichEditor').then((m) => ({ default: m.RichEditor })))

export function WorkTable({ items, subject }: { items: AssignmentOut[]; subject?: (a: AssignmentOut) => string }) {
  return (
    <div className="scroll">
      <table className="table">
        <thead><tr><th>Work</th><th>Week</th><th>Due</th><th>Status</th><th className="n">Marks</th><th /></tr></thead>
        <tbody>
          {items.map((a) => {
            const r = a.mine!
            const todo = isToDo(a)
            return (
              <tr key={a.id}>
                <td><Link to={`/work/${a.id}`}><b>{a.title}</b></Link><small>{kindName(a.kind)}{subject && `, ${subject(a)}`}</small></td>
                <td>{a.week_no}</td>
                <td className={todo && isLate(a) ? 'soon nowrap' : 'nowrap'}>{a.due_at ? when(a.due_at) : '–'}</td>
                <td>{r.status === 'missing' && !a.open ? <span className="tag bad">Missed</span> : <WorkStatus r={r} />}</td>
                <td className="n">{r.final_marks === null ? '–' : `${num(r.final_marks)} / ${num(a.max_marks)}`}</td>
                <td className="end"><LinkButton small to={`/work/${a.id}`} kind={todo ? 'main' : 'plain'}>{todo ? (r.returned ? 'Hand in again' : 'Submit') : 'Open'}</LinkButton></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export function WorkListPage() {
  const { param } = useSessions()
  const classes = useGet<OfferingOut[]>(`/offerings/mine${query({ academic_session: param })}`)
  return (
    <>
      <PageHead title="Assignments and DQs"><SessionPicker /></PageHead>
      <Load q={classes}>{(list) => (list.length ? <AllWork offerings={subjectOrder(list)} /> : <Empty>You have no classes in this session yet.</Empty>)}</Load>
    </>
  )
}

function AllWork({ offerings }: { offerings: OfferingOut[] }) {
  const { chosen } = useSessions()
  const work = useMyWork(offerings)
  const [tab, setTab] = useState<'todo' | 'all'>('todo')
  if (work.error) return <Note kind="bad">{work.error.message}</Note>
  if (!work.ready) return <div className="loading"><i /><i /><i /></div>
  const all = offerings.flatMap((o) => work.byClass.get(o.id)!)
  const name = (a: AssignmentOut) => offerings.find((o) => o.id === a.offering_id)!.subject.name
  const todo = toDo(all)
  const weeks = weekList(chosen?.weeks ?? 8, all)
  const now = chosen && weekOf(chosen)
  return (
    <>
      <TabButtons value={tab} onChange={setTab} items={[['todo', `To do (${todo.length})`], ['all', `All (${all.length})`]]} />
      {tab === 'todo'
        ? todo.length ? <WorkTable items={todo} subject={name} /> : <Empty>You have handed in everything that is open.</Empty>
        : all.length ? <WorkTable items={[...all].sort((a, b) => b.week_no - a.week_no || (b.due_at ?? '').localeCompare(a.due_at ?? ''))} subject={name} /> : <Empty>No assignments yet.</Empty>}
      <section className="block">
        <h2>By week</h2>
        <div className="scroll">
          <table className="week-grid">
            <thead><tr><th>Subject</th>{weeks.map((w) => <th key={w} className={w === now ? 'now' : ''}>Week {w}{w === now && ', now'}</th>)}</tr></thead>
            <tbody>
              {offerings.map((o) => (
                <tr key={o.id}>
                  <td><b>{o.subject.name}</b></td>
                  {weeks.map((w) => (
                    <td key={w} className={w === now ? 'now' : ''}>
                      {work.byClass.get(o.id)!.filter((a) => a.week_no === w).map((a) => <WeekCell key={a.id} a={a} />)}
                      {!work.byClass.get(o.id)!.some((a) => a.week_no === w) && <span className="mute" title="Not added yet">–</span>}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  )
}
function WeekCell({ a }: { a: AssignmentOut }) {
  const r = a.mine!
  const [text, look] =
    r.final_marks !== null ? [`${num(r.final_marks)}/${num(a.max_marks)}`, 'good']
    : r.returned ? ['Given back', 'soon']
    : r.status !== 'missing' ? ['Handed in', 'mute']
    : a.open ? [isLate(a) ? 'Late' : 'Due', 'soon']
    : ['Missed', 'bad-text']
  return <Link to={`/work/${a.id}`} className={look} title={a.title}><small>{a.kind === 'discussion' ? 'DQ' : 'Asg'}</small> {text}</Link>
}

/** One class: its work, with links to its attendance, grades and chat. */
export function ClassTabs({ id }: { id: number | string }) {
  return <Tabs items={[{ to: `/classes/${id}`, label: 'Work' }, { to: `/classes/${id}/resources`, label: 'Resources' }, { to: `/classes/${id}/attendance`, label: 'Attendance' }, { to: `/classes/${id}/grades`, label: 'Grades' }, { to: `/classes/${id}/chat`, label: 'Chat' }]} />
}
export const ClassHead = ({ o }: { o: OfferingOut }) => (
  <PageHead crumb={<Back to="/">My courses</Back>} title={o.subject.name}
    sub={`${o.subject.code}, section ${o.section.name}. ${o.academic_session.name}${o.teachers.length ? `. ${o.teachers.map((t) => t.full_name).join(', ')}` : ''}`} />
)
export function ClassPage() {
  const { id } = useParams()
  const o = useGet<OfferingOut>(`/offerings/${id}`)
  const work = useGet<AssignmentOut[]>(`/offerings/${id}/assignments`)
  return (
    <Load q={o}>
      {(c) => (
        <>
          <ClassHead o={c} />
          <ClassTabs id={c.id} />
          <Load q={work}>{(items) => <ClassWeeks o={c} items={items} />}</Load>
        </>
      )}
    </Load>
  )
}

/** Every week of the session, also the ones the teacher has not filled in yet. This week is open. */
function ClassWeeks({ o, items }: { o: OfferingOut; items: AssignmentOut[] }) {
  const { sessions } = useSessions()
  const session = sessions.find((s) => s.id === o.academic_session.id)
  const now = session && weekOf(session)
  return weekList(o.academic_session.weeks, items).map((w) => {
    const list = items.filter((a) => a.week_no === w)
    const todo = toDo(list).length
    const n = (kind: string) => list.filter((a) => a.kind === kind).length
    const what = [n('assignment') && many(n('assignment'), 'assignment'), n('discussion') && many(n('discussion'), 'DQ')].filter(Boolean).join(', ')
    return (
      <details key={`${w} ${w === now}`} className="week" open={w === now}>
        <summary className="week-head">
          <h2>Week {w}</h2>
          <span className="mute">{session && weekDays(session, w)}</span>
          {w === now && <Tag kind="good">This week</Tag>}
          <span className="push"><span className="mute">{what || 'Not added yet'}</span>{todo > 0 && <span className="soon">{todo} to do</span>}</span>
        </summary>
        {list.length ? <WorkTable items={list} /> : <Empty>Your teacher has not added any questions for this week yet.</Empty>}
      </details>
    )
  })
}

// ---------- one assignment ----------
export function WorkPage() {
  const { id } = useParams()
  const q = useGet<AssignmentOut>(`/assignments/${id}`)
  return <Load q={q}>{(a) => <OneWork key={a.id} a={a} />}</Load>
}

function OneWork({ a }: { a: AssignmentOut }) {
  const { data: o } = useGet<OfferingOut>(`/offerings/${a.offering_id}`)
  const mine = useGet<SubmissionOut | null>(`/assignments/${a.id}/submission/mine`)
  const [writing, setWriting] = useState(false)
  const dq = a.kind === 'discussion'
  return (
    <>
      <PageHead crumb={<Back to={`/classes/${a.offering_id}`}>{o?.subject.name ?? 'Class'}</Back>} title={a.title} sub={`${dq ? 'Discussion question' : 'Assignment'}, week ${a.week_no}`} />
      <WorkFacts a={a} />
      <WorkText a={a} />
      <Load q={mine} lines={2}>
        {(sub) => {
          const r = sub?.result ?? a.mine!
          const past = lateDays(a.due_at, a.now) > 0
          const can = sub ? sub.can_change : a.open
          if (writing) return <Answer a={a} sub={sub} onClose={() => setWriting(false)} />
          return (
            <section className="block mine">
              <div className="block-head"><h2>{dq ? 'My answer' : 'My work'}</h2><WorkStatus r={r} /></div>
              {r.returned && (
                <Note kind="warn">
                  <b>Your teacher gave this work back. Hand in again.</b>
                  {r.return_note && <p className="pre">{r.return_note}</p>}
                  {past && <p>It is {many(lateDays(a.due_at, a.now), 'day')} late now: {num(Math.min(100, lateDays(a.due_at, a.now) * a.penalty_per_day))}% of your marks will be cut, unless your teacher decides otherwise.</p>}
                </Note>
              )}
              <Marks r={r} max={a.max_marks} />
              {sub && !r.outside_app ? (
                <>
                  <p className="mute">Handed in {whenIn(r.submitted_at!)}{r.late_days > 0 && `, ${many(r.late_days, 'day')} late`}</p>
                  <div className="paper"><RichView text={sub.answer_text} format={sub.answer_format} /></div>
                  <FileList files={sub.files} />
                </>
              ) : r.outside_app ? <p className="mute">Your teacher marked work you sent outside the portal.</p>
                : can ? <p>{past ? <span className="soon">This is {many(lateDays(a.due_at, a.now), 'day')} late: {num(Math.min(100, lateDays(a.due_at, a.now) * a.penalty_per_day))}% of your marks will be cut.</span> : 'You have not handed in yet.'}</p>
                : <p>Submitting is closed. You did not hand in this work.</p>}
              {can && <Button kind="main" icon={sub ? 'edit' : 'up'} onClick={() => setWriting(true)}>{r.returned ? 'Hand in again' : sub ? 'Change my answer' : dq ? 'Write my answer' : 'Hand in'}</Button>}
              {sub && sub.versions.length > 0 && <Versions a={a} sub={sub} />}
            </section>
          )
        }}
      </Load>
      {dq && mine.isSuccess && !writing && (
        <section className="block">
          <h2>Class discussion</h2>
          {mine.data && !mine.data.result.outside_app ? <Discussion assignment={a} /> : <Note>Post your own answer first. Then you can read your classmates’ answers and reply.</Note>}
        </section>
      )}
    </>
  )
}

/** What I handed in before. Only I see it; one of them can take the place of my present answer. */
function Versions({ a, sub }: { a: AssignmentOut; sub: SubmissionOut }) {
  const confirm = useConfirm()
  const id = useId()
  const back = useSave((v: VersionOut) => api<SubmissionOut>(`/assignments/${a.id}/submission/versions/${v.id}/restore`, { method: 'POST' }), {
    again: [`/assignments/${a.id}`, `/offerings/${a.offering_id}`, '/me'], done: 'This is your answer again',
  })
  const late = lateDays(a.due_at, a.now)
  const cut = late > 0 ? ` This is ${many(late, 'day')} late: ${num(Math.min(100, late * a.penalty_per_day))}% of the marks you get will be cut.` : ''
  return (
    <section className="versions" aria-labelledby={id}>
      <h3 id={id}>Earlier versions</h3>
      <p className="mute">Only you see these.</p>
      {sub.versions.map((v) => (
        <details key={v.id}>
          <summary>Handed in {whenIn(v.submitted_at)}</summary>
          <div className="paper">{v.answer_text ? <RichView text={v.answer_text} format={v.answer_format} /> : <p className="mute">No written answer, only files.</p>}</div>
          <FileList files={v.files} />
          {sub.can_change && (
            <Button small busy={back.isPending && back.variables?.id === v.id} disabled={back.isPending} onClick={async () => {
              if (await confirm({ title: 'Put this version back?', text: `It is handed in now, and your present answer moves to the earlier versions.${cut}`, yes: 'Put back' })) back.mutate(v)
            }}>Put this version back</Button>
          )}
        </details>
      ))}
    </section>
  )
}

const MAX_FILES = 5
function Answer({ a, sub, onClose }: { a: AssignmentOut; sub: SubmissionOut | null; onClose: () => void }) {
  const editor = useRef<EditorHandle>(null)
  const confirm = useConfirm()
  const toast = useToast()
  const [kept, setKept] = useState<FileOut[]>(sub?.files ?? [])
  const [added, setAdded] = useState<File[]>([])
  const touched = useRef(false)
  const dq = a.kind === 'discussion'
  const late = lateDays(a.due_at, a.now)
  const send = useSave(
    () => api<SubmissionOut>(`/assignments/${a.id}/submission`, {
      form: formOf({ answer_text: editor.current!.text(), answer_format: JSON.stringify(editor.current!.pieces()), keep_file_ids: kept.map((f) => f.id).join(','), files: added }),
    }),
    { again: [`/assignments/${a.id}`, `/offerings/${a.offering_id}`, '/me'], done: dq ? 'Answer posted' : 'Handed in', then: onClose },
  )

  function add(files: File[]) {
    const big = files.filter((f) => f.size > MAX_BYTES)
    if (big.length) toast(`${big.map((f) => f.name).join(', ')}: bigger than 10 MB`, 'bad')
    const room = MAX_FILES - kept.length - added.length
    const ok = files.filter((f) => f.size <= MAX_BYTES)
    if (ok.length > room) toast(`At most ${MAX_FILES} files.`, 'bad')
    touched.current = true
    setAdded([...added, ...ok.slice(0, room)])
  }
  async function hand() {
    const text = editor.current?.text() ?? ''
    if (dq && !text) return toast('A DQ needs a written answer.', 'bad')
    if (!text && !kept.length && !added.length) return toast('Write an answer or attach a file.', 'bad')
    if (late > 0 && !(await confirm({ title: 'Hand in late?', text: `This is ${many(late, 'day')} late: ${num(Math.min(100, late * a.penalty_per_day))}% of the marks you get will be cut. After handing in late you can’t change it.`, yes: 'Hand in' }))) return
    send.mutate()
  }
  async function leave() {
    if (!touched.current || (await confirm({ title: 'Close without handing in?', text: 'What you wrote here will be lost.', yes: 'Close', danger: true }))) onClose()
  }
  return (
    <section className="block">
      <h2>{dq ? 'My answer (classmates will see it)' : 'My answer'}</h2>
      <Suspense fallback={<div className="loading"><i /><i /></div>}>
        <RichEditor ref={editor} label="My answer" text={sub?.answer_text} format={sub?.answer_format} onChange={() => { touched.current = true }}
          readWord={(f) => api<Piece[]>(`/assignments/${a.id}/word-text`, { form: formOf({ file: f }) })} />
      </Suspense>
      <div className="attach"
        onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); add([...e.dataTransfer.files]) }}>
        <div className="spread">
          <span><b>Files</b> <small>{kept.length + added.length} of {MAX_FILES}, 10 MB each. You can also drop them here.</small></span>
          <FileButton small icon="clip" multiple accept={FILE_KINDS} disabled={kept.length + added.length >= MAX_FILES} onFiles={add}>Attach files</FileButton>
        </div>
        <FileList files={kept} onRemove={(f) => { touched.current = true; setKept(kept.filter((k) => k !== f)) }} />
        {added.length > 0 && <ul className="files">{added.map((f, i) => <li key={i}><span className="file"><Icon name="doc" size={18} /><span>{f.name}</span></span><Button small kind="quiet" onClick={() => setAdded(added.filter((x) => x !== f))}>Remove</Button></li>)}</ul>}
      </div>
      <div className="actions left">
        <Button kind="main" icon="up" busy={send.isPending} onClick={hand}>{dq ? 'Post answer' : 'Hand in'}</Button>
        <Button onClick={leave} disabled={send.isPending}>Cancel</Button>
        {a.due_at && late === 0 && <small className="mute">You can change your answer until the due date, as long as it is not marked.</small>}
      </div>
    </section>
  )
}
