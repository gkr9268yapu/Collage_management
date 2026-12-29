import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { isAdmin, isTeacher, mayChooseTeachers, mayCorrect, mayRun, seesMore } from '../../lib/access'
import { query } from '../../lib/api'
import { useGet } from '../../lib/data'
import { day, many, num, sectionName } from '../../lib/format'
import { useMe } from '../../lib/session'
import { SessionPicker, useSessions } from '../../lib/sessions'
import type { HomeOut, OfferingOut, SummaryOut } from '../../lib/types'
import { Back, Empty, Filter, LinkButton, Load, PageHead, Person, SearchBox, TabButtons, Tag } from '../../ui/kit'
import { ClassTeachers, ManageClass } from '../admin/ManageClass'
import { MarksOfClass } from './ClassParts'
import { soFar } from '../shared/parts'

type Part = 'attendance' | 'work' | 'grades' | ''

/** Step one of Attendance, Assignments and Grades: which class? */
export function ClassListPage({ title, part }: { title: string; part: Part }) {
  const { param } = useSessions()
  const me = useMe()
  const [params, setParams] = useSearchParams()
  const all = seesMore(me) && params.has('all')
  const q = useGet<OfferingOut[]>(`/offerings/mine${query({ academic_session: param, everything: all ? 'true' : '' })}`)
  return (
    <>
      <PageHead title={title}><SessionPicker /></PageHead>
      {seesMore(me) && <TabButtons value={all ? 'all' : 'mine'} onChange={(v) => setParams(v === 'all' ? { all: '1' } : {}, { replace: true })} items={[['mine', 'My classes'], ['all', isAdmin(me) ? 'All classes' : `All of ${me.head!.program.code}`]]} />}
      <Load q={q}>{(list) => list.length ? <ClassTable list={list} part={part} teachers={all || me.role === 'admin'} /> : <Empty>{isAdmin(me) && (all || !isTeacher(me)) ? 'This session has no classes yet. Add them under Courses.' : 'You have no classes in this session.'}</Empty>}</Load>
    </>
  )
}

