/** The small parts of the pages Requests and Approvals, for the student, the admin and who answers (Stage 12b). */
import type { ReactNode } from 'react'
import { fullDate, many, num, when } from '../../lib/format'
import type { AdminRequestOut, BreaksOut, RequestOut, SectionMove, SectionMoves } from '../../lib/types'
import { Note, Tag } from '../../ui/kit'

type Kind = RequestOut['kind']
export const REQUEST: Record<Kind, string> = { leave: 'Leave', section_change: 'Section change', study_break: 'Study break', come_back: 'Coming back' }
/** The admin checks it, then the founder or management answers. */
export const twoSteps = (r: RequestOut) => r.kind === 'section_change' || r.kind === 'study_break'
const STATUS: Record<RequestOut['status'], [string, 'warn' | 'good' | 'bad' | 'grey']> = {
  waiting: ['Waiting', 'warn'], with_office: ['With the office', 'warn'], approved: ['Approved', 'good'], refused: ['Refused', 'bad'], taken_back: ['Taken back', 'grey'],
}
/** All that is needed to say what somebody asks for. */
export type AboutWhat = Pick<RequestOut, 'kind' | 'first_day' | 'last_day' | 'from_section' | 'to_section'>
export const RequestStatus = ({ r }: { r: RequestOut }) => <Tag kind={STATUS[r.status][1]}>{STATUS[r.status][0]}</Tag>

/** "4 Jan 2027", "4 Jan 2027 to 6 Jan 2027", or "BIT-N to BIT-M" */
export function aboutOf(r: AboutWhat, date: (d: string) => string = fullDate): string {
  if (r.kind === 'section_change') return r.to_section ? `${r.from_section} to ${r.to_section}` : `from ${r.from_section}`
  if (r.kind === 'come_back') return `on ${date(r.first_day)}`
  return r.first_day === r.last_day ? date(r.first_day) : `${date(r.first_day)} to ${date(r.last_day)}`
}
export const titleOf = (r: RequestOut) => (r.kind === 'section_change' && !r.to_section) || r.kind === 'come_back' ? `${REQUEST[r.kind]} ${aboutOf(r)}` : `${REQUEST[r.kind]}, ${aboutOf(r)}`
export const classesOf = (r: RequestOut) => (r.whole_days ? (r.first_day === r.last_day ? 'The whole day' : 'All classes of these days') : `Only ${r.classes.map((c) => c.subject).join(', ')}`)
export const fromWhen = (r: RequestOut) => (r.takes_effect === 'now' ? 'Now, in the middle of the session' : 'From the next session on')

/** Everything about one request, for the admin and for who answers. */
export function RequestFacts({ r }: { r: AdminRequestOut }) {
  const rows: [string, ReactNode][] = []
  if (r.kind === 'leave') rows.push(['Days', aboutOf(r)], ['Classes', r.whole_days ? 'All' : r.classes.map((c) => c.subject).join(', ')])
  if (r.kind === 'section_change') {
    rows.push(['From', r.from_section], ['To', r.to_section ?? 'The student leaves it to the college'])
    if (r.takes_effect) rows.push(['From when', fromWhen(r)])
    if (r.marks_rule) rows.push(['Marks', r.marks_rule === 'by_week' ? 'Go along, matched by week as a percentage' : 'The new teacher types them. Only the attendance goes along'])
  }
  if (r.kind === 'study_break') rows.push(['First day', fullDate(r.first_day)], ['Wants to come back', fullDate(r.last_day)])
  if (r.kind === 'come_back') rows.push(['Wants to come back', fullDate(r.first_day)])
  rows.push(['Reason', <span className="pre">{r.reason}</span>])
  if (r.asked_by) rows.push(['Asked by', `${r.asked_by}, for the student`])
  if (r.checked_by) rows.push(['Checked by', <>{r.checked_by}, {when(r.checked_at!)}{r.advice && <p className="pre">To the student: {r.advice}</p>}</>])
  if (r.answered_at) rows.push(['Answer', <><RequestStatus r={r} /> {r.answered_by}, {when(r.answered_at)}{r.answer && <p className="pre">{r.answer}</p>}</>])
  return <dl className="facts request-facts">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
}

/** The study breaks of a student, and all their days together. */
export function Breaks({ b }: { b: BreaksOut }) {
  if (!b.breaks.length) return <p className="mute">No study break until now.</p>
  return (
    <>
      <p>{many(b.breaks.length, 'study break')}, {many(b.days, 'day')} in all</p>
      <ul className="status-changes">
        {b.breaks.map((x) => (
          <li key={x.first_day}>
            <b>{fullDate(x.first_day)} to {x.ended_on ? fullDate(x.ended_on) : 'now'}</b>
            <small>{many(x.days, 'day')}{x.ended_on ? (x.came_back ? ', came back' : ', did not come back') : x.back_on && `, wants to come back on ${fullDate(x.back_on)}`}</small>
          </li>
        ))}
      </ul>
    </>
  )
}

type When = RequestOut['takes_effect']
type Rule = AdminRequestOut['marks_rule']
/** What a section change does with every class, before anybody agrees. */
export function Moves({ m, takes, marks }: { m: SectionMoves; takes: When; marks: Rule }) {
  return (
    <div className="moves">
      {m.classes.length === 0 && <p className="mute">The student is in no class now. Only the section changes.</p>}
      {m.classes.map((c) => <OneMove key={c.subject + c.session} c={c} to={m.to_section} now={takes === 'now'} marks={marks} />)}
      {m.also.length > 0 && <Note>{m.to_section} has more classes, and the student is not in them: {m.also.join('; ')}. The admin can add the student on the page of the class.</Note>}
    </div>
  )
}

function OneMove({ c, to, now, marks }: { c: SectionMove; to: string; now: boolean; marks: Rule }) {
  const goes = c.moves && (now || c.planned)
  const typed = marks === 'attendance_only' ? [...c.marks.map((x) => x.what), ...c.to_type] : c.to_type
  return (
    <section>
      <h3>{c.subject} <small>{c.session}</small></h3>
      {!goes ? <p>{c.moves ? `Stays in ${c.from_section} until the session ends.` : `Stays in ${c.from_section}: ${to} does not have this subject.`}</p>
        : c.planned ? <p>Goes to {to}. This class has not started yet.</p> : (
          <>
            <p>Goes to {to}, with {many(c.attendance_days, 'day')} of attendance{marks === 'by_week' && ` and ${many(c.marks.length, 'mark')}`}.</p>
            {marks === 'by_week' && c.marks.length > 0 && (
              <table className="table">
                <thead><tr><th>Work</th><th className="n">In {c.from_section}</th><th className="n">In {to}</th></tr></thead>
                <tbody>{c.marks.map((x) => <tr key={x.what}><td>{x.what}</td><td className="n">{num(x.old)} / {num(x.old_max)}</td><td className="n">{num(x.new)} / {num(x.new_max)}</td></tr>)}</tbody>
              </table>
            )}
            {marks === 'by_week' && c.left.length > 0 && <p>Can’t go along: {c.left.join('; ')}.</p>}
            {typed.length > 0 && <p>The new teacher types: {typed.join(', ')}.</p>}
          </>
        )}
    </section>
  )
}
