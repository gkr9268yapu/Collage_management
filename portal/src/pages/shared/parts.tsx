/** Parts used by students, teachers and admins alike. */
import { useState } from 'react'
import { api, type ApiError } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { ago, many, marksText, num, when } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { AssignmentOut, Grade, PartMark, SoFar, ReplyOut, Result, ScoreOut, SubmissionOut } from '../../lib/types'
import { RichView } from '../../rich/RichView'
import { useConfirm } from '../../ui/feedback'
import { FileList } from '../../ui/files'
import { Area, Avatar, Bar, Button, Empty, Load, Status, Tag } from '../../ui/kit'

// ---------- attendance ----------
/** How well it goes on the days taken until now (the official percent is out of the whole session). */
export const soFar = (s: { points: number; days: number }) => (s.days ? Math.round((s.points / s.days) * 100) : null)
export const goodness = (n: number | null) => (n === null || n >= 85 ? 'var(--ok)' : n >= 75 ? 'var(--amber)' : 'var(--bad)')

export function AttendanceBar({ title, score, color }: { title?: string; score: ScoreOut; color?: string }) {
  return (
    <div className="att">
      <div className="spread"><b>{title ?? 'Attendance'}</b><b>{num(score.percent)}%</b></div>
      <Bar percent={score.percent} color={color ?? goodness(soFar(score))} />
      <small>
        {score.days === 0 ? `No attendance taken yet, ${many(score.class_days, 'class day')} in this session` : `Present ${num(score.points)} of ${many(score.days, 'day')} taken so far. The session has ${many(score.class_days, 'class day')}.`}
      </small>
    </div>
  )
}
export const lateNote = (s: ScoreOut) =>
  s.late_as_absent > 0 ? `${many(s.late_as_absent, 'day')} counted absent because of late arrivals in a row` : null

// ---------- assignments ----------
export function WorkText({ a }: { a: AssignmentOut }) {
  return (
    <div className="work-text">
      {a.description && <p className="pre">{a.description}</p>}
      {a.questions.length > 0 && <ol>{a.questions.map((q, i) => <li key={i} className="pre">{q}</li>)}</ol>}
      {!a.description && !a.questions.length && <p className="mute">No instructions were written.</p>}
    </div>
  )
}
export function WorkFacts({ a }: { a: AssignmentOut }) {
  return (
    <dl className="facts line-facts">
      <div><dt>Due</dt><dd>{a.due_at ? when(a.due_at) : 'No due date'}</dd></div>
      {a.end_at && <div><dt>Closes</dt><dd>{when(a.end_at)}</dd></div>}
      <div><dt>Full marks</dt><dd>{num(a.max_marks)}</dd></div>
      {a.due_at && a.penalty_per_day > 0 && <div><dt>If late</dt><dd>{num(a.penalty_per_day)}% of the marks cut per day</dd></div>}
    </dl>
  )
}
export function Marks({ r, max }: { r: Result; max: number }) {
  if (r.marks === null) return null
  return (
    <div className="marks">
      <p className="big">{marksText(r, max)}</p>
      {r.penalty_waived && r.waive_reason && <p className="mute">Late cut removed: {r.waive_reason}</p>}
      {r.feedback && <><h3>Feedback</h3><p className="pre">{r.feedback}</p></>}
    </div>
  )
}

export const WorkStatus = ({ r }: { r: Result }) => (r.returned ? <Tag kind="warn">Given back</Tag> : <Status value={r.status} />)

/** The answers of a DQ with their replies. */
export function Discussion({ assignment, readOnly }: { assignment: AssignmentOut; readOnly?: boolean }) {
  const me = useMe()
  const q = useGet<SubmissionOut[]>(`/assignments/${assignment.id}/discussion`, { every: 30_000 })
  return (
    <Load q={q}>
      {(posts) =>
        posts.length === 0 ? <Empty>No answers yet.</Empty> : (
          <ol className="posts">
            {posts.map((p) => (
              <li key={p.id}>
                <div className="post-head">
                  <Avatar person={p.student} />
                  <div><b>{p.student.full_name}{p.student.id === me.id && ' (you)'}</b><small>{p.result.submitted_at && ago(p.result.submitted_at)}</small></div>
                </div>
                <RichView text={p.answer_text} format={p.answer_format} />
                <FileList files={p.files} />
                <Replies post={p} assignment={assignment} readOnly={readOnly} />
              </li>
            ))}
          </ol>
        )
      }
    </Load>
  )
}

