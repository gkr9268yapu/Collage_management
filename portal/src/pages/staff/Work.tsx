import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { isAdmin, mayRun } from '../../lib/access'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { fromInput, kindName, many, num, toInput, when } from '../../lib/format'
import type { AssignmentOut, OfferingOut, RulesOut } from '../../lib/types'
import { useMe } from '../../lib/session'
import { useSessions, weekDays, weekList, weekOf } from '../../lib/sessions'
import { Area, Back, Button, Check, Empty, IconButton, Input, LinkButton, Load, PageHead, Select, TabButtons, Tag } from '../../ui/kit'
import { ClassCrumb, classTitle } from './Classes'

type Kind = 'assignment' | 'discussion'
const NAME: Record<Kind, string> = { assignment: 'assignment', discussion: 'DQ' }

/** Teachers fill in work while the session runs; the college office always can (the server decides). */
function useClassWeeks(o: OfferingOut) {
  const { sessions } = useSessions()
  const me = useMe()
  return { session: sessions.find((s) => s.id === o.academic_session.id), canAdd: isAdmin(me) || (mayRun(me, o) && o.academic_session.status === 'current') }
}

/** Every week of the session is here from the start; nobody has to add weeks. */
export function WorkPage() {
  const { id } = useParams()
  const o = useGet<OfferingOut>(`/offerings/${id}`)
  const q = useGet<AssignmentOut[]>(`/offerings/${id}/assignments`)
  const { data: rules } = useGet<RulesOut>('/assignment-rules')
  return (
    <Load q={o}>
      {(c) => (
        <>
          <PageHead crumb={<ClassCrumb o={c} />} title="Assignments and DQs"
            sub={rules && `Usual week: ${many(rules.assignments_per_week, 'assignment')} and ${rules.dq_per_week_min === rules.dq_per_week_max ? many(rules.dq_per_week_max, 'DQ') : `${rules.dq_per_week_min} to ${rules.dq_per_week_max} DQs`}`} />
          <Load q={q}>{(all) => <Weeks o={c} all={all} />}</Load>
        </>
      )}
    </Load>
  )
}

function Weeks({ o, all }: { o: OfferingOut; all: AssignmentOut[] }) {
  const { session, canAdd } = useClassWeeks(o)
  const now = session && weekOf(session)
  return weekList(o.academic_session.weeks, all).map((w) => {
    const items = all.filter((a) => a.week_no === w)
    return (
      <section key={w} className="week" aria-label={`Week ${w}`}>
        <div className="week-head">
          <h2><Link to={`/classes/${o.id}/work/week/${w}`}>Week {w}</Link></h2>
          <span className="mute">{session && weekDays(session, w)}</span>
          {w === now && <Tag kind="good">This week</Tag>}
          <span className="push">{!items.length && <span className="mute">Not added yet</span>}{canAdd && <LinkButton small icon="plus" to={`/classes/${o.id}/work/week/${w}`}>Add questions</LinkButton>}</span>
        </div>
        {items.length > 0 && <StaffWork items={items} />}
      </section>
    )
  })
}

