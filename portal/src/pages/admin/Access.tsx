/** People and access: everybody who works at the college, and what each of them may see and change. */
import { useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../lib/api'
import { pagesOf, SHORT } from '../../lib/access'
import { useGet, useSave } from '../../lib/data'
import { many } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { AccessIn, AccessOut, AnswersIn, NewPersonOut, PersonAccess, TemporaryPasswordOut } from '../../lib/types'
import { useUnsaved } from '../../lib/unsaved'
import { menuLabel } from '../../shell/menu'
import { useConfirm } from '../../ui/feedback'
import { FormDialog } from '../../ui/form'
import { Avatar, Button, Check, Empty, Filter, IconButton, Load, Note, PageHead, SearchBox, Tag } from '../../ui/kit'
import { PasswordDialog, type Account } from './common'

type Level = AccessIn['levels'][number]
type Right = NonNullable<AccessIn['rights']>[number]
type Tick = NonNullable<NonNullable<AccessIn['head']>['may']>[number]

const ABOUT: Record<Level, string> = {
  founder: 'Everything about people and access. To change classes and marks, add the level Admin too',
  management: 'One step below the founder. The founder ticks what this person may see and decide',
  admin: 'Programs, classes, teachers, students, attendance and marks',
  head: 'A teacher with access to one program. The founder ticks what this person may do there',
  numbers: 'Counts and charts. No names', records: 'Reads every student record. Changes nothing',
  inquiry: 'Writes who asks about the college, and calls them again', admission: 'Checks the documents, accepts or refuses',
  enrollment: 'Makes the student ID and the login. Does not choose the section', reception: 'Calls students who are absent without leave. No marks',
  hr: 'Employees, leave, times and salary',
}
/** These levels can be given already, but their own pages come with the next stages. */
const LATER = new Set<string>(['hr'])
const SEE: [Right, string][] = [['see_reports', 'Reports and charts'], ['see_students', 'Student records'], ['see_employees', 'Employees'], ['see_salaries', 'Salaries'], ['see_ratings', 'Teacher ratings, also who wrote them']]
const DECIDE: [Right, string][] = [['decide_leave', 'Leave, after HR checked it'], ['decide_section', 'Section change and study break'], ['decide_salaries', 'Salaries'], ['decide_access', 'Access and new logins']]
const TICKS: [Tick, string][] = [['see', 'See all classes and students'], ['correct', 'Correct marks and attendance'], ['teachers', 'Choose the teachers of classes'], ['move', 'Move classes and choose substitutes']]

const tagOf = (p: PersonAccess) => p.levels.map((x) => SHORT[x]).join(', ')

export default function AccessPage() {
  const [params, setParams] = useSearchParams()
  const [adding, setAdding] = useState(false)
  const [account, setAccount] = useState<Account | null>(null)
  const [dirty, setDirty] = useState(false)
  const confirm = useConfirm()
  const q = useGet<AccessOut>('/access')
  const add = useSave((v: { full_name: string; job_title: string }) => api<NewPersonOut>('/access/people', { json: v }), {
    again: ['/access'], quiet: true,
    then: (r) => {
      setAccount({ name: r.person.full_name, login: r.person.login_id, password: r.temporary_password, until: r.temporary_password_expires_at })
      setParams({ person: String(r.person.id) }, { replace: true })
    },
  })
  useUnsaved(dirty)
  const leaveOk = async () => !dirty || confirm({ title: 'Leave without saving?', text: 'The access you changed here is not saved yet.', yes: 'Leave' })
  const choose = async (id: number | null) => {
    if (!(await leaveOk())) return
    setDirty(false)
    setParams(id === null ? {} : { person: String(id) }, { replace: true })
  }
  return (
    <>
      <PageHead title="People and access" sub="Give each person only what they need. One person can have more than one level.">
        <Button kind="main" icon="plus" onClick={async () => { if (await leaveOk()) { setDirty(false); setAdding(true) } }}>Add person</Button>
      </PageHead>
      <Load q={q}>
        {(a) => {
          const chosen = a.people.find((p) => String(p.id) === params.get('person'))
          return (
            <div className={chosen ? 'access open' : 'access'}>
              <div className="access-list">
                <People people={a.people} chosen={chosen} onChoose={(p) => void choose(p.id)} />
                <Answers a={a} />
              </div>
              <section className="access-main" aria-label={chosen ? `Access of ${chosen.full_name}` : 'Access'}>
                {chosen ? <OnePerson key={`${chosen.id} ${JSON.stringify([chosen.levels, chosen.rights, chosen.head])}`} a={a} p={chosen} onDirty={setDirty} onAccount={setAccount} onBack={() => void choose(null)} />
                  : <Empty>Choose a person to see what they may do.</Empty>}
              </section>
            </div>
          )
        }}
      </Load>
      {adding && (
        <FormDialog title="Add a person" save="Make the login" onClose={() => setAdding(false)}
          intro="For everybody except teachers and students: the admin adds those. The system makes the login ID and a first password."
          fields={[{ name: 'full_name', label: 'Full name', required: true, maxLength: 150 }, { name: 'job_title', label: 'Position', required: true, maxLength: 100, hint: 'For example: Front office. A position alone gives no access' }]}
          onSave={(v) => add.mutateAsync({ full_name: String(v.full_name), job_title: String(v.job_title) })} />
      )}
      {account && <PasswordDialog account={account} onClose={() => setAccount(null)} />}
    </>
  )
}

function People({ people, chosen, onChoose }: { people: PersonAccess[]; chosen?: PersonAccess; onChoose: (p: PersonAccess) => void }) {
  const [find, setFind] = useState('')
  const [level, setLevel] = useState('')
  const plain = (p: PersonAccess) => p.role === 'teacher' && !p.levels.length
  const shown = people.filter((p) =>
    `${p.full_name} ${p.login_id} ${p.job_title ?? ''}`.toLowerCase().includes(find.trim().toLowerCase()) &&
    // teachers without a level are found by their name or with the filter: a college has many
    (level === 'off' ? !p.is_active : level === 'teachers' ? plain(p) : level === 'none' ? !p.levels.length && p.role !== 'teacher' : level ? p.levels.includes(level) : find.trim() || !plain(p) || p === chosen))
  return (
    <section className="block">
      <h2>People</h2>
      <div className="filters">
        <SearchBox value={find} onChange={setFind} placeholder="Name, ID or position" />
        <Filter label="Show" value={level} onChange={(e) => setLevel(e.target.value)}>
          <option value="">Office and heads</option><option value="none">No access yet</option><option value="teachers">Teachers only</option><option value="off">Inactive (login is off)</option>
          {Object.entries(SHORT).map(([k, n]) => <option key={k} value={k}>{n}</option>)}
        </Filter>
      </div>
      <ul className="roster">
        {shown.map((p) => (
          <li key={p.id}>
            <button type="button" className={p === chosen ? 'on' : ''} aria-current={p === chosen || undefined} onClick={() => onChoose(p)}>
              <Avatar person={p} size={40} />
              <span><b>{p.full_name}</b><small>{[p.role === 'teacher' && !p.job_title ? 'Teacher' : p.job_title, p.login_id].filter(Boolean).join(', ')}</small></span>
              {!p.is_active ? <Tag kind="grey">Login is off</Tag> : p.levels.length ? <span className="tag">{tagOf(p)}</span> : p.role === 'teacher' ? <Tag kind="grey">Teacher</Tag> : <Tag kind="warn">No access yet</Tag>}
            </button>
          </li>
        ))}
      </ul>
      {!shown.length && <p className="mute pad">Nobody found.</p>}
      {!level && !find.trim() && people.some(plain) && <p className="mute small-top">{many(people.filter(plain).length, 'teacher')} without another level: search the name, or choose “Teachers only”.</p>}
    </section>
  )
}

/** Who answers the requests (section change, study break, ...): both, or only management. */
function Answers({ a }: { a: AccessOut }) {
  const save = useSave((v: AnswersIn['answered_by']) => api('/access/answers', { method: 'PUT', json: { answered_by: v } }), { again: ['/access'], done: 'Saved' })
  const names = (r: Right) => a.people.filter((p) => p.is_active && p.levels.includes('management') && p.rights.includes(r)).map((p) => p.full_name).join(', ')
  const option = (v: AnswersIn['answered_by'], label: string) => (
    <label className="check"><input type="radio" name="answers" checked={a.answered_by === v} disabled={!a.can_choose_answers || save.isPending} onChange={() => save.mutate(v)} /><span>{label}</span></label>
  )
  return (
    <section className="block">
      <h2>Who answers the requests?</h2>
      <div role="radiogroup" aria-label="Who answers the requests?">
        {option('both', a.can_choose_answers ? 'You and management' : 'The founder and management')}
        {option('management', a.can_choose_answers ? 'Only management. You just look at records and charts' : 'Only management')}
      </div>
      <dl className="facts">{DECIDE.map(([r, label]) => <div key={r}><dt>{label}</dt><dd>{names(r) || <span className="mute">Nobody in management</span>}</dd></div>)}</dl>
      <p className="mute">Section changes and study breaks are answered on the page Approvals. The others come with a later stage.</p>
    </section>
  )
}

interface PersonProps { a: AccessOut; p: PersonAccess; onDirty: (on: boolean) => void; onAccount: (x: Account) => void; onBack: () => void }
function OnePerson({ a, p, onDirty, onAccount, onBack }: PersonProps) {
  const me = useMe()
  const confirm = useConfirm()
  const founder = me.levels.includes('founder')
  const [levels, setLevels] = useState(new Set(p.levels))
  const [rights, setRights] = useState(new Set(p.rights))
  const [program, setProgram] = useState(p.head?.program.id ?? null)
  const [ticks, setTicks] = useState(new Set(p.head?.may ?? ['see']))
  const [touched, setTouched] = useState(false)
  const [editing, setEditing] = useState(false)
  const locked = p.why_not_change !== null
  const again = ['/access', '/me']
  const toggle = (set: Set<string>, key: string, on: boolean) => { const n = new Set(set); if (on) n.add(key); else n.delete(key); return n }
  const touch = () => { setTouched(true); onDirty(true) }

  const save = useSave(
    () => api<PersonAccess>(`/access/people/${p.id}/levels`, {
      method: 'PUT',
      json: { levels: [...levels], rights: levels.has('management') ? [...rights] : [], head: levels.has('head') && program !== null ? { program_id: program, may: [...ticks] } : null },
    }),
    { again, done: `Access of ${p.full_name} saved`, then: () => { setTouched(false); onDirty(false) } },
  )
  const reset = useSave(() => api<TemporaryPasswordOut>(`/access/people/${p.id}/reset-password`, { method: 'POST' }), {
    again: ['/access'], then: (r) => onAccount({ name: p.full_name, login: p.login_id, password: r.temporary_password, until: r.temporary_password_expires_at }),
  })
  const clear = useSave(() => api(`/access/people/${p.id}/clear-email-step`, { method: 'POST' }), { again: ['/access'], done: `At the next login ${p.full_name} types an email address again` })
  const power = useSave((on: boolean) => api(`/access/people/${p.id}/active`, { method: 'PATCH', json: { is_active: on } }), { again: ['/access'], done: (_, on) => (on ? 'The login is on again' : 'The login is off') })

  const setLevel = (key: string, on: boolean) => {
    touch()
    setLevels(toggle(levels, key, on))
    // nobody agrees to their own work: the tick goes when the other level comes
    if (on && key === 'hr') setRights(toggle(rights, 'decide_salaries', false))
    if (on && key === 'admin') setRights(toggle(rights, 'decide_section', false))
  }
  const blocked: Partial<Record<Right, string>> = {
    ...(levels.has('hr') && { decide_salaries: 'Not with HR, because HR makes the list' }),
    ...(levels.has('admin') && { decide_section: 'Not with Admin, because the admin checks them first' }),
  }
  const setRight = (key: Right, on: boolean) => {
    touch()
    let next = toggle(rights, key, on)
    if (on && key === 'decide_salaries') next = toggle(next, 'see_salaries', true)
    if (!on && key === 'see_salaries') next = toggle(next, 'decide_salaries', false)
    setRights(next)
  }
  const setTick = (key: Tick, on: boolean) => { touch(); setTicks(on ? new Set([...ticks, 'see', key]) : key === 'see' ? new Set() : toggle(ticks, key, false)) }

  async function submit() {
    const takes = p.levels.filter((x) => !levels.has(x))
    if (p.id === me.id && takes.includes('founder') && !(await confirm({ title: 'Give up your own level Founder?', text: 'You can’t give it back to yourself. Another founder has to do that.', yes: 'Give it up', danger: true }))) return
    save.mutate()
  }
  const rightCheck = ([key, label]: [Right, string]) => (
    <Check key={key} checked={rights.has(key)} disabled={locked || !founder || !!blocked[key]} onChange={(e) => setRight(key, e.target.checked)}
      label={<>{label}{blocked[key] && <small>{blocked[key]}</small>}</>} />
  )
  const pages = pagesOf({ role: p.role, levels: [...levels], rights: [...rights] })
  const waits = [...levels].filter((x) => LATER.has(x))
  return (
    <>
      <section className="block">
        <div className="person-head">
          <Button small icon="left" className="access-back" onClick={onBack}>People</Button>
          <div><h2>{p.full_name}</h2><p className="mute">{[p.job_title ?? (p.role === 'teacher' ? 'Teacher' : null), p.login_id].filter(Boolean).join(', ')}</p></div>
          {p.role !== 'teacher' && (!locked || p.id === me.id) && <IconButton icon="edit" label="Edit name and position" onClick={() => setEditing(true)} />}
        </div>
        {locked && <Note>{p.why_not_change}.</Note>}
        <div className={levels.has('management') || levels.has('head') || pages.length > 1 ? 'access-form two' : 'access-form'}>
          <fieldset>
            <legend>Access levels</legend>
            {a.levels.map(({ key, name, why_not }) => {
              const why = why_not ?? (key === 'head' && p.role !== 'teacher' ? 'Only for a teacher' : null)
              return (
                <Check key={key} checked={levels.has(key)} disabled={locked || !!why} onChange={(e) => setLevel(key, e.target.checked)}
                  label={<><b>{name}</b><small>{ABOUT[key as Level]}</small>{why && !locked && <small className="why">{why}</small>}</>} />
              )
            })}
          </fieldset>
          <div>
            {levels.has('management') && (
              <>
                <fieldset><legend>May see</legend>{SEE.map(rightCheck)}</fieldset>
                <fieldset><legend>May decide</legend>{DECIDE.map(rightCheck)}</fieldset>
              </>
            )}
            {levels.has('head') && (
              <>
                <fieldset>
                  <legend>Head of which program?</legend>
                  {a.programs.map((x) => (
                    <label key={x.id} className="check"><input type="radio" name="program" checked={program === x.id} disabled={locked || !founder} onChange={() => { touch(); setProgram(x.id) }} /><span>{x.code}<small>{x.name}</small></span></label>
                  ))}
                </fieldset>
                <fieldset>
                  <legend>May do there</legend>
                  {TICKS.map(([key, label]) => <Check key={key} checked={ticks.has(key)} disabled={locked || !founder} onChange={(e) => setTick(key, e.target.checked)} label={<>{label}{key === 'move' && <small>Saved now, works when the timetable is built</small>}</>} />)}
                </fieldset>
              </>
            )}
            <h3>The menu this person sees</h3>
            <ul className="menu-preview">{pages.map((x) => <li key={x}>{menuLabel(x, levels.has('admin'))}</li>)}</ul>
            {waits.length > 0 && <p className="mute small-top">The pages for {waits.map((x) => SHORT[x]).join(', ')} come with the next stages.</p>}
          </div>
        </div>
        {!locked && (
          <div className="actions left save-access">
            <Button kind="main" busy={save.isPending} disabled={!touched || (levels.has('head') && program === null)} onClick={() => void submit()}>Save access</Button>
            <span className="mute">{levels.has('head') && program === null ? 'Choose the program first' : !p.email_step && ['founder', 'management', 'admin', 'hr'].some((x) => levels.has(x)) ? 'After saving this person logs in again, with a code by email' : touched ? 'Not saved yet' : 'Works at once'}</span>
          </div>
        )}
      </section>
      <section className="block">
        <h3>Login</h3>
        {p.why_not_login ? <p className="mute">{p.why_not_login}.</p> : (
          <div className="actions left">
            <Button small icon="lock" busy={reset.isPending} onClick={async () => { if (await confirm({ title: `Make a new password for ${p.full_name}?`, text: 'The old password stops working, and they are logged out everywhere.', yes: 'New password' })) reset.mutate() }}>New password</Button>
            {p.email_step && p.id !== me.id && <Button small busy={clear.isPending} onClick={async () => { if (await confirm({ title: `Clear the email step of ${p.full_name}?`, text: 'Only when they lost their email and their backup codes. They are logged out everywhere. At the next login they type a new email address, so be sure that it is really this person who asks.', yes: 'Clear it', danger: true })) clear.mutate() }}>Clear the email step</Button>}
            {p.is_active
              ? <Button small busy={power.isPending} onClick={async () => { if (await confirm({ title: `Turn off the login of ${p.full_name}?`, text: 'They can’t log in any more. Nothing is deleted, and you can turn it on again.', yes: 'Turn off', danger: true })) power.mutate(false) }}>Turn login off</Button>
              : <Button small busy={power.isPending} onClick={() => power.mutate(true)}>Turn login on</Button>}
          </div>
        )}
      </section>
      {editing && <EditPerson p={p} onClose={() => setEditing(false)} />}
    </>
  )
}

function EditPerson({ p, onClose }: { p: PersonAccess; onClose: () => void }): ReactNode {
  const save = useSave((v: { full_name: string; job_title: string }) => api(`/access/people/${p.id}`, { method: 'PUT', json: v }), { again: ['/access', '/me'], done: 'Saved', quiet: true })
  return (
    <FormDialog title="Name and position" onClose={onClose}
      fields={[{ name: 'full_name', label: 'Full name', required: true, maxLength: 150, value: p.full_name }, { name: 'job_title', label: 'Position', required: true, maxLength: 100, value: p.job_title }]}
      onSave={(v) => save.mutateAsync({ full_name: String(v.full_name), job_title: String(v.job_title) })} />
  )
}
