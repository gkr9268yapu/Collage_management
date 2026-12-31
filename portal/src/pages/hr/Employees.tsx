/** Employees: everybody who works at the college, teachers and others (Stage 16). HR adds and changes, the founder and management look. */
import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { isHr } from '../../lib/access'
import { query } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { fullDate, many } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { EmployeeChoices, EmployeeOut, EmployeesOut, ImportResult } from '../../lib/types'
import { Button, Dialog, Empty, Filter, Load, Note, PageHead, Person, SearchBox, TabButtons, Tag, useSettled } from '../../ui/kit'
import { ImportDialog, PasswordDialog, saveAccounts, type Account } from '../admin/common'
import { People } from '../admin/People'
import { Departments } from './Departments'
import { EmployeeForm } from './EmployeeForm'

const PAGE = 50
export const workTime = (part: boolean | null) => (part === null ? null : part ? 'Part time' : 'Full time')
export function StateTag({ e }: { e: Pick<EmployeeOut, 'state' | 'last_day' | 'is_active' | 'waits_for_login'> }) {
  if (e.state === 'left') return <Tag kind="grey">Left on {fullDate(e.last_day!)}</Tag>
  if (e.state === 'leaving') return <Tag kind="warn">Last day: {fullDate(e.last_day!)}</Tag>
  if (!e.is_active) return <Tag kind="bad">Login is off</Tag>
  return e.waits_for_login ? <Tag kind="grey">Not logged in yet</Tag> : <Tag kind="good">Working</Tag>
}