function StaffWork({ items, edit }: { items: AssignmentOut[]; edit?: boolean }) {
  return (
    <div className="scroll">
      <table className="table same">
        <thead><tr><th>Work</th><th>Due</th><th className="n">Marks</th><th>Handed in</th><th>Marked</th><th /></tr></thead>
        <tbody>
          {items.map((a) => {
            const n = a.counts!
            const wait = n.submitted - n.graded
            return (
              <tr key={a.id}>
                <td><Link to={`/work/${a.id}`}><b>{a.title}</b></Link><small>{kindName(a.kind)}</small></td>
                <td className="nowrap">{a.due_at ? when(a.due_at) : 'No due date'}</td>
                <td className="n">{num(a.max_marks)}</td>
                <td>{a.published ? <>{n.submitted} of {n.students}{n.late > 0 && <small>{n.late} late</small>}</> : <Tag kind="grey">Draft</Tag>}</td>
                <td>{a.published && <>{n.graded}{wait > 0 && <small className="soon">{wait} to mark</small>}</>}</td>
                <td className="end nowrap">{edit && <><LinkButton small to={`/work/${a.id}/edit`}>Edit</LinkButton>{' '}</>}<LinkButton small to={`/work/${a.id}`} kind={wait > 0 ? 'main' : 'plain'}>{wait > 0 ? 'Mark' : 'Open'}</LinkButton></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/** One week: switch between the assignment and the DQs, and fill in as many as you want. */
export function WeekPage() {
  const { id, week } = useParams()
  const o = useGet<OfferingOut>(`/offerings/${id}`)
  const q = useGet<AssignmentOut[]>(`/offerings/${id}/assignments`)
  return <Load q={o}>{(c) => <Load q={q}>{(all) => (weekList(c.academic_session.weeks, all).includes(Number(week)) ? <OneWeek key={week} o={c} all={all} week={Number(week)} /> : <Empty>This session has no week {week}.</Empty>)}</Load>}</Load>
}

function OneWeek({ o, all, week }: { o: OfferingOut; all: AssignmentOut[]; week: number }) {
  const { session, canAdd } = useClassWeeks(o)
  const [params, setParams] = useSearchParams()
  const kind: Kind = params.get('tab') === 'dq' ? 'discussion' : 'assignment'
  const [more, setMore] = useState(false)
  const mine = all.filter((a) => a.week_no === week)
  const items = mine.filter((a) => a.kind === kind)
  const count = (k: Kind) => mine.filter((a) => a.kind === k).length
  const last = weekList(o.academic_session.weeks, all).length
  const to = (w: number) => `/classes/${o.id}/work/week/${w}${kind === 'discussion' ? '?tab=dq' : ''}`
  return (
    <>
      <PageHead crumb={<Back to={`/classes/${o.id}/work`}>{classTitle(o)}</Back>} title={`Week ${week}`} sub={session && weekDays(session, week)}>
        {week > 1 && <LinkButton to={to(week - 1)}>Week {week - 1}</LinkButton>}
        {week < last && <LinkButton to={to(week + 1)}>Week {week + 1}</LinkButton>}
      </PageHead>
      <TabButtons value={kind} onChange={(k) => { setMore(false); setParams(k === 'discussion' ? { tab: 'dq' } : {}, { replace: true }) }}
        items={[['assignment', `Assignment (${count('assignment')})`], ['discussion', `DQs (${count('discussion')})`]]} />
      {items.length > 0 && <div className="block"><StaffWork items={items} edit={canAdd} /></div>}
      {!canAdd ? !items.length && <Empty>No {NAME[kind]} was added in this week.</Empty>
        : !items.length || more ? <WorkForm key={`${kind} ${items.length}`} o={o} a={null} slot={{ week, kind, number: items.length + 1, done: () => setMore(false), cancel: items.length ? () => setMore(false) : undefined }} />
        : <Button icon="plus" onClick={() => setMore(true)}>Add another {NAME[kind]}</Button>}
    </>
  )
}

/** Change existing work. New work is filled in on the page of its week. */
export function WorkFormPage() {
  const { work } = useParams()
  const a = useGet<AssignmentOut>(`/assignments/${work}`)
  const o = useGet<OfferingOut>(a.data ? `/offerings/${a.data.offering_id}` : null)
  if (!a.data) return <Load q={a}>{() => null}</Load>
  return <Load q={o}>{(c) => <WorkForm key={work} o={c} a={a.data!} />}</Load>
}

interface Slot { week: number; kind: Kind; number: number; done: () => void; cancel?: () => void }
type FormProps = { o: OfferingOut } & ({ a: AssignmentOut; slot?: undefined } | { a: null; slot: Slot })
function WorkForm({ o, a, slot }: FormProps) {
  const go = useNavigate()
  const { data: rules } = useGet<RulesOut>('/assignment-rules')
  const [v, setV] = useState({
    kind: a?.kind ?? slot!.kind, week: String(a?.week_no ?? slot!.week), title: a?.title ?? '', description: a?.description ?? '',
    max: a ? num(a.max_marks) : '10', due: toInput(a?.due_at ?? null), end: toInput(a?.end_at ?? null),
  })
  const [questions, setQuestions] = useState<string[]>(a?.questions ?? [''])
  const [publish, setPublish] = useState(a?.published ?? true)
  const set = (name: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [name]: e.target.value })
  const dq = v.kind === 'discussion'
  // the title of new work may stay empty: it gets this name
  const usualTitle = slot && `Week ${slot.week} ${NAME[slot.kind]}${dq || slot.number > 1 ? ` ${slot.number}` : ''}`
  const save = useSave(
    () => api<AssignmentOut>(a ? `/assignments/${a.id}` : `/offerings/${o.id}/assignments`, {
      method: a ? 'PUT' : 'POST',
      json: {
        kind: v.kind, week_no: Number(v.week), title: v.title.trim() || usualTitle, description: v.description.trim() || null, max_marks: v.max,
        due_at: fromInput(v.due), end_at: v.due ? fromInput(v.end) : null, questions: questions.map((q) => q.trim()).filter(Boolean), publish,
      },
    }),
    { again: [`/offerings/${o.id}`, '/assignments', '/me/home'], done: publish ? (a?.published ? 'Saved' : 'Published') : 'Saved as a draft', then: (r) => (slot ? slot.done() : go(`/work/${r.id}`)) },
  )
  const answered = (a?.counts?.submitted ?? 0) > 0
  return (
    <>
      {a && <PageHead crumb={<Back to={`/work/${a.id}`}>{classTitle(o)}</Back>} title={`Edit ${NAME[a.kind as Kind]}`} />}
      <form className="form-page wide" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
        <div className="form-grid">
          {a && <>
            <div className="half">
              <Select label="Kind" value={v.kind} disabled={answered} onChange={set('kind')} hint={dq ? 'Students see each other’s answers after posting their own, and reply' : 'Only you and the student see the answer'}>
                <option value="assignment">Assignment</option><option value="discussion">Discussion question (DQ)</option>
              </Select>
            </div>
            <div className="half">
              <Select label="Week" value={v.week} onChange={set('week')}>{Array.from({ length: Math.max(o.academic_session.weeks, Number(v.week)) }, (_, i) => <option key={i}>{i + 1}</option>)}</Select>
            </div>
          </>}
          <div><Input label="Title" value={v.title} required={!!a} placeholder={usualTitle} maxLength={200} onChange={set('title')} /></div>
          <fieldset>
            <legend>{slot && dq ? 'Question' : 'Questions'}</legend>
            {questions.map((q, i) => (
              <div key={i} className="question">
                <Area label={slot && dq ? `DQ ${slot.number}` : `Question ${i + 1}`} value={q} rows={3} required={!!slot && i === 0 && !v.description.trim()} maxLength={5000} onChange={(e) => setQuestions(questions.map((x, j) => (j === i ? e.target.value : x)))} />
                {!(slot && questions.length === 1) && <IconButton icon="trash" label={`Remove question ${i + 1}`} onClick={() => setQuestions(questions.filter((_, j) => j !== i))} />}
              </div>
            ))}
            {questions.length < 50 && !(slot && dq) && <Button small icon="plus" onClick={() => setQuestions([...questions, ''])}>Add a question</Button>}
          </fieldset>
          <div><Area label="Instructions (optional)" value={v.description} maxLength={20000} rows={slot ? 3 : 5} onChange={set('description')} /></div>
          <div className="third"><Input label="Full marks" type="number" min={0.01} max={1000} step="any" required value={v.max} onChange={set('max')} /></div>
          <div className="third"><Input label="Due" type="datetime-local" value={v.due} onChange={set('due')} hint={v.due ? undefined : 'Empty: no due date'} /></div>
          <div className="third"><Input label="Closes for late work" type="datetime-local" value={v.end} min={v.due || undefined} disabled={!v.due} onChange={set('end')} hint={rules && `Empty: ${many(rules.late_days, 'day')} after the due date. ${num(rules.late_penalty_percent)}% is cut per late day.`} /></div>
          {!(a?.published && answered) && <div><Check label={<><b>Students can see it</b><small>{publish ? 'They get a notification when you publish it.' : 'It stays a draft that only you and the college office see.'}</small></>} checked={publish} onChange={(e) => setPublish(e.target.checked)} /></div>}
        </div>
        <div className="actions left"><Button type="submit" kind="main" busy={save.isPending}>{publish && !a?.published ? 'Publish' : 'Save'}</Button>{a ? <LinkButton to={`/work/${a.id}`}>Cancel</LinkButton> : slot!.cancel && <Button onClick={slot!.cancel}>Cancel</Button>}</div>
      </form>
    </>
  )
}
