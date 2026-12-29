/** Students and teachers have the same page: a table. A click opens the full page of a student, or a panel for a teacher. */
import { useQuery, type UseQueryResult } from '@tanstack/react-query'
import { useEffect, useState, type ReactNode } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, query, request, saveBlob, type ApiError } from '../../lib/api'
import { keyOf, useGet, useSave } from '../../lib/data'
import { many, STUDY, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { CreatedStudentOut, CreatedTeacherOut, DeleteResult, DetailField, DetailGroup, ImportedUser, ImportResult, ProgramOut, SectionOut, StudentFullOut, StudentOut, TeacherOut, TemporaryPasswordOut, WaitingUser } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { excel } from '../../lib/xlsx'
import { FormDialog, numOrNull, orNull, type FieldSpec, type Values } from '../../ui/form'
import { Avatar, Button, Check, Dialog, Empty, Filter, IconButton, Load, Note, PageHead, SearchBox, Tag, useSettled } from '../../ui/kit'
import { ImportDialog, PasswordDialog, saveAccounts, type Account } from './common'

export type Kind = 'students' | 'teachers'
type PersonOut = StudentOut | TeacherOut
const PAGE = 50
const ONE = { students: 'student', teachers: 'teacher' }

const isStudent = (p: PersonOut): p is StudentOut => 'student_no' in p
function accountTag(p: PersonOut) {
  if (isStudent(p) && p.study_status === 'studying' && p.no_login) return <span className="soon">No login yet</span>
  if (isStudent(p) && p.study_status !== 'studying') return <span className={p.study_status === 'dropped_out' ? 'bad-text' : 'mute'}>{STUDY[p.study_status]}{p.study_status === 'passed_out' && !p.is_active && ', login off'}</span>
  if (!p.is_active) return <span className="bad-text">{isStudent(p) ? 'Login off' : 'Inactive'}</span>
  return p.must_change_password ? <span className="soon">Temporary password</span> : isStudent(p) ? 'Studying' : 'Active'
}
/** The last filter of the list. The first choice is what you see at the start. */
const SHOW = {
  students: { label: 'Status', name: 'show', options: [['studying', 'Studying'], ['dropped_out', 'Dropped out'], ['passed_out', 'Passed out'], ['on_break', 'Study break'], ['login_off', 'Login off'], ['all', 'All']] },
  teachers: { label: 'Accounts', name: 'accounts', options: [['active', 'Active'], ['inactive', 'Inactive'], ['all', 'All']] },
}
const NONE: Record<string, string> = { inactive: 'No inactive teachers. Every account is on.', dropped_out: 'Nobody has dropped out.', passed_out: 'Nobody has passed out yet.', on_break: 'Nobody is on a study break.', login_off: 'No student has the login off.' }

export function usePeople(kind: Kind, search: Record<string, string | number | boolean>) {
  const path = `/admin/${kind}${query(search)}`
  return useQuery<{ people: PersonOut[]; total: number }, ApiError>({
    queryKey: keyOf(path),
    queryFn: async ({ signal }) => {
      const r = await request(path, { signal })
      return { people: await r.json(), total: Number(r.headers.get('X-Total-Count')) }
    },
    placeholderData: (old) => old,
  })
}

interface Props {
  kind: Kind
  bulk?: (ids: number[], clear: () => void) => ReactNode
  panel?: (p: PersonOut, tools: ReactNode) => ReactNode // without it, a click opens the person's own page
}

export function PeoplePage({ kind, bulk, panel }: Props) {
  const [params, setParams] = useSearchParams()
  const go = useNavigate()
  const [find, setFind] = useState(params.get('find') ?? '')
  const [program, setProgram] = useState(params.get('program') ?? '')
  const [section, setSection] = useState(params.get('section') ?? '')
  const last = SHOW[kind]
  const usual = last.options[0]![0]!
  const [accounts, setAccounts] = useState(params.get(last.name) ?? usual)
  const [page, setPage] = useState(Number(params.get('page') ?? 0))
  const [picked, setPicked] = useState<number[]>([])
  const [adding, setAdding] = useState(false)
  const [importing, setImporting] = useState(false)
  const [passwords, setPasswords] = useState(false)
  const [account, setAccount] = useState<Account | null>(null)
  const programs = useGet<ProgramOut[]>('/admin/programs').data ?? []
  const sections = useGet<SectionOut[]>(kind === 'students' && program ? `/admin/programs/${program}/sections` : null).data ?? []
  const search = useSettled(find.trim())
  const people = usePeople(kind, { search, program_id: program, section_id: section, [last.name]: accounts, limit: PAGE, offset: page * PAGE })
  const open = params.get('open')
  // the list as it is now stands in the address, so that the way back from a person leads to the same list
  const listNow = query({ find: search, program, section, [last.name]: accounts === usual ? '' : accounts, page: page || '' })
  const address = (id: string | null) => query({ ...Object.fromEntries(new URLSearchParams(listNow)), open: id ?? '' })
  const wanted = address(open)
  const isNow = params.toString() === new URLSearchParams(wanted).toString()
  useEffect(() => {
    if (!isNow) setParams(new URLSearchParams(wanted), { replace: true })
  }, [wanted, isNow, setParams])
  const show = (id: number | null) =>
    panel ? setParams(new URLSearchParams(address(id ? String(id) : null)), { replace: true }) : id && go(`/${kind}/${id}`, { state: { list: listNow } })
  const filter = (set: (v: string) => void) => (v: string) => { set(v); setPage(0); setPicked([]) }
  const Title = kind === 'students' ? 'Students' : 'Teachers'
  const list = people.data?.people ?? []
  const total = people.data?.total ?? 0
  const pageIds = list.map((p) => p.id)

  return (
    <div className={open ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead title={Title}>
          <Button icon="lock" onClick={() => setPasswords(true)}>Passwords</Button>
          <Button icon="up" onClick={() => setImporting(true)}>Import Excel</Button>
          <Button kind="main" icon="plus" onClick={() => setAdding(true)}>Add {ONE[kind]}</Button>
        </PageHead>
        <div className="filters">
          <SearchBox value={find} onChange={filter(setFind)} placeholder="Name or ID" />
          <Filter label="Program" value={program} onChange={(e) => { setSection(''); filter(setProgram)(e.target.value) }}>
            <option value="">All</option>{programs.map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
          </Filter>
          {kind === 'students' && program && (
            <Filter label="Section" value={section} onChange={(e) => filter(setSection)(e.target.value)}>
              <option value="">All</option>{sections.map((s) => <option key={s.id} value={s.id}>{s.name}{s.batch_year ? ` (${s.batch_year})` : ''}</option>)}
            </Filter>
          )}
          <Filter label={last.label} value={accounts} onChange={(e) => filter(setAccounts)(e.target.value)}>{last.options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}</Filter>
          <span className="mute total">{people.data && many(total, ONE[kind])}</span>
        </div>
        {bulk && picked.length > 0 && <div className="bulk"><b>{picked.length} selected</b><span>{bulk(picked, () => setPicked([]))}<Button small kind="quiet" onClick={() => setPicked([])}>Clear</Button></span></div>}
        <Load q={people as UseQueryResult<{ people: PersonOut[]; total: number }, ApiError>} lines={8}>
          {() => list.length === 0 ? <Empty>{find || program ? `No ${ONE[kind]} matches.` : NONE[accounts] ?? `No ${kind} yet. Add one, or import them all from Excel.`}</Empty> : (
            <div className="scroll">
              <table className="table pick">
                <thead>
                  <tr>
                    {bulk && <th className="tick"><input type="checkbox" aria-label="Select everyone on this page" checked={pageIds.every((i) => picked.includes(i))} onChange={(e) => setPicked(e.target.checked ? [...new Set([...picked, ...pageIds])] : picked.filter((i) => !pageIds.includes(i)))} /></th>}
                    <th>{kind === 'students' ? 'Student' : 'Teacher'}</th><th>ID</th>
                    {kind === 'students' ? <><th>Section</th><th className="wide-only">Batch</th></> : <><th>Program</th><th className="wide-only">Position</th></>}
                    <th>{kind === 'students' ? 'Status' : 'Account'}</th>
                  </tr>
                </thead>
                <tbody>
                  {list.map((p) => (
                    <tr key={p.id} className={String(p.id) === open || picked.includes(p.id) ? 'on' : ''} onClick={() => show(p.id)}>
                      {bulk && <td className="tick" onClick={(e) => e.stopPropagation()}><input type="checkbox" aria-label={`Select ${p.full_name}`} checked={picked.includes(p.id)} onChange={(e) => setPicked(e.target.checked ? [...picked, p.id] : picked.filter((i) => i !== p.id))} /></td>}
                      <td><button type="button" className="name">{p.full_name}</button></td>
                      <td className="mute">{p.login_id}</td>
                      {isStudent(p)
                        ? <><td>{p.program.code}{p.section && `-${p.section.name}`}</td><td className="wide-only">{p.batch_year ?? '–'}</td></>
                        : <><td>{p.program?.code ?? '–'}</td><td className="wide-only">{p.designation ?? '–'}</td></>}
                      <td>{accountTag(p)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Load>
        {total > PAGE && (
          <div className="pages">
            <Button small icon="left" disabled={page === 0} onClick={() => setPage(page - 1)}>Before</Button>
            <span className="mute">{page * PAGE + 1} to {Math.min(total, (page + 1) * PAGE)} of {total}</span>
            <Button small disabled={(page + 1) * PAGE >= total} onClick={() => setPage(page + 1)}>Next</Button>
          </div>
        )}
      </div>
      {open && panel && <Panel key={open} kind={kind} id={Number(open)} programs={programs} onClose={() => show(null)} onAccount={setAccount} render={panel} />}

      {adding && (
        <PersonForm kind={kind} person={null} programs={programs} program={program} section={section} onClose={() => setAdding(false)}
          onSaved={(r) => {
            const p = 'student' in r ? r.student : r.teacher
            setAccount({ name: p.full_name, login: p.login_id, password: r.temporary_password, until: r.temporary_password_expires_at })
            if (panel) show(p.id)
          }} />
      )}
      {account && <PasswordDialog account={account} onClose={() => setAccount(null)} />}
      {passwords && <PasswordsDialog kind={kind} program={program} section={section} onClose={() => setPasswords(false)} />}
      {importing && <ImportPeople kind={kind} onClose={() => setImporting(false)} />}
    </div>
  )
}

// ---------- one person ----------
/** What the admin can do with an account. Each one asks first when it can't be done back with one click. */
export function usePersonTools(kind: Kind, id: number, onAccount: (a: Account) => void, onDeleted: () => void) {
  const confirm = useConfirm()
  const again = [`/admin/${kind}`, '/students']
  const reset = useSave((_: PersonOut) => api<TemporaryPasswordOut>(`/admin/users/${id}/reset-password`, { method: 'POST' }), {
    again, then: (r, p) => onAccount({ name: p.full_name, login: p.login_id, password: r.temporary_password, until: r.temporary_password_expires_at }),
  })
  const clear = useSave((_: PersonOut) => api(`/admin/users/${id}/clear-email-step`, { method: 'POST' }), { again, done: (_, p) => `At the next login ${p.full_name} types an email address again` })
  const active = useSave((on: boolean) => api(`/admin/users/${id}/active`, { method: 'PATCH', json: { is_active: on } }), { again, done: (_, on) => `The ${kind === 'students' ? 'login' : 'account'} is ${on ? 'on' : 'off'}` })
  const photo = useSave(() => api(`/admin/users/${id}/photo`, { method: 'DELETE' }), { again, done: 'Photo removed' })
  const gone = useSave(() => api<DeleteResult>(`/admin/${kind}/${id}`, { method: 'DELETE' }), {
    again, done: (r) => (r.result === 'deleted' ? 'Deleted' : 'This person already has classes or records, so the account was turned off instead'), then: (r) => r.result === 'deleted' && onDeleted(),
  })
  return {
    busy: reset.isPending || clear.isPending || active.isPending || photo.isPending || gone.isPending,
    reset: async (p: PersonOut) => { if (await confirm({ title: 'Reset password?', text: `${p.full_name} is logged out everywhere and gets a new temporary password.`, yes: 'Reset' })) reset.mutate(p) },
    clear: async (p: PersonOut) => { if (await confirm({ title: `Clear the email step of ${p.full_name}?`, text: 'Only when they lost their email and their backup codes. They are logged out everywhere. At the next login they type a new email address, so be sure that it is really this person who asks.', yes: 'Clear it', danger: true })) clear.mutate(p) },
    turn: async (p: PersonOut, on: boolean) => { if (on || (await confirm({ title: `Turn off ${p.full_name}’s ${isStudent(p) ? 'login' : 'account'}?`, text: isStudent(p) ? 'For a short stop: they can’t log in, but they still study and stay on the attendance sheet. You can turn it on again.' : 'They can’t log in any more. All records stay, and you can turn it on again.', yes: 'Turn off', danger: true }))) active.mutate(on) },
    removePhoto: async () => { if (await confirm({ title: 'Remove the photo?', text: 'For example when it is not a picture of this person.', yes: 'Remove', danger: true })) photo.mutate() },
    remove: async (p: PersonOut) => { if (await confirm({ title: `Delete ${p.full_name}?`, text: `${isStudent(p) ? 'Only a student without any record can be deleted. If this student left the college, mark them as dropped out instead.' : 'Someone who already has classes or records is not deleted: their account is only turned off.'} You can bring a deleted person back on the page Change history, with a new password.`, yes: 'Delete', danger: true })) gone.mutate() },
  }
}

function Panel({ kind, id, programs, onClose, onAccount, render }: { kind: Kind; id: number; programs: ProgramOut[]; onClose: () => void; onAccount: (a: Account) => void; render: NonNullable<Props['panel']> }) {
  const q = useGet<PersonOut>(`/admin/${kind}/${id}`)
  const [edit, setEdit] = useState(false)
  const me = useMe()
  const { reset, clear, turn, removePhoto, remove, busy } = usePersonTools(kind, id, onAccount, onClose)
  const tools = (p: PersonOut) => (
    <div className="panel-tools">
      <Button disabled={busy} onClick={() => reset(p)}>Reset password</Button>
      {'email_step' in p && p.email_step && p.id !== me.id && <Button disabled={busy} onClick={() => clear(p)}>Clear the email step</Button>}
      <Button onClick={() => setEdit(true)}>Edit details</Button>
      {p.photo_id && <Button kind="quiet" disabled={busy} onClick={removePhoto}>Remove photo</Button>}
      <Button kind={p.is_active ? 'quiet' : 'main'} disabled={busy} onClick={() => turn(p, !p.is_active)}>{p.is_active ? 'Turn account off' : 'Turn account on'}</Button>
      <Button kind="quiet" className="bad-text" disabled={busy} onClick={() => remove(p)}>Delete</Button>
    </div>
  )
  return (
    <aside className="panel" aria-label="Details">
      <Load q={q}>
        {(p) => (
          <>
            <div className="panel-head">
              <Avatar person={p} size={64} />
              <div><h2>{p.full_name}</h2><p className="mute">{p.login_id}, {isStudent(p) ? `${p.program.code}${p.section ? ` section ${p.section.name}` : ''}` : (p.program?.code ?? 'all programs')}</p>{!p.is_active && <Tag kind="bad">Account is off</Tag>}</div>
              <IconButton icon="x" label="Close details" onClick={onClose} />
            </div>
            {render(p, tools(p))}
            {edit && <PersonForm kind={kind} person={p} programs={programs} onClose={() => setEdit(false)} />}
          </>
        )}
      </Load>
      {q.error && <Button onClick={onClose}>Close</Button>}
    </aside>
  )
}

// ---------- add and edit ----------
type Created = CreatedStudentOut | CreatedTeacherOut
interface FormProps { kind: Kind; person: PersonOut | null; programs: ProgramOut[]; program?: string; section?: string; onClose: () => void; onSaved?: (r: Created) => void }

/** A detail of a student as a box of the form. */
const TYPES = { text: 'text', phone: 'tel', email: 'email', date: 'date', year: 'number', choice: 'select' } as const
/** Nepal, or empty: then province and district come from the list. */
const inNepal = (country: unknown) => /^\s*(nepal|np)?\s*$/i.test(String(country ?? ''))
const choose = (names: string[], now: unknown, none: string): FieldSpec['options'] =>
  [['', none], ...names.map((o): [string, string] => [o, o]), ...(now && !names.includes(String(now)) ? [[String(now), `${now} (not in the list)`] as [string, string]] : [])]
export const box = (f: DetailField, v: Values): FieldSpec => ({
  name: f.key, label: f.label, type: TYPES[f.kind], value: f.value, maxLength: f.max, half: true,
  ...(f.kind === 'year' && { step: 1, min: 1900, max: 2200 }),
  ...(f.country?.endsWith('_country') && inNepal(v[f.country]) && (f.within
    ? { type: 'select', options: choose(f.districts[String(v[f.within])] ?? [], v[f.key], v[f.within] ? 'Not known' : 'Choose the province first') }
    : { type: 'select', options: choose(f.options, v[f.key], 'Not known'), clears: f.key.replace('_province', '_district') })),
  ...(f.key.endsWith('_country') && f.key !== 'mobile_country' && { hint: 'Empty means Nepal' }),
  ...(f.kind === 'choice' && { options: [['', 'Not known'], ...f.options.map((o) => [o, o] as [string, string])] }),
})

export function PersonForm(props: FormProps) {
  const { kind, person, onClose } = props
  const known = person && 'details' in person ? (person as StudentFullOut).details : null
  const empty = useGet<DetailGroup[]>(kind === 'students' && !known ? '/admin/student-details' : null)
  if (kind === 'teachers' || known) return <PersonBoxes {...props} details={known ?? []} />
  return empty.data ? <PersonBoxes {...props} details={empty.data} /> : <Dialog title="Add student" onClose={onClose}><Load q={empty}>{() => null}</Load></Dialog>
}

function PersonBoxes({ kind, person, programs, program, section, details, onClose, onSaved }: FormProps & { details: DetailGroup[] }) {
  const s = person && isStudent(person) ? person : null
  const t = person && !isStudent(person) ? person : null
  const student = kind === 'students'
  const [chosen, setChosen] = useState(String(person?.program?.id ?? program ?? ''))
  const { data: sections = [] } = useGet<SectionOut[]>(student && chosen ? `/admin/programs/${chosen}/sections` : null)
  const waits = !!s?.no_login // Enrollment makes the ID and the login first
  const locked = !!s?.section && chosen === String(s.program.id) // it changes only with a request (3.1)
  const usable = programs.filter((p) => p.is_active || p.id === person?.program?.id)
  const save = useSave((v: Values) => {
    const json = student
      ? { ...(!waits && { student_no: v.no }), full_name: v.name, program_id: Number(chosen), section_id: locked ? s!.section!.id : sections.some((x) => x.id === Number(v.section)) ? Number(v.section) : null, batch_year: numOrNull(v.batch), details: Object.fromEntries(details.flatMap((g) => g.fields).filter((f) => v[f.key] !== (f.value ?? '')).map((f) => [f.key, orNull(v[f.key])])) }
      : { employee_no: v.no, full_name: v.name, program_id: numOrNull(chosen), designation: orNull(v.position), email: orNull(v.email), phone: orNull(v.phone) }
    return api<Created>(person ? `/admin/${kind}/${person.id}` : `/admin/${kind}`, { method: person ? 'PUT' : 'POST', json })
  }, { again: [`/admin/${kind}`, '/students'], quiet: true, done: person ? 'Saved' : undefined })
  const fields: FieldSpec[] = [
    { name: 'no', label: student ? 'Student ID' : 'Staff ID', required: true, maxLength: 50, value: s?.student_no ?? t?.employee_no, half: true, disabled: waits, hint: waits ? 'Enrollment makes the ID and the login' : 'This is also the login ID' },
    { name: 'name', label: 'Full name', required: true, maxLength: 150, value: person?.full_name, half: true, hint: student && person ? 'Follows the first, middle and last name when you change those' : undefined },
    ...(student ? [
      { name: 'section', label: 'Section', type: 'select', value: s?.section?.id ?? section, half: true, disabled: locked, hint: locked ? 'Changes only with a request: More, Ask for a section change' : undefined, options: [['', chosen ? 'No section yet' : 'Choose the program first'], ...sections.filter((x) => x.is_active || x.id === s?.section?.id).map((x) => [x.id, `${x.name}${x.batch_year ? ` (${x.batch_year})` : ''}`])] },
      { name: 'batch', label: 'Batch year', type: 'number', value: s?.batch_year, half: true, step: 1, min: 1990, max: 2100 },
    ] as FieldSpec[] : [{ name: 'position', label: 'Position', value: t?.designation, maxLength: 100, half: true, hint: 'For example: Lecturer' } as FieldSpec]),
    ...(student ? [] : [ // a student's are in the group Contact
      { name: 'phone', label: 'Phone', type: 'tel', value: person?.phone, maxLength: 30, half: true },
      { name: 'email', label: 'Email', type: 'email', value: person?.email, half: true },
    ] as FieldSpec[]),
  ]
  return (
    <FormDialog title={person ? `Edit ${person.full_name}` : `Add ${ONE[kind]}`} save={person ? 'Save' : 'Add'} fields={fields} onClose={onClose}
      groups={(v) => details.map((g) => ({ title: g.title, fields: g.fields.map((f) => box(f, v)) }))}
      onSave={async (v) => { const r = await save.mutateAsync(v); onSaved?.(r) }}
      before={
        <div className="field">
          <label htmlFor="program">Program</label>
          <select id="program" required={student} value={chosen} onChange={(e) => setChosen(e.target.value)}>
            <option value="">{student ? 'Choose a program' : 'No single program'}</option>
            {usable.map((p) => <option key={p.id} value={p.id}>{p.code}, {p.name}</option>)}
          </select>
        </div>
      } />
  )
}

// ---------- import ----------
/** `at`: Enrollment has its own addresses for the same import. */
export function ImportPeople({ kind, at = `/admin/${kind}/import`, details: from = '/admin/student-details', missed, onClose }: { kind: Kind; at?: string; details?: string; missed?: string; onClose: () => void }) {
  const student = kind === 'students'
  const done = useSave(async () => {}, { again: [`/admin/${kind}`, '/student-logins'] })
  const details = useGet<DetailGroup[]>(student ? from : null)
  const emptyFile = () => {
    const columns = ['Student ID', 'Full name', 'Program', 'Section', 'Batch year', ...details.data!.flatMap((g) => g.fields.map((f) => f.column))]
    saveBlob(excel([columns], columns.map((c) => Math.max(14, c.length + 3)), 'Students'), 'students-empty.xlsx')
  }
  const accounts = (people: ImportedUser[]) => people.map((p) => ({ name: p.full_name, login: p.login_id, password: p.temporary_password ?? '', until: p.temporary_password_expires_at! }))
  return (
    <ImportDialog<ImportResult> title={`Import ${kind}`} path={at} onClose={onClose} onDone={() => done.mutate()}
      columns={student ? 'student_no, full_name, email, phone, program_code, section_name, batch_year' : 'employee_no, full_name, email, phone, program_code, designation'}
      example={student ? '115472, Asha Rai, , , BIT, N, 2026' : 'T001, Sita Sharma, , , BIT, Lecturer'}
      help={<p>One row per {ONE[kind]}, up to 1000 rows. The ID, name and program are needed, the rest can be empty. Names like “Roll No” or “Student Name” work too. If one row is wrong, nobody is added and you see every problem.</p>}
      more={student && <><p>Every other detail (address, emergency contacts, national ID …) can be a column too. A province and a district must be names of Nepal, like Bagmati and Kathmandu, unless the country is another one.</p><Button small icon="save" disabled={!details.data} onClick={emptyFile}>Empty Excel file with all columns</Button></>}
      preview={(r) => <><p><b>{many(r.created.length, ONE[kind])} will be added</b></p><People list={r.created} /></>}
      result={(r) => (
        <>
          <p><b>{many(r.created.length, ONE[kind])} added.</b></p>
          <Note kind="warn">Save the Excel file now: it has each person’s temporary password, and the passwords can’t be shown again. {missed ?? `If you miss it, “Passwords” on the ${kind} page makes new ones.`}</Note>
          <Button kind="main" icon="save" onClick={() => saveAccounts(accounts(r.created), kind)}>Save the Excel file</Button>
          <People list={r.created} />
        </>
      )} />
  )
}
export const People = ({ list }: { list: ImportedUser[] }) => (
  <div className="scroll short"><table className="table"><tbody>{list.map((p) => <tr key={p.login_id}><td>{p.full_name}</td><td className="mute">{p.login_id}</td>{p.temporary_password && <td><code>{p.temporary_password}</code></td>}</tr>)}</tbody></table></div>
)

// ---------- the password file was missed ----------
/** New temporary passwords, in one Excel file, for whoever has not chosen their own yet. */
function PasswordsDialog({ kind, program, section, onClose }: { kind: Kind; program: string; section: string; onClose: () => void }) {
  const q = useGet<WaitingUser[]>(`/admin/users/temporary-passwords${query({ role: ONE[kind], program_id: program, section_id: section })}`)
  const [off, setOff] = useState<number[]>([])
  const [made, setMade] = useState<Account[] | null>(null)
  const make = useSave((ids: number[]) => api<ImportedUser[]>('/admin/users/temporary-passwords', { json: { user_ids: ids } }), {
    again: [`/admin/${kind}`, '/admin/users'], then: (r) => {
      const list = r.map((p) => ({ name: p.full_name, login: p.login_id, password: p.temporary_password!, until: p.temporary_password_expires_at! }))
      setMade(list)
      saveAccounts(list, kind)
    },
  })
  if (made) {
    return (
      <Dialog title="Temporary passwords" onClose={onClose}>
        <p><b>{many(made.length, 'new password')} made, and the Excel file is downloaded.</b></p>
        <Note kind="warn">Check that you have the file before you close this. The passwords can’t be shown again, only made new.</Note>
        <div className="dialog-actions"><Button icon="save" onClick={() => saveAccounts(made, kind)}>Download again</Button><Button kind="main" onClick={onClose}>Done</Button></div>
      </Dialog>
    )
  }
  return (
    <Dialog title="Temporary passwords" onClose={onClose}>
      <Load q={q}>
        {(list) => {
          const ids = list.map((p) => p.id).filter((i) => !off.includes(i))
          if (!list.length) return <Empty>Every {ONE[kind]} {program ? 'here ' : ''}has already chosen their own password.</Empty>
          return (
            <>
              <p>These {kind} still have a temporary password. Old passwords can’t be read back, so this makes <b>new</b> ones and downloads them as an Excel file.</p>
              <Note kind="warn">The old temporary password of everyone you tick stops working. Untick people who already have theirs.</Note>
              <Check label={`Everyone (${list.length})`} checked={ids.length === list.length} onChange={(e) => setOff(e.target.checked ? [] : list.map((p) => p.id))} />
              <div className="scroll short"><table className="table"><tbody>
                {list.map((p) => (
                  <tr key={p.id}>
                    <td><Check label={p.full_name} checked={!off.includes(p.id)} onChange={(e) => setOff(e.target.checked ? off.filter((i) => i !== p.id) : [...off, p.id])} /></td>
                    <td className="mute">{p.login_id}</td><td className="mute">{p.temporary_password_expires_at && `until ${whenIn(p.temporary_password_expires_at)}`}</td>
                  </tr>
                ))}
              </tbody></table></div>
              <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button kind="main" icon="save" busy={make.isPending} disabled={!ids.length || ids.length > 1000} onClick={() => make.mutate(ids)}>Make new and download</Button></div>
            </>
          )
        }}
      </Load>
    </Dialog>
  )
}
