/** Logins: Enrollment makes the student ID and the first password for students who have a section (Stage 14). The founder only looks. */
import { useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { api, query } from '../../lib/api'
import { useGet, useOpened, useSave } from '../../lib/data'
import { dayMonth, isoDay, many, toDate, when, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { ImportedUser, LoginRow, StudentLoginsOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FormDialog } from '../../ui/form'
import { Button, Check, Dialog, Empty, Filter, IconButton, Load, Note, PageHead, SearchBox, TabButtons, Tag, useSettled } from '../../ui/kit'
import { saveAccounts, type Account } from '../admin/common'
import { ImportPeople, People } from '../admin/People'
import { PAGE, Pages, Phone, useChosen } from './common'

const again = ['/student-logins', '/new-students', '/admin/students', '/students', '/inquiries', '/applications', '/changes', '/reports']
const accountsOf = (people: ImportedUser[]): Account[] => people.map((p) => ({ name: p.full_name, login: p.login_id, password: p.temporary_password!, until: p.temporary_password_expires_at! }))
const section = (s: LoginRow) => `${s.program}${s.section ? `-${s.section}` : ''}`

/** 115472 -> 115473, BIT-09 -> BIT-10 */
const after = (id: string) => id.replace(/\d+$/, (n) => String(BigInt(n) + 1n).padStart(n.length, '0'))
/** The next free number for everybody who is ticked and has no ID, in the order of the list. A typed ID is left out. */
export function suggested(ticked: LoginRow[], next: string | null, typed: Record<number, string>): Record<number, string> {
  const used = new Set(Object.values(typed)), out: Record<number, string> = {}
  let id = next
  for (const s of ticked) {
    if (s.student_no || typed[s.id] !== undefined || !id) continue
    while (used.has(id)) id = after(id)
    out[s.id] = id
    id = after(id)
  }
  return out
}

export default function LoginsPage() {
  const works = useMe().levels.includes('enrollment')
  const { get, page, choose } = useChosen()
  const [find, setFind] = useState('')
  const [importing, setImporting] = useState(false)
  const [made, setMade] = useState<Account[] | null>(null)
  const show = get('show') === 'done' ? 'done' : 'waiting', program = get('program')
  const words = useSettled(find.trim())
  const path = `/student-logins${query({ show, search: words, program_id: program, limit: PAGE, offset: page * PAGE })}`
  const q = useGet<StudentLoginsOut>(path, { keep: true })
  useOpened('logins')
  return (
    <>
      <PageHead title="Logins" sub={works ? 'Make the student ID and the first password for students who have a section.' : 'The IDs and logins of the students. You can only look here.'}>
        {works && <Button icon="up" onClick={() => setImporting(true)}>Import old students</Button>}
      </PageHead>
      <Load q={q} lines={8}>
        {(d) => (
          <>
            <TabButtons value={show} onChange={(v) => choose({ show: v === 'done' ? v : null, page: null })} items={[['waiting', `Login waiting (${d.waiting})`], ['done', `Has a login (${d.done})`]]} />
            <div className="filters">
              <SearchBox value={find} onChange={(v) => { setFind(v); choose({ page: null }) }} placeholder="Name or ID" />
              <Filter label="Program" value={program} onChange={(e) => choose({ program: e.target.value, page: null })}>
                <option value="">All programs</option>{d.programs.map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
              </Filter>
              <span className="mute total">{many(d.total, 'student')}</span>
            </div>
            {q.isPlaceholderData && d.students.some((s) => (show === 'done') !== !!s.made_at) ? null
              : d.students.length === 0 ? <Empty>{words || program ? 'Nobody matches.' : show === 'done' ? 'No student has a login yet.' : 'Nobody waits for a login. When the admin chooses a section, the student comes here.'}</Empty>
              : show === 'done' ? <Done list={d.students} works={works} onMade={setMade} /> : <Waiting d={d} works={works} onMade={setMade} />}
            <Pages page={page} total={d.total} onPage={(n) => choose({ page: n || null })} />
          </>
        )}
      </Load>
      {made && <MadeDialog accounts={made} onClose={() => setMade(null)} />}
      {importing && <ImportPeople kind="students" at="/student-logins/import" details="/student-logins/details" missed="If you miss it, make a new first password for each of them under “Has a login”." onClose={() => setImporting(false)} />}
    </>
  )
}

const Name = ({ s }: { s: LoginRow }) => <><b>{s.full_name}</b>{s.came_back && <> <Tag kind="warn">Came back</Tag></>}<small><Phone n={s.phone} /></small></>

function Waiting({ d, works, onMade }: { d: StudentLoginsOut; works: boolean; onMade: (a: Account[]) => void }) {
  const confirm = useConfirm()
  const [ticked, setTicked] = useState<number[]>([])
  const [typed, setTyped] = useState<Record<number, string>>({})
  const list = d.students, picked = list.filter((s) => ticked.includes(s.id))
  const mine = Object.fromEntries(Object.entries(typed).filter(([id]) => ticked.includes(Number(id))))
  const next = suggested(picked, d.next_no, mine)
  const idOf = (s: LoginRow) => mine[s.id] ?? next[s.id] ?? ''
  const office = useSave((s: LoginRow) => api(`/student-logins/${s.id}/accounts`, { method: 'PUT', json: { confirmed: !s.accounts_at } }), { again })
  const make = useSave(() => api<ImportedUser[]>('/student-logins', { json: { students: picked.map((s) => ({ id: s.id, student_no: s.student_no ? null : idOf(s).trim() })) } }), {
    again, then: (r) => { setTicked([]); setTyped({}); onMade(accountsOf(r)) },
  })
  const ask = async () => {
    const open = picked.filter((s) => !s.accounts_at)
    const last = isoDay(new Date(Date.now() + d.password_days * 86_400_000)), late = picked.filter((s) => s.classes_start && s.classes_start > last)
    const names = (x: LoginRow[]) => x.slice(0, 5).map((s) => s.full_name).join(', ') + (x.length > 5 ? ` and ${x.length - 5} more` : '')
    const text: ReactNode = (
      <>
        {open.length > 0 && <Note kind="warn">The accounts office has not confirmed: {names(open)}.</Note>}
        {late.length > 0 && <Note kind="warn">The first password works only {many(d.password_days, 'day')}, and the classes start later: {names(late)}. You can wait, or make a new password then.</Note>}
        <p>The first passwords are shown only once. Save or print them in the next window.</p>
      </>
    )
    if (await confirm({ title: `Make ${many(picked.length, 'login')}?`, text, yes: open.length || late.length ? 'Make them anyway' : 'Make them' })) make.mutate()
  }
  const wrong = picked.some((s) => !s.student_no && !idOf(s).trim())
  return (
    <form onSubmit={(e) => { e.preventDefault(); void ask() }}>
      {works && (
        <div className="bulk"><b>{picked.length ? `${picked.length} ticked` : 'Tick the students'}</b>
          <span>{picked.length > 0 && <Button small kind="quiet" onClick={() => setTicked([])}>Clear</Button>}<Button type="submit" small kind="main" icon="key" busy={make.isPending} disabled={!picked.length || wrong}>Make {picked.length > 1 ? `${picked.length} logins` : 'the login'}</Button></span>
        </div>
      )}
      <div className="scroll">
        <table className="table logins">
          <thead><tr>
            {works && <th className="tick"><input type="checkbox" aria-label="Tick everybody" checked={picked.length === list.length} onChange={(e) => setTicked(e.target.checked ? list.map((s) => s.id) : [])} /></th>}
            <th>Student</th><th>Section</th><th>Classes start</th><th>Accounts office</th><th>Student ID</th>
          </tr></thead>
          <tbody>
            {list.map((s) => {
              const on = ticked.includes(s.id)
              return (
                <tr key={s.id} className={on ? 'on' : ''}>
                  {works && <td className="tick"><input type="checkbox" aria-label={`Tick ${s.full_name}`} checked={on} onChange={() => setTicked(on ? ticked.filter((x) => x !== s.id) : [...ticked, s.id])} /></td>}
                  <td><Name s={s} /></td><td>{section(s)}</td><td>{s.classes_start ? dayMonth(s.classes_start) : <span className="mute">No classes yet</span>}</td>
                  <td>{works
                    ? <Check checked={!!s.accounts_at} disabled={office.isPending} onChange={() => office.mutate(s)} label={<>Confirmed{s.accounts_at && <small>{s.accounts_by}, {whenIn(s.accounts_at)}</small>}</>} />
                    : s.accounts_at ? <>Confirmed<small>{s.accounts_by}, {whenIn(s.accounts_at)}</small></> : <span className="mute">Not yet</span>}</td>
                  <td>{s.student_no ? <>{s.student_no}<small>Keeps the ID</small></>
                    : on ? <input className="cell id-cell" required maxLength={50} aria-label={`ID of ${s.full_name}`} value={idOf(s)} onChange={(e) => setTyped({ ...typed, [s.id]: e.target.value })} />
                    : <span className="mute">No ID yet</span>}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </form>
  )
}

function Done({ list, works, onMade }: { list: LoginRow[]; works: boolean; onMade: (a: Account[]) => void }) {
  const confirm = useConfirm()
  const [edit, setEdit] = useState<LoginRow | null>(null)
  const password = useSave((s: LoginRow) => api<ImportedUser>(`/student-logins/${s.id}/password`, { method: 'POST' }), { again, then: (r) => onMade(accountsOf([r])) })
  const close = useSave((s: LoginRow) => api(`/student-logins/${s.id}/close`, { method: 'POST' }), { again, done: (_, s) => `${s.full_name} is under Login waiting again` })
  const change = useSave((student_no: unknown) => api(`/student-logins/${edit!.id}/student-no`, { method: 'PUT', json: { student_no } }), { again, quiet: true, done: 'Saved' })
  const askPassword = async (s: LoginRow) => { if (await confirm({ title: `New first password for ${s.full_name}?`, text: 'The password they got before stops working.', yes: 'Make a new one' })) password.mutate(s) }
  const askClose = async (s: LoginRow) => { if (await confirm({ title: `Close the login of ${s.full_name}?`, text: 'Use this when it was made too early. The student keeps the ID and the classes, and waits for the login again.', yes: 'Close the login' })) close.mutate(s) }
  const busy = password.isPending || close.isPending
  const state = (s: LoginRow) => {
    if (s.logged_in) return <Tag kind="good">Logged in</Tag>
    if (!s.password_until) return <Tag kind="grey">Not logged in yet</Tag>
    return toDate(s.password_until) < new Date() ? <><Tag kind="warn">Password is over</Tag><small>It worked until {whenIn(s.password_until)}</small></> : <><Tag kind="grey">Not logged in yet</Tag><small>Password works until {whenIn(s.password_until)}</small></>
  }
  return (
    <>
      <div className="scroll">
        <table className="table logins">
          <thead><tr><th>Student</th><th>ID</th><th>Section</th><th>Login made</th><th>State</th>{works && <th />}</tr></thead>
          <tbody>
            {list.map((s) => (
              <tr key={s.id}>
                <td><Name s={s} /></td><td>{s.student_no}</td><td>{section(s)}</td>
                <td>{s.made_at ? <>{when(s.made_at)}<small>{s.made_by}</small></> : <span className="mute">Added by the office</span>}</td><td>{state(s)}</td>
                {works && <td className="end nowrap">{!s.logged_in && (
                  <><Button small disabled={busy} onClick={() => askPassword(s)}>New password</Button><IconButton icon="edit" label={`Correct the ID of ${s.full_name}`} disabled={busy} onClick={() => setEdit(s)} /><IconButton icon="lock" label={`Close the login of ${s.full_name}`} disabled={busy} onClick={() => askClose(s)} /></>
                )}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {edit && <FormDialog title={`Correct the ID of ${edit.full_name}`} onClose={() => setEdit(null)} intro="Possible until the first login. The first password stays the same, so tell the student only the new ID."
        fields={[{ name: 'no', label: 'Student ID', value: edit.student_no, required: true, maxLength: 50 }]} onSave={(v) => change.mutateAsync(v.no)} />}
    </>
  )
}

/** The first passwords: only now. Excel, or paper slips to cut and hand out. */
function MadeDialog({ accounts, onClose }: { accounts: Account[]; onClose: () => void }) {
  const confirm = useConfirm()
  const [saved, setSaved] = useState(false)
  const [printing, setPrinting] = useState(false)
  useEffect(() => {
    if (!printing) return
    document.body.classList.add('printing') // only the slips go on the paper
    window.print()
    document.body.classList.remove('printing')
    setPrinting(false)
    setSaved(true)
  }, [printing])
  const close = async () => {
    if (saved || await confirm({ title: 'Close without saving?', text: 'The passwords can’t be shown again. You would have to make new ones.', yes: 'Close' })) onClose()
  }
  const people: ImportedUser[] = accounts.map((a) => ({ id: null, login_id: a.login, full_name: a.name, temporary_password: a.password, temporary_password_expires_at: a.until }))
  return (
    <Dialog title={accounts.length === 1 ? 'The login is ready' : `${accounts.length} logins are ready`} onClose={close}>
      <Note kind="warn">Save or print this now. The passwords are shown only once, and work until {whenIn(accounts[0]!.until)}.</Note>
      <People list={people} />
      <div className="dialog-actions">
        <Button icon="doc" onClick={() => setPrinting(true)}>Print</Button>
        <Button icon="save" onClick={() => { saveAccounts(accounts, 'students'); setSaved(true) }}>Download Excel</Button>
        <Button kind="main" onClick={close}>Done</Button>
      </div>
      {createPortal(
        <div className="slips" aria-hidden="true">{accounts.map((a) => (
          <section key={a.login}><h2>{a.name}</h2><p>Login ID: <b>{a.login}</b></p><p>First password: <b>{a.password}</b></p><p>Log in before {whenIn(a.until)}. Then you choose your own password.</p></section>
        ))}</div>, document.body)}
    </Dialog>
  )
}