export function ClassTable({ list, part, teachers = true }: { list: OfferingOut[]; part: Part; teachers?: boolean }) {
  const go = useNavigate()
  const [find, setFind] = useState('')
  const [program, setProgram] = useState('')
  const today = useGet<HomeOut>(part === 'attendance' ? '/me/home' : null).data
  const programs = [...new Map(list.map((o) => [o.program.id, o.program])).values()]
  const shown = list.filter((o) =>
    (!program || String(o.program.id) === program) &&
    `${o.subject.name} ${o.subject.code} ${o.section.name} ${o.teachers.map((t) => t.full_name).join(' ')}`.toLowerCase().includes(find.trim().toLowerCase()))
  const link = (o: OfferingOut) => `/classes/${o.id}${part && `/${part}`}`
  const status = (o: OfferingOut) => {
    const c = today?.classes_today.find((x) => x.offering_id === o.id)
    // the admin gets only the classes that are still open; when every class of the list has class today, the others are done
    const done = c?.taken || (!c && !!today && today.classes_total > 0 && today.classes_total === list.length)
    if (done) return <Tag kind="good">Taken today</Tag>
    return c ? <Tag kind="warn">Not taken today</Tag> : '–'
  }
  return (
    <>
      {(list.length > 8 || programs.length > 1) && (
        <div className="filters">
          <SearchBox value={find} onChange={setFind} placeholder="Find a class" />
          {programs.length > 1 && <Filter label="Program" value={program} onChange={(e) => setProgram(e.target.value)}><option value="">All</option>{programs.map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}</Filter>}
          <span className="mute total">{many(shown.length, 'class', 'classes')}</span>
        </div>
      )}
      <div className="scroll">
        <table className="table pick">
          <thead><tr><th>Subject</th><th>Section</th>{teachers && <th>Teacher</th>}{part === 'attendance' && <th>Today</th>}</tr></thead>
          <tbody>
            {shown.map((o) => (
              <tr key={o.id} onClick={() => go(link(o))}>
                <td><Link to={link(o)} onClick={(e) => e.stopPropagation()}><b>{o.subject.name}</b></Link><small>{o.subject.code}</small></td>
                <td>{o.program.code}-{o.section.name}</td>
                {teachers && <td>{o.teachers.map((t) => t.full_name).join(', ') || <span className="soon">No teacher</span>}</td>}
                {part === 'attendance' && <td>{status(o)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!shown.length && <Empty>No class matches.</Empty>}
    </>
  )
}

export const classTitle = (o: OfferingOut) => `${o.subject.name}, ${sectionName(o)}`
export const ClassCrumb = ({ o }: { o: OfferingOut }) => <Back to={`/classes/${o.id}`}>{classTitle(o)}</Back>

/** One class: its work, students, and for the admin its teachers and enrolments. */
export function ClassPage() {
  const { id } = useParams()
  const me = useMe()
  const q = useGet<OfferingOut>(`/offerings/${id}`)
  return (
    <Load q={q}>
      {(o) => (
        <>
          <PageHead crumb={<Back to="/courses">Courses</Back>} title={o.subject.name} sub={`${o.subject.code}, ${sectionName(o)}. ${o.academic_session.name}${o.teachers.length ? `. ${o.teachers.map((t) => t.full_name).join(', ')}` : ''}`}>
            <LinkButton icon="check" to={`/classes/${id}/attendance`}>Attendance</LinkButton>
            <LinkButton icon="doc" to={`/classes/${id}/work`}>Assignments</LinkButton>
            <LinkButton icon="book" to={`/classes/${id}/resources`}>Resources</LinkButton>
            <LinkButton icon="chart" to={`/classes/${id}/grades`}>Grades</LinkButton>
            {mayRun(me, o) && <LinkButton icon="chat" to={`/classes/${id}/chat`}>Announcements</LinkButton>}
            {mayCorrect(me, o) && <LinkButton icon="history" to={`/classes/${id}/changes`}>Change history</LinkButton>}
          </PageHead>
          {isAdmin(me) ? <ManageClass o={o} /> : <div className="split"><ClassStudents o={o} /><aside>{mayChooseTeachers(me, o) && <ClassTeachers o={o} base={`/offerings/${o.id}`} choices />}<MarksOfClass o={o} canEdit={mayRun(me, o) && o.academic_session.status === 'current'} /></aside></div>}
        </>
      )}
    </Load>
  )
}

export function ClassStudents({ o }: { o: OfferingOut }) {
  const q = useGet<SummaryOut>(`/offerings/${o.id}/attendance/summary`)
  const [find, setFind] = useState('')
  return (
    <section className="block">
      <h2>Students</h2>
      <Load q={q}>
        {(s) => {
          const rows = s.students.filter((x) => x.enrolled && `${x.full_name} ${x.student_no}`.toLowerCase().includes(find.trim().toLowerCase()))
          if (!s.students.some((x) => x.enrolled)) return <Empty>No students are in this class yet.</Empty>
          return (
            <>
              <div className="filters"><SearchBox value={find} onChange={setFind} placeholder="Find a student" /><span className="mute total">{many(rows.length, 'student')}</span></div>
              <div className="scroll">
                <table className="table id-first">
                  <thead><tr><th>ID</th><th>Student</th><th>Joined</th><th className="n">Present so far</th></tr></thead>
                  <tbody>
                    {rows.map((x) => (
                      <tr key={x.student_id}>
                        <td className="mute">{x.student_no}</td>
                        <td><Person person={{ id: x.student_id, full_name: x.full_name, photo_id: x.photo_id }} to={`/students/${x.student_id}`} /></td>
                        <td><Joined s={x} start={s.session_start} /></td>
                        <td className="n"><SoFar s={x} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )
        }}
      </Load>
    </section>
  )
}
/** "3 of 4": present on 3 of the 4 days taken for this student. Not a percent: that would look like the final result. */
export function SoFar({ s }: { s: { points: number; days: number } }) {
  const n = soFar(s)
  return n === null ? <span className="mute">–</span> : <span className={n < 75 ? 'nowrap bad-text' : 'nowrap'}>{num(s.points)} of {s.days}</span>
}
/** When a student joined the class (bold: after the session began), and out of how many class days they are counted. */
export function Joined({ s, start }: { s: { joined_on: string; class_days: number }; start: string }) {
  return <span className="nowrap">{s.joined_on > start ? <b>{day(s.joined_on)}</b> : day(s.joined_on)}<small>{many(s.class_days, 'class day')}</small></span>
}