export default function EmployeesPage() {
  const hr = isHr(useMe())
  const go = useNavigate()
  const [params, setParams] = useSearchParams()
  const kind = params.get('kind') === 'other' ? 'other' : 'teacher'
  const at = (name: string) => params.get(name) ?? ''
  const show = at('show') || 'working', page = Number(at('page'))
  const [find, setFind] = useState(at('find'))
  const [adding, setAdding] = useState(false), [importing, setImporting] = useState(false), [departments, setDepartments] = useState(false)
  const [account, setAccount] = useState<Account | null>(null)
  const search = useSettled(find.trim())
  // the filters stand in the address, so that the way back from a person leads to the same list
  const set = (change: Record<string, string>) => setParams((old) => {
    for (const [k, v] of Object.entries({ page: '', ...change })) if (v) old.set(k, v); else old.delete(k)
    return old
  }, { replace: true })
  const choices = useGet<EmployeeChoices>('/employees/choices').data
  const q = useGet<EmployeesOut>(`/employees${query({ kind, search, department_id: at('department'), part_time: at('time') && String(at('time') === 'part'), show, limit: PAGE, offset: page * PAGE })}`, { keep: true })
  const filtered = !!(search || at('department') || at('time'))
  return (
    <>
      <PageHead title="Employees" sub={hr ? 'Everybody who works at the college' : 'Everybody who works at the college. HR adds and changes them.'}>
        {hr && <><Button onClick={() => setDepartments(true)}>Departments</Button><Button icon="up" onClick={() => setImporting(true)}>Import Excel</Button><Button kind="main" icon="plus" onClick={() => setAdding(true)}>Add an employee</Button></>}
      </PageHead>
      <TabButtons value={kind} onChange={(v) => set({ kind: v === 'other' ? v : '', department: '', time: '' })}
        items={[['teacher', <>Teachers {q.data && <span className="mute">{q.data.teachers}</span>}</>], ['other', <>Other employees {q.data && <span className="mute">{q.data.others}</span>}</>]]} />
      <div className="filters">
        <SearchBox value={find} onChange={(v) => { setFind(v); set({ find: v.trim() }) }} placeholder="Name or ID" />
        {!!choices?.departments.length && <Filter label="Department" value={at('department')} onChange={(e) => set({ department: e.target.value })}><option value="">All</option>{choices.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Filter>}
        <Filter label="Time" value={at('time')} onChange={(e) => set({ time: e.target.value })}><option value="">All</option><option value="full">Full time</option><option value="part">Part time</option></Filter>
        <Filter label="Show" value={show} onChange={(e) => set({ show: e.target.value === 'working' ? '' : e.target.value })}><option value="working">Working</option><option value="missing">Details missing</option><option value="left">Left</option><option value="all">All</option></Filter>
        <span className="mute total">{q.data && many(q.data.total, 'person', 'people')}</span>
      </div>
      {hr && !!q.data?.missing && show === 'working' && !filtered && <Note>{many(q.data.missing, 'person has', 'people have')} missing details. <button type="button" className="link" onClick={() => set({ show: 'missing' })}>Show them</button></Note>}
      <Load q={q} lines={8}>
        {(d) => d.employees.length === 0 ? <Empty>{filtered ? 'Nobody matches.' : show === 'left' ? 'Nobody has left.' : show === 'missing' ? 'No details are missing.' : kind === 'teacher' ? 'No teachers yet.' : 'No other employees yet.'}</Empty> : (
          <div className="scroll">
            <table className="table pick">
              <thead><tr><th>Name</th><th className="wide-only">Position</th><th className="wide-only">{kind === 'teacher' ? 'Program' : 'Department'}</th><th className="wide-only">Time</th><th>{show === 'missing' ? 'Missing' : 'State'}</th></tr></thead>
              <tbody>
                {d.employees.map((e) => (
                  <tr key={e.id} onClick={() => go(`/employees/${e.id}`, { state: { list: query(Object.fromEntries(params)) } })}>
                    <td><Person person={e} to={`/employees/${e.id}`} sub={e.login_id} /></td>
                    <td className="wide-only">{e.position ?? '–'}</td>
                    <td className="wide-only">{(kind === 'teacher' ? [e.program, e.department].filter(Boolean).join(', ') : e.department) || '–'}</td>
                    <td className="wide-only">{workTime(e.part_time) ?? '–'}</td>
                    <td>{show === 'missing' ? <Missing list={e.missing} /> : <StateTag e={e} />}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Load>
      {q.data && q.data.total > PAGE && (
        <div className="pages">
          <Button small icon="left" disabled={page === 0} onClick={() => set({ page: page > 1 ? String(page - 1) : '' })}>Before</Button>
          <span className="mute">{page * PAGE + 1} to {Math.min(q.data.total, (page + 1) * PAGE)} of {q.data.total}</span>
          <Button small disabled={(page + 1) * PAGE >= q.data.total} onClick={() => set({ page: String(page + 1) })}>Next</Button>
        </div>
      )}
      {adding && <EmployeeForm onClose={() => setAdding(false)} onAdded={(r) => { setAccount({ name: r.employee.full_name, login: r.employee.login_id, password: r.temporary_password, until: r.temporary_password_expires_at }); set({ kind: r.employee.kind === 'other' ? 'other' : '', show: '' }) }} />}
      {account && <PasswordDialog account={account} onClose={() => setAccount(null)} />}
      {importing && <ImportEmployees onClose={() => setImporting(false)} />}
      {departments && <Dialog title="Departments" onClose={() => setDepartments(false)}><Departments /></Dialog>}
    </>
  )
}

const Missing = ({ list }: { list: string[] }) => <span className="mute">{list.slice(0, 3).join(', ')}{list.length > 3 && ` and ${list.length - 3} more`}</span>

function ImportEmployees({ onClose }: { onClose: () => void }) {
  const done = useSave(async () => {}, { again: ['/employees', '/departments', '/admin/teachers'] })
  return (
    <ImportDialog<ImportResult> title="Import employees" path="/employees/import" onClose={onClose} onDone={() => done.mutate()}
      columns="full_name, kind, position, department, program_code, work_time, first_day" example="Sita Sharma, teacher, Lecturer, , BIT, full time, 2026-01-15"
      help={<p>One row per person, up to 1000 rows. The name and the kind (teacher or other) are needed, the rest can be empty. The system makes the login IDs. If one row is wrong, nobody is added and you see every problem.</p>}
      more={<p>Every detail (phone, email, address, gender, date_of_birth, national_id, pan, contact_name …) can be a column too. Do you have your own IDs? Add the column employee_no.</p>}
      preview={(r) => <><p><b>{many(r.created.length, 'person', 'people')} will be added</b></p><People list={r.created} /></>}
      result={(r) => (
        <>
          <p><b>{many(r.created.length, 'person', 'people')} added.</b></p>
          <Note kind="warn">Save the Excel file now: it has each person’s first password, and the passwords can’t be shown again.</Note>
          <Button kind="main" icon="save" onClick={() => saveAccounts(r.created.map((p) => ({ name: p.full_name, login: p.login_id, password: p.temporary_password ?? '', until: p.temporary_password_expires_at! })), 'employees')}>Save the Excel file</Button>
          <People list={r.created} />
        </>
      )} />
  )
}
