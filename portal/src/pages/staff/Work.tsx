import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { fromInput, kindName, many, num, toInput, when } from '../../lib/format'
import type { AcademicSessionOut, AssignmentOut, OfferingOut, RulesOut } from '../../lib/types'
import { useSessions, weekOf } from '../../lib/sessions'
import { Area, Back, Button, Check, Empty, Filter, IconButton, Input, LinkButton, Load, PageHead, Select, Tag } from '../../ui/kit'
import { ClassCrumb, classTitle } from './Classes'

export function WorkPage() {
  const { id } = useParams()
  const o = useGet<OfferingOut>(`/offerings/${id}`)
  const q = useGet<AssignmentOut[]>(`/offerings/${id}/assignments`)
  const { data: rules } = useGet<RulesOut>('/assignment-rules')
  const [week, setWeek] = useState('')
  return (
    <Load q={o}>
      {(c) => (
        <>
          <PageHead crumb={<ClassCrumb o={c} />} title="Assignments and DQs"
            sub={rules && `Usual week: ${many(rules.assignments_per_week, 'assignment')} and ${rules.dq_per_week_min === rules.dq_per_week_max ? many(rules.dq_per_week_max, 'DQ') : `${rules.dq_per_week_min} to ${rules.dq_per_week_max} DQs`}`}>
            <LinkButton kind="main" icon="plus" to={`/classes/${id}/work/new`}>New</LinkButton>
          </PageHead>
          <Load q={q}>
            {(all) => {
              if (!all.length) return <Empty action={<LinkButton to={`/classes/${id}/work/new`}>Add the first one</LinkButton>}>No assignments or DQs yet.</Empty>
              const weeks = [...new Set(all.map((a) => a.week_no))].sort((x, y) => y - x)
              return (
                <>
                  {weeks.length > 1 && <div className="filters"><Filter label="Week" value={week} onChange={(e) => setWeek(e.target.value)}><option value="">All</option>{weeks.map((w) => <option key={w}>{w}</option>)}</Filter></div>}
                  {weeks.filter((w) => !week || w === Number(week)).map((w) => (
                    <section key={w} className="block">
                      <h2>Week {w}</h2>
                      <div className="scroll">
                        <table className="table same">
                          <thead><tr><th>Work</th><th>Due</th><th className="n">Marks</th><th>Handed in</th><th>Marked</th><th /></tr></thead>
                          <tbody>
                            {all.filter((a) => a.week_no === w).map((a) => {
                              const n = a.counts!
                              const wait = n.submitted - n.graded
                              return (
                                <tr key={a.id}>
                                  <td><Link to={`/work/${a.id}`}><b>{a.title}</b></Link><small>{kindName(a.kind)}</small></td>
                                  <td className="nowrap">{a.due_at ? when(a.due_at) : 'No due date'}</td>
                                  <td className="n">{num(a.max_marks)}</td>
                                  <td>{a.published ? <>{n.submitted} of {n.students}{n.late > 0 && <small>{n.late} late</small>}</> : <Tag kind="grey">Draft</Tag>}</td>
                                  <td>{a.published && <>{n.graded}{wait > 0 && <small className="soon">{wait} to mark</small>}</>}</td>
                                  <td className="end"><LinkButton small to={`/work/${a.id}`} kind={wait > 0 ? 'main' : 'plain'}>{wait > 0 ? 'Mark' : 'Open'}</LinkButton></td>
                                </tr>
                              )
                            })}
                          </tbody>
                        </table>
                      </div>
                    </section>
                  ))}
                </>
              )
            }}
          </Load>
        </>
      )}
    </Load>
  )
}

/** New work for a class, or change existing work. */
export function WorkFormPage() {
  const { id, work } = useParams()
  const a = useGet<AssignmentOut>(work ? `/assignments/${work}` : null)
  const classId = id ?? a.data?.offering_id
  const o = useGet<OfferingOut>(classId ? `/offerings/${classId}` : null)
  const { sessions } = useSessions()
  if (work && !a.data) return <Load q={a}>{() => null}</Load>
  return <Load q={o}>{(c) => <WorkForm key={work ?? 'new'} o={c} a={a.data ?? null} session={sessions.find((s) => s.id === c.academic_session.id)} />}</Load>
}

