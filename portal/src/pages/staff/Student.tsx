/** One student on a full page: numbers, subjects, attendance day by day, academic history and personal details.
 * A teacher sees only their own classes, without GPA, history and private details: the server sends nothing else.
 * Level 2 (student records) sees what the admin sees, but has no button that changes anything. */
import { Fragment, lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { isAdmin, isTeacher, mayOpen, seesMore, seesRecords } from '../../lib/access'
import { download, query } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { day, dayMonth, fullDate, kindName, many, num, STUDY, toDate } from '../../lib/format'
import { useMe } from '../../lib/session'
import { fromText, goneText, schoolWeeks, type SchoolDay } from '../../lib/weeks'
import type { HistoryOut, HistorySession, StudentClass, StudentDetail, StudentStatusOut } from '../../lib/types'
import { Icon } from '../../ui/icons'
import { Avatar, Back, Bar, Button, Empty, Filter, Load, Mark, Note, Status, Tag } from '../../ui/kit'
import { goodness, lateNote, PartsTable } from '../shared/parts'
import { DetailGroups, Facts } from '../shared/Profile'
import { Breaks } from '../shared/requests'

const StudentTools = lazy(() => import('../admin/StudentTools'))

export function StudentPage() {
  const { id } = useParams()
  return <Student key={id} id={Number(id)} />
}

/** While the session runs: present days of the days taken so far. After it: of all its class days, like the marks. */
function present(classes: StudentClass[]) {
  const ended = classes.some((c) => c.offering.academic_session.status === 'completed')
  const have = classes.reduce((n, c) => n + c.attendance.score.points, 0)
  const of = classes.reduce((n, c) => n + (ended ? c.attendance.score.class_days : c.attendance.score.days), 0)
  return { have, of, percent: of ? Math.round((have / of) * 100) : null }
}
const notHandedIn = (classes: StudentClass[]) =>
  classes.reduce((n, c) => n + c.work.filter((w) => w.result.status === 'missing' && toDate(w.due_at) < new Date()).length, 0)

function Student({ id }: { id: number }) {
  const me = useMe()
  const admin = isAdmin(me)
  const full = seesRecords(me)
  const [session, setSession] = useState('')
  const q = useGet<StudentDetail>(`${full && !admin ? '/records' : ''}/students/${id}${query({ academic_session: session })}`, { keep: true })
  const history = useGet<HistoryOut>(full ? `/${admin ? 'admin' : 'records'}/students/${id}/history` : null)
  return (
    <>
      <BackLink />
      <Load q={q} lines={8}>
        {({ student: s, sessions, academic_session_id, classes }) => {
          const now = present(classes)
          const ended = classes.some((c) => c.offering.academic_session.status === 'completed')
          const h = history.data
          return (
            <>
              <header className="student-top">
                <Avatar person={s} size={76} />
                <div>
                  <h1>{s.full_name}</h1>
                  <p className="mute">{s.student_no}, {s.program.code}{s.section && ` section ${s.section.name}`}{s.batch_year && `, batch ${s.batch_year}`} {s.study_status !== 'studying' && <Tag kind={s.study_status === 'dropped_out' ? 'bad' : s.study_status === 'on_break' ? 'warn' : 'good'}>{STUDY[s.study_status]}{s.status_on && ` ${s.study_status === 'on_break' ? 'since' : 'on'} ${fullDate(s.status_on)}`}</Tag>} {s.study_status !== 'dropped_out' && (s.no_login ? <Tag kind="warn">No login yet</Tag> : !s.is_active && <Tag kind="bad">Login is off</Tag>)}</p>
                </div>
                {admin && <Suspense fallback={null}><StudentTools id={id} /></Suspense>}
                {full && !admin && <SavePdf id={id} />}
              </header>
              <dl className="numbers">
                {full && <Figure name="GPA" value={h?.gpa?.toFixed(2)} />}
                {full && <Figure name="Credits" value={h && num(h.credits)} more={h?.program.total_credits && `of ${num(h.program.total_credits)}`} />}
                <Figure name={ended ? 'Attendance' : 'Attendance now'} value={now.percent !== null && `${now.percent}%`} />
                <Figure name="Work not handed in" value={classes.length > 0 && String(notHandedIn(classes))} />
              </dl>
              <JumpBar items={[['subjects', 'Subjects'], ['attendance', 'Attendance'], ...(full ? [['history', 'Academic history'] as const] : []), ['details', 'Details']]} beside={!s.private}>
                {(sessions.length > 1 || (sessions.length === 1 && academic_session_id !== sessions[0]!.id)) && (
                  <Filter label="Session" value={academic_session_id ?? ''} onChange={(e) => setSession(e.target.value)}>
                    {!sessions.some((x) => x.id === academic_session_id) && <option value={academic_session_id ?? ''}>Current session</option>}
                    {sessions.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                  </Filter>
                )}
              </JumpBar>
              <div className="split">
                <div>
                  <section id="subjects" className="part" key={`s${academic_session_id}`}>
                    <h2>Subjects</h2>
                    {classes.length === 0
                      ? <Empty>{isTeacher(me) && !seesMore(me) && !full ? 'None of your classes in this session.' : 'No classes in this session.'}</Empty>
                      : <Subjects classes={classes} student={id} ended={ended} />}
                  </section>
                  {classes.length > 0 && <section id="attendance" className="part" key={`a${academic_session_id}`}><h2>Attendance</h2><Days classes={classes} /></section>}
                  {full && <section id="history" className="part"><h2>Academic history</h2><Load q={history}>{(x) => <Timeline h={x} admin={admin} />}</Load></section>}
                </div>
                <aside id={s.private ? undefined : 'details'} className="part">
                  <div className={s.private ? 'wide-window' : undefined}>
                    <h2>Contact</h2>
                    <Facts rows={[['Phone', s.phone], ['Email', s.email]]} />
                    {s.private && <><h2>Emergency contact</h2><Facts rows={[['Name', s.private.guardian_name], ['Phone', s.private.guardian_phone]]} /></>}
                  </div>
                  <h2>Studies</h2>
                  <Facts rows={[['Program', s.program.name], ['Section', s.section?.name], ['Batch', s.batch_year], ...(h?.program.started ? [['Started', fullDate(h.program.started)] as [string, string]] : []), ['Status', STUDY[s.study_status]]]} />
                  {s.private && s.private.statuses.length > 0 && <StatusChanges list={s.private.statuses} />}
                  {!!s.private?.breaks?.breaks.length && <><h2>Study breaks</h2><Breaks b={s.private.breaks} /></>}
                </aside>
              </div>
              {s.private && <section id="details" className="part"><h2>Details</h2><DetailGroups groups={s.private.details} /></section>}
            </>
          )
        }}
      </Load>
    </>
  )
}

const SavePdf = ({ id }: { id: number }) => {
  const pdf = useSave(() => download(`/records/students/${id}/history/pdf`))
  return <div className="actions"><Button icon="save" busy={pdf.isPending} title="Academic history as a PDF" onClick={() => pdf.mutate()}>Save as PDF</Button></div>
}

/** Dropped out, passed out, study break, came back: the newest first. Not for teachers. */
const StatusChanges = ({ list }: { list: StudentStatusOut[] }) => (
  <>
    <h2>Changes of the status</h2>
    <ul className="status-changes">
      {list.map((x) => (
        <li key={x.made_at + x.status}>
          <b>{x.status === 'studying' ? 'Came back' : STUDY[x.status]}, {fullDate(x.on_date)}</b>
          {x.reason && <span>{x.reason}</span>}
          <small>{x.session && `${x.session}, `}by {x.made_by}</small>
        </li>
      ))}
    </ul>
  </>
)

/** To the list as it was left (search, filters, page), or to the page that opened this one. */
function BackLink() {
  const go = useNavigate()
  const { state, key } = useLocation() as { state: { list?: string } | null; key: string }
  const me = useMe()
  if (state?.list !== undefined || key === 'default') return seesRecords(me) ? <Back to={`/${isAdmin(me) ? 'students' : 'records'}${state?.list ?? ''}`}>Students</Back> : <Back to="/courses">Courses</Back>
  return <button type="button" className="back" onClick={() => go(-1)}><Icon name="left" size={16} />Back</button>
}

const Figure = ({ name, value, more }: { name: string; value?: string | false | null; more?: string | 0 | null }) => (
  <div><dt>{name}</dt><dd>{value || '–'}{value && more && <small> {more}</small>}</dd></div>
)

/** Links to the parts of the page. They stay on top while you scroll and show where you are. */
function JumpBar({ items, beside, children }: { items: (readonly [string, string])[]; beside: boolean; children: ReactNode }) {
  const [here, setHere] = useState(items[0]![0])
  const ids = items.map(([id]) => id).join(' ')
  useEffect(() => {
    const look = () => {
      const scale = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16 || 1
      // for a teacher the few details stand next to the subjects in a wide window, not below them
      const parts = ids.split(' ').filter((x) => !beside || x !== 'details' || window.innerWidth <= 1240).map((x) => document.getElementById(x)).filter((x) => x !== null)
      const end = window.scrollY > 0 && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4
      const part = end ? parts.at(-1) : (parts.filter((x) => x.getBoundingClientRect().top < 190 * scale).at(-1) ?? parts[0])
      if (part) setHere(part.id)
    }
    window.addEventListener('scroll', look, { passive: true })
    return () => window.removeEventListener('scroll', look)
  }, [ids, beside])
  return (
    <div className="jump">
      <nav className="tabs" aria-label="Parts of this page">
        {items.map(([id, label]) => (
          <button key={id} type="button" className={`${id === here ? 'active' : ''} ${beside && id === 'details' ? 'narrow-only' : ''}`} aria-current={id === here ? 'true' : undefined}
            onClick={() => document.getElementById(id)?.scrollIntoView({ block: 'start' })}>{label}</button>
        ))}
      </nav>
      {children}
    </div>
  )
}

/** A table row that opens and closes more about its subject. */
function OpenRow({ c, open, onToggle, cells, columns, children }: { c: StudentClass; open: boolean; onToggle: () => void; cells: ReactNode; columns: number; children: ReactNode }) {
  return (
    <Fragment>
      <tr className={open ? 'opens is-open' : 'opens'} onClick={onToggle}>
        <td>
          <button type="button" className="name" aria-expanded={open}>{c.offering.subject.name}</button>
          <small>{c.offering.teachers.map((t) => t.full_name).join(', ') || 'No teacher yet'}{!c.enrolled && ' · left the class'}</small>
        </td>
        {cells}
        <td className="turn"><Icon name={open ? 'down' : 'right'} size={18} /></td>
      </tr>
      {open && <tr className="inside"><td colSpan={columns}>{children}</td></tr>}
    </Fragment>
  )
}

// ---------- subjects ----------
function Subjects({ classes, student, ended }: { classes: StudentClass[]; student: number; ended: boolean }) {
  const [open, setOpen] = useState<number | null>(null)
  const part = (c: StudentClass, type: string) => {
    const all = c.parts.filter((p) => p.type === type)
    if (!all.length) return '–'
    const marked = all.filter((p) => p.earned !== null)
    return `${marked.length ? num(marked.reduce((n, p) => n + p.earned!, 0)) : '–'} / ${num(all.reduce((n, p) => n + p.max_marks, 0))}`
  }
  return (
    <div className="scroll">
      <table className="table opening">
        <thead><tr><th>Subject</th><th className="att-cell">Attendance</th><th className="n wide-only">Assignments</th><th className="n wide-only">DQs</th><th className="n">{ended ? 'Total' : 'Total so far'}</th><th /></tr></thead>
        <tbody>
          {classes.map((c) => {
            const a = present([c])
            return (
              <OpenRow key={c.offering.id} c={c} columns={6} open={open === c.offering.id} onToggle={() => setOpen(open === c.offering.id ? null : c.offering.id)}
                cells={
                  <>
                    <td className="att-cell">
                      {a.percent === null ? <span className="mute">Not taken yet</span> : <><div className="spread"><span>{num(a.have)} of {a.of}</span><b>{a.percent}%</b></div><Bar percent={a.percent} color={goodness(a.percent)} /></>}
                    </td>
                    <td className="n wide-only">{part(c, 'assignment')}</td><td className="n wide-only">{part(c, 'discussion')}</td>
                    <td className="n"><b>{c.grade ? `${num(c.grade.total)} / ${num(c.grade.max_total)}` : `${num(c.so_far.total)} / ${num(c.so_far.max_total)}`}</b>{c.grade?.letter && <small>Grade {c.grade.letter}</small>}</td>
                  </>
                }>
                <SubjectMarks c={c} student={student} />
              </OpenRow>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function SubjectMarks({ c, student }: { c: StudentClass; student: number }) {
  const open = mayOpen(useMe(), c.offering)
  return (
    <div className="subject-marks">
      <div>
        {c.work.length === 0 ? <p className="mute">No work yet.</p> : (
          <table className="table">
            <thead><tr><th>Work</th><th>Status</th><th className="n">Marks</th></tr></thead>
            <tbody>
              {c.work.map((w) => (
                <tr key={w.assignment_id}>
                  <td>{open ? <Link to={`/work/${w.assignment_id}?student=${student}`}><b>{w.title}</b></Link> : <b>{w.title}</b>}<small>{kindName(w.kind)}, week {w.week_no}</small></td>
                  <td><Status value={w.result.status} /></td><td className="n">{num(w.result.final_marks)} / {num(w.max_marks)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <div>
        <PartsTable parts={c.parts} soFar={c.so_far} grade={c.grade} />
        {open && <p><Link to={`/classes/${c.offering.id}/grades/${student}`}>All marks, week by week</Link></p>}
        {open && <p><Link to={`/classes/${c.offering.id}`}>Open the class</Link></p>}
      </div>
    </div>
  )
}

// ---------- attendance ----------
function Days({ classes }: { classes: StudentClass[] }) {
  const [open, setOpen] = useState<number | null>(classes[0]!.offering.id)
  return (
    <div className="scroll">
      <table className="table opening days-table">
        <thead><tr><th>Subject</th><th className="wide-only">Last 10 class days</th><th className="n">P / LP / A</th><th /></tr></thead>
        <tbody>
          {classes.map((c) => {
            const { days, score } = c.attendance
            return (
              <OpenRow key={c.offering.id} c={c} columns={4} open={open === c.offering.id} onToggle={() => setOpen(open === c.offering.id ? null : c.offering.id)}
                cells={
                  <>
                    <td className="wide-only">{days.length === 0 ? <span className="mute">Not taken yet</span> : <span className="last-days">{days.slice(-10).map((d) => <span key={d.date} title={day(d.date) + (d.on_leave ? ', approved leave' : '')}><Mark value={d.status} /></span>)}</span>}</td>
                    <td className="n">{score.present} / {score.late} / {score.absent}</td>
                  </>
                }>
                <Weeks c={c} />
              </OpenRow>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

const dayLook = (d: SchoolDay): [string, string] =>
  d.marks.length ? [d.marks[0]!.mark, d.marks.map((m) => m.mark).join(', ')] : d.gone ? ['off', { moved: 'moved', waits: 'waits', cancelled: 'no class' }[d.gone.state]]
    : d.holiday && !d.comes.length ? ['off', 'H'] : d.beforeJoining || d.future ? ['off', '–'] : ['gap', 'not taken']
const dayTitle = (d: SchoolDay) => [
  d.gone && goneText(d.gone), ...d.marks.filter((m) => m.from).map((m) => fromText(m.from!)), ...d.comes.filter((x) => !d.marks.some((m) => m.from === x)).map(fromText), d.holiday && `Holiday: ${d.holiday}`,
  d.beforeJoining && !d.marks.length && 'Before the student joined the class', d.marks.some((m) => m.leave) && 'Approved leave',
].filter(Boolean).join('. ') || undefined

/** Every class day of the session, week by week, and the dates that matter written out. */
function Weeks({ c }: { c: StudentClass }) {
  const a = c.attendance
  const { columns, weeks } = schoolWeeks(a)
  const dates = (status: string) => a.days.filter((d) => d.status === status).map((d) => day(d.date) + (d.on_leave ? ' (approved leave)' : '')).join(', ')
  const holidays = weeks.flat().filter((d) => d.holiday && d.inSession).map((d) => `${day(d.date)} (${d.holiday})`).join(', ')
  const late = lateNote(a.score)
  const moved = a.changes.filter((x) => x.to_day !== x.day).map((x) => `${day(x.day)}: ${goneText(x).toLowerCase()}`).join(', ')
  const rows = [['Absent', dates('A')], ['Late', dates('LP')], ['Holiday', holidays], ['Changed', moved]].filter(([, x]) => x)
  return (
    <div className="attendance-weeks">
      <table className="weeks-table" aria-label={`Attendance in ${c.offering.subject.name}`}>
        <thead><tr><th><span className="phone-hide">Week</span></th>{columns.map((x) => <th key={x}>{DAY_NAMES[x - 1]}</th>)}</tr></thead>
        <tbody>
          {weeks.map((w, i) => (
            <tr key={i}>
              <th><span className="phone-hide">Week </span>{i + 1}</th>
              {w.map((d) => {
                if (!d.inSession) return <td key={d.date} />
                const [look, text] = dayLook(d)
                return (
                  <td key={d.date} className={`${look}${d.date === a.today ? ' today' : ''}`} title={dayTitle(d)}>
                    {dayMonth(d.date)} <b>{text}</b>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > 0 && <dl>{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}
      <p className="mute">
        Of the whole session: {num(a.score.percent)}% ({num(a.score.points)} of {many(a.score.class_days, 'class day')}){a.score.marks !== null && `, ${num(a.score.marks)} marks`}.
        {late && ` ${late}.`}{a.joined_on > a.session_start && ` Joined on ${day(a.joined_on)}; the days before do not count.`}
      </p>
    </div>
  )
}

// ---------- academic history ----------
function Timeline({ h, admin }: { h: HistoryOut; admin: boolean }) {
  if (!h.sessions.length) return <Empty>No sessions yet.</Empty>
  return (
    <>
      {h.credits_missing && <Note>Courses without credits are not in the GPA. {admin ? 'You' : 'The admin'} can add the credits of a course on the page Courses.</Note>}
      <ol className="timeline">
        {[...h.sessions].reverse().map((s) => <TimelineSession key={s.name + s.start_date} s={s} />)}
      </ol>
    </>
  )
}

const LEFT = { dropped_out: 'Dropped out', not_finished: 'Not finished', study_break: 'Study break' }
const leftHow = (c: HistorySession['courses'][number]) => (c.status in LEFT ? LEFT[c.status as keyof typeof LEFT] : null)

function TimelineSession({ s }: { s: HistorySession }) {
  const left = s.courses.every(leftHow) ? leftHow(s.courses[0]!) : null
  return (
    <li className={s.running && !left ? 'running' : ''}>
      <header>
        <div><h3>{s.name}</h3><small>{dayMonth(s.start_date)} to {dayMonth(s.end_date)}</small></div>
        <div>
          <b>{left ?? (s.running ? 'Running now' : s.gpa === null ? 'No GPA yet' : `GPA ${s.gpa.toFixed(2)}`)}</b>
          <small>{left ? 'no grades' : s.running ? 'grades come at the end' : `${many(s.credits, 'credit')}${s.gpa === null || s.gpa_in_all === null ? '' : `, GPA in all ${s.gpa_in_all.toFixed(2)}`}`}</small>
        </div>
      </header>
      <ul>
        {s.courses.map((c) => (
          <li key={c.code}>
            <div><b>{c.name}</b><small>{c.code}{c.status === 'waiting' && ', waiting for the grade'}{!left && leftHow(c) && `, ${leftHow(c)!.toLowerCase()}`}</small></div>
            <span>{c.credits === null ? <span className="mute">credits not set</span> : many(c.credits, 'credit')}</span>
            <span>{c.letter ? <b className="grade-box">{c.letter}</b> : <span className="mute">–</span>}</span>
          </li>
        ))}
      </ul>
    </li>
  )
}