function Replies({ post, assignment, readOnly }: { post: SubmissionOut; assignment: AssignmentOut; readOnly?: boolean }) {
  const me = useMe()
  const confirm = useConfirm()
  const [writing, setWriting] = useState(false)
  const [text, setText] = useState('')
  const again = [`/assignments/${assignment.id}`]
  const send = useSave(() => api(`/submissions/${post.id}/replies`, { json: { body: text.trim() } }), { again, then: () => { setText(''); setWriting(false) } })
  const remove = useSave((r: ReplyOut) => api(`/replies/${r.id}`, { method: 'DELETE' }), { again, done: 'Reply removed' })
  const back = useSave((r: ReplyOut) => api(`/replies/${r.id}/restore`, { method: 'POST' }), { again, done: 'Reply is back' })
  const canReply = !readOnly && (me.role !== 'student' || assignment.open)
  return (
    <div className="replies">
      {post.replies.map((r) => (
        <div key={r.id} className="reply">
          <Avatar person={r.author} size={28} />
          <div>
            <b>{r.author.full_name}</b> <small>{r.author.role !== 'student' && `${r.author.role}, `}{ago(r.created_at)}</small>
            {r.removed && <p className="mute">You removed this reply. Only you still see it.</p>}
            <p className={r.removed ? 'pre mute' : 'pre'}>{r.body}</p>
          </div>
          {r.removed ? canReply && <Button small kind="quiet" busy={back.isPending} onClick={() => back.mutate(r)}>Put back</Button> : !readOnly && (r.author.id === me.id || me.role !== 'student') && (
            <Button small kind="quiet" onClick={async () => { if (await confirm({ title: 'Remove this reply?', text: <><p>{r.body.slice(0, 200)}</p><p className="mute">{me.role === 'student' ? 'You can put it back while this DQ is open.' : 'You can get it back in the change history of the class.'}</p></>, yes: 'Remove', danger: true })) remove.mutate(r) }}>Remove</Button>
          )}
        </div>
      ))}
      {canReply && (writing ? (
        <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) send.mutate() }}>
          <Area label={`Reply to ${post.student.full_name}`} value={text} maxLength={5000} rows={3} autoFocus onChange={(e) => setText(e.target.value)} />
          <div className="actions left"><Button type="submit" kind="main" small busy={send.isPending} disabled={!text.trim()}>Send reply</Button><Button small onClick={() => setWriting(false)}>Cancel</Button></div>
        </form>
      ) : <Button small kind="quiet" icon="reply" onClick={() => setWriting(true)}>Reply</Button>)}
    </div>
  )
}

// ---------- grades ----------
/** What the total is made of. Until the final grade is out, the last row is the total so far. */
export function PartsTable({ parts, soFar: now, grade }: { parts: PartMark[]; soFar: SoFar; grade: Grade | null }) {
  return (
    <table className="table fit">
      <thead><tr><th>Part</th><th className="n">Marks</th><th className="n">Out of</th></tr></thead>
      <tbody>
        {parts.map((p, i) => (
          <tr key={i}><td><b>{p.name}</b>{p.note && <small>{p.note}</small>}</td><td className="n">{num(p.earned)}</td><td className="n">{num(p.max_marks)}</td></tr>
        ))}
      </tbody>
      <tfoot>
        {grade
          ? <tr><td>Total{grade.letter && `, grade ${grade.letter}`}<small>{num(grade.percent)}%{grade.description && `. ${grade.description}`}</small></td><td className="n">{num(grade.total)}</td><td className="n">{num(grade.max_total)}</td></tr>
          : <tr><td>Total so far</td><td className="n">{num(now.total)}</td><td className="n">{num(now.max_total)}</td></tr>}
      </tfoot>
    </table>
  )
}

export const reason = (e: unknown) => (e as ApiError).message