function WorkForm({ o, a, session }: { o: OfferingOut; a: AssignmentOut | null; session?: AcademicSessionOut }) {
  const go = useNavigate()
  const { data: rules } = useGet<RulesOut>('/assignment-rules')
  const [v, setV] = useState({
    kind: a?.kind ?? 'assignment', week: String(a?.week_no ?? (session && weekOf(session)) ?? 1), title: a?.title ?? '', description: a?.description ?? '',
    max: a ? num(a.max_marks) : '10', due: toInput(a?.due_at ?? null), end: toInput(a?.end_at ?? null),
  })
  const [questions, setQuestions] = useState<string[]>(a?.questions ?? [])
  const [publish, setPublish] = useState(a?.published ?? true)
  const set = (name: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [name]: e.target.value })
  const save = useSave(
    () => api<AssignmentOut>(a ? `/assignments/${a.id}` : `/offerings/${o.id}/assignments`, {
      method: a ? 'PUT' : 'POST',
      json: {
        kind: v.kind, week_no: Number(v.week), title: v.title.trim(), description: v.description.trim() || null, max_marks: v.max,
        due_at: fromInput(v.due), end_at: v.due ? fromInput(v.end) : null, questions: questions.map((q) => q.trim()).filter(Boolean), publish,
      },
    }),
    { again: [`/offerings/${o.id}`, '/assignments', '/me/home'], done: publish ? (a?.published ? 'Saved' : 'Published') : 'Saved as a draft', then: (r) => go(a ? `/work/${r.id}` : `/classes/${o.id}/work`) },
  )
  const answered = (a?.counts?.submitted ?? 0) > 0
  const leave = a ? `/work/${a.id}` : `/classes/${o.id}/work`
  return (
    <>
      <PageHead crumb={<Back to={leave}>{classTitle(o)}</Back>} title={a ? `Edit ${a.kind === 'discussion' ? 'DQ' : 'assignment'}` : 'New assignment or DQ'} />
      <form className="form-page wide" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
        <div className="form-grid">
          <div className="half">
            <Select label="Kind" value={v.kind} disabled={answered} onChange={set('kind')} hint={v.kind === 'discussion' ? 'Students see each other’s answers after posting their own, and reply' : 'Only you and the student see the answer'}>
              <option value="assignment">Assignment</option><option value="discussion">Discussion question (DQ)</option>
            </Select>
          </div>
          <div className="half">
            <Select label="Week" value={v.week} onChange={set('week')}>{Array.from({ length: Math.max(o.academic_session.weeks, Number(v.week)) }, (_, i) => <option key={i}>{i + 1}</option>)}</Select>
          </div>
          <div><Input label="Title" value={v.title} required maxLength={200} onChange={set('title')} /></div>
          <div><Area label="Instructions" value={v.description} maxLength={20000} rows={5} onChange={set('description')} /></div>
          <fieldset>
            <legend>Questions (optional)</legend>
            {questions.map((q, i) => (
              <div key={i} className="question">
                <Area label={`Question ${i + 1}`} value={q} rows={2} maxLength={5000} onChange={(e) => setQuestions(questions.map((x, j) => (j === i ? e.target.value : x)))} />
                <IconButton icon="trash" label={`Remove question ${i + 1}`} onClick={() => setQuestions(questions.filter((_, j) => j !== i))} />
              </div>
            ))}
            {questions.length < 50 && <Button small icon="plus" onClick={() => setQuestions([...questions, ''])}>Add a question</Button>}
          </fieldset>
          <div className="third"><Input label="Full marks" type="number" min={0.01} max={1000} step="any" required value={v.max} onChange={set('max')} /></div>
          <div className="third"><Input label="Due" type="datetime-local" value={v.due} onChange={set('due')} hint={v.due ? undefined : 'Empty: no due date'} /></div>
          <div className="third"><Input label="Closes for late work" type="datetime-local" value={v.end} min={v.due || undefined} disabled={!v.due} onChange={set('end')} hint={rules && `Empty: ${many(rules.late_days, 'day')} after the due date. ${num(rules.late_penalty_percent)}% is cut per late day.`} /></div>
          {!(a?.published && answered) && <div><Check label={<><b>Students can see it</b><small>{publish ? 'They get a notification when you publish it.' : 'It stays a draft that only you and the college office see.'}</small></>} checked={publish} onChange={(e) => setPublish(e.target.checked)} /></div>}
        </div>
        <div className="actions left"><Button type="submit" kind="main" busy={save.isPending}>{publish && !a?.published ? 'Publish' : 'Save'}</Button><LinkButton to={leave}>Cancel</LinkButton></div>
      </form>
    </>
  )
}
