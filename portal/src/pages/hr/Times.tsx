/** The page Today: who is here, who is late and who is on leave (Stage 17). For HR; the founder and management look. */
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useState } from 'react'
import { seesEmployees } from '../../lib/access'
import { useGet } from '../../lib/data'
import { hm, longDay, many } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { TodayOut, TodayPerson } from '../../lib/types'
import { Empty, Filter, Load, Note, PageHead, Person, SearchBox, TabButtons, Tag } from '../../ui/kit'
import { at, lateText } from '../shared/times'

type State = TodayPerson['state']
const TABS: [string, string, State[]][] = [
  ['all', 'All', ['here', 'left', 'late', 'not_yet', 'leave', 'free']], ['here', 'Here', ['here']], ['late', 'Late, not here', ['late']], ['not_yet', 'Comes later', ['not_yet']], ['leave', 'On leave', ['leave']], ['left', 'Has left', ['left']],
]
const HALF = { day: 'On leave', first: 'First half on leave', second: 'Second half on leave' }

export default function TodayPage() {
  const [params, setParams] = useSearchParams()
  const [find, setFind] = useState('')
  const go = useNavigate()
  const opens = seesEmployees(useMe()) // management with only the tick "Leave" may not open the page of an employee
  const q = useGet<TodayOut>('/times/today', { every: 30_000 })
  const show = TABS.find(([k]) => k === params.get('show')) ?? TABS[0]!
  const kind = params.get('kind') ?? '', department = params.get('department') ?? ''
  const set = (change: Record<string, string>) => setParams((old) => { for (const [k, v] of Object.entries(change)) if (v) old.set(k, v); else old.delete(k); return old }, { replace: true })
  return (
    <>
      <PageHead title="Today" sub={q.data ? `${longDay(q.data.day)}, ${at(q.data.now)}` : 'Who is here'} />
      <Load q={q} lines={8}>
        {(d) => {
          const words = find.trim().toLowerCase()
          const some = d.people.filter((p) => (!kind || p.kind === kind) && (!department || String(p.department_id) === department) && `${p.employee.full_name} ${p.employee.login_id} ${p.position ?? ''}`.toLowerCase().includes(words))
          const list = some.filter((p) => show[2].includes(p.state))
          const departments = [...new Map(d.people.filter((p) => p.department_id).map((p) => [p.department_id!, p.department!]))].sort((a, b) => a[1].localeCompare(b[1]))
          return (
            <>
              {!d.since && <Note>Nobody has scanned yet. HR makes a screen for the door on the page QR screen, and the employees scan it with the app.</Note>}
              <TabButtons value={show[0]} onChange={(v) => set({ show: v === 'all' ? '' : v })} items={TABS.map(([k, name, states]) => [k, <>{name} <span className="mute">{some.filter((p) => states.includes(p.state)).length}</span></>])} />
              <div className="filters">
                <SearchBox value={find} onChange={setFind} placeholder="Name, ID or position" />
                <Filter label="Kind" value={kind} onChange={(e) => set({ kind: e.target.value })}><option value="">All</option><option value="teacher">Teachers</option><option value="other">Other employees</option></Filter>
                {departments.length > 0 && <Filter label="Department" value={department} onChange={(e) => set({ department: e.target.value })}><option value="">All</option>{departments.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</Filter>}
                <span className="mute total">{many(list.length, 'person', 'people')}</span>
              </div>
              {list.length === 0 ? <Empty>Nobody in this list.</Empty> : (
                <div className="scroll">
                  <table className={opens ? 'table pick here-now' : 'table here-now'}>
                    <thead><tr><th>Name</th><th className="wide-only">Department</th><th className="wide-only">Should be here</th><th>Arrived</th><th>Left</th><th>State</th></tr></thead>
                    <tbody>
                      {list.map((p) => (
                        <tr key={p.employee.id} className={p.arrived ? undefined : 'away'} onClick={opens ? () => go(`/employees/${p.employee.id}?tab=times`) : undefined}>
                          <td><Person person={p.employee} to={opens ? `/employees/${p.employee.id}?tab=times` : undefined} sub={p.position ?? p.employee.login_id} /></td>
                          <td className="wide-only">{p.department ?? '–'}</td><td className="wide-only">{hm(p.starts) || '–'}</td><td>{at(p.arrived)}</td><td>{at(p.left)}</td><td><StateTags p={p} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )
        }}
      </Load>
    </>
  )
}

function StateTags({ p }: { p: TodayPerson }) {
  const here = p.arrived !== null
  return (
    <span className="tags">
      {here ? (p.late !== null ? <Tag kind="warn">{lateText(p.late)}</Tag> : <Tag kind="good">{p.state === 'left' ? 'Was here' : 'Here'}</Tag>)
        : p.state === 'late' ? <Tag kind="bad">Not here yet</Tag> : p.state === 'leave' ? <Tag>On leave</Tag> : p.state === 'free' ? <Tag kind="grey">Free today</Tag> : <Tag kind="grey">Comes later</Tag>}
      {p.leave && p.state !== 'leave' && <Tag>{HALF[p.leave]}</Tag>}
      {p.other_phone && <Tag kind="warn">Other phone</Tag>}
    </span>
  )
}
