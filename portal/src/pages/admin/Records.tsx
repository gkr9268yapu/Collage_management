/** Student records, only to look (Stage 13): Level 2, the founder, management with this tick, and the admin when a number
 * in Reports brings them here. All filters stand in the address, so the way back from a student leads to the same list. */
import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { query, request, type ApiError } from '../../lib/api'
import { keyOf, useGet } from '../../lib/data'
import { many, STUDY } from '../../lib/format'
import type { RecordChoices, RecordRow } from '../../lib/types'
import { Icon } from '../../ui/icons'
import { Back, Bar, Button, Empty, Filter, Load, PageHead, Person, SearchBox, useSettled } from '../../ui/kit'
import { goodness } from '../shared/parts'

const PAGE = 10
const EVENTS = { added: 'Added in', dropped_out: 'Dropped out in', passed_out: 'Passed out in' }
const GENDERS: Record<string, string> = { Female: 'Women', Male: 'Men', Other: 'Other gender', none: 'Gender not filled in' }
const KEYS = ['program', 'section', 'status', 'province', 'district', 'gender', 'event', 'session', 'no_class'] as const
type Key = (typeof KEYS)[number]
/** What a number in Reports asks this page for. */
export type RecordFind = Partial<Record<Key, string | number | null>>
export const recordsLink = (f: RecordFind) => `/records${query(f)}`

export default function RecordsPage() {
  const [params, setParams] = useSearchParams()
  const { state } = useLocation() as { state: { report?: string } | null }
  const go = useNavigate()
  const f = Object.fromEntries(KEYS.map((k) => [k, params.get(k) ?? ''])) as Record<Key, string>
  const status = f.status || (f.event ? 'all' : 'studying') // who dropped out in a session is not studying
  const page = Number(params.get('page') ?? 0) || 0
  const [find, setFind] = useState(params.get('find') ?? '')
  const search = useSettled(find.trim())
  const set = (change: Partial<Record<Key | 'find' | 'page', string>>) => setParams((old) => {
    const now = new URLSearchParams(old)
    for (const [k, v] of Object.entries({ page: '', ...change })) if (v) now.set(k, v); else now.delete(k)
    return now
  }, { replace: true, state })
  const inAddress = params.get('find') ?? ''
  useEffect(() => { if (search !== inAddress) set({ find: search }) }, [search]) // eslint-disable-line react-hooks/exhaustive-deps

  const choices = useGet<RecordChoices>('/records/choices').data
  const program = choices?.programs.find((p) => String(p.id) === f.program)
  const path = `/records/students${query({
    search: inAddress, program_id: f.program, section_id: f.section, status: status === 'all' ? '' : status, province: f.province, district: f.district, gender: f.gender,
    event: f.event, session_id: f.event && f.session, no_class: f.no_class && 'true', limit: PAGE, offset: page * PAGE,
  })}`
  const q = useQuery<{ rows: RecordRow[]; total: number }, ApiError>({
    queryKey: keyOf(path),
    queryFn: async ({ signal }) => {
      const r = await request(path, { signal })
      return { rows: await r.json(), total: Number(r.headers.get('X-Total-Count')) }
    },
    placeholderData: (old) => old,
  })
  const total = q.data?.total ?? 0
  const place = f.district && (f.district === 'none' ? 'District not filled in' : f.district)
  const chips = ([['gender', GENDERS[f.gender]], ['district', place], ['no_class', f.no_class && 'Not in a class yet']] as const).filter(([, name]) => name)
  const filtered = !!inAddress || status !== 'studying' || KEYS.some((k) => f[k])

  return (
    <>
      {state?.report !== undefined && <Back to={`/reports${state.report}`}>Reports</Back>}
      <PageHead title="Students" sub="The records of all students. Here you can only look: nothing can be changed." />
      <div className="filters">
        <SearchBox value={find} onChange={setFind} placeholder="Name or ID" />
        <Filter label="Program" value={f.program} onChange={(e) => set({ program: e.target.value, section: '' })}>
          <option value="">All</option>{choices?.programs.map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
        </Filter>
        {program && (
          <Filter label="Section" value={f.section} onChange={(e) => set({ section: e.target.value })}>
            <option value="">All</option>{program.sections.map((s) => <option key={s.id} value={s.id}>{s.name}{s.batch_year ? ` (${s.batch_year})` : ''}</option>)}<option value="0">No section yet</option>
          </Filter>
        )}
        <Filter label="Status" value={status} onChange={(e) => set({ status: e.target.value })}>
          {Object.entries(STUDY).map(([k, name]) => <option key={k} value={k}>{name}</option>)}<option value="all">All</option>
        </Filter>
        <Filter label="From" value={f.province} onChange={(e) => set({ province: e.target.value, district: '' })}>
          <option value="">Everywhere</option>{choices?.provinces.map((p) => <option key={p}>{p}</option>)}<option value="abroad">Another country</option><option value="none">Not filled in</option>
        </Filter>
        {!!choices?.sessions.length && (
          <Filter label="Came or left" value={f.event} onChange={(e) => set({ event: e.target.value, session: e.target.value && (f.session || String(choices.sessions[0]!.id)), status: '' })}>
            <option value="">Any time</option>{Object.entries(EVENTS).map(([k, name]) => <option key={k} value={k}>{name} …</option>)}
          </Filter>
        )}
        {f.event && (
          <Filter label="Session" value={f.session} onChange={(e) => set({ session: e.target.value })}>
            {choices?.sessions.map((s) => <option key={s.id} value={s.id}>{s.name}{s.running ? ' (now)' : ''}</option>)}
          </Filter>
        )}
        {chips.map(([k, name]) => <button key={k} type="button" className="filter-chip" aria-label={`Remove the filter ${name}`} onClick={() => set({ [k]: '' })}>{name}<Icon name="x" size={16} /></button>)}
        {filtered && <Button small kind="quiet" onClick={() => { setFind(''); setParams({}, { replace: true, state }) }}>Clear all</Button>}
        <span className="mute total">{q.data && many(total, 'student')}</span>
      </div>
      <Load q={q} lines={8}>
        {({ rows }) => rows.length === 0 ? <Empty>{filtered ? 'No student matches.' : 'Nobody studies here now.'}</Empty> : (
          <div className="scroll">
            <table className="table pick records">
              <thead><tr><th>Student</th><th className="wide-only">ID</th><th>Section</th><th>Status</th><th className="wide-only">From</th><th className="att-cell">Attendance<span className="phone-hide"> now</span></th></tr></thead>
              <tbody>
                {rows.map((s) => {
                  const percent = s.attendance === null ? null : Math.round(s.attendance)
                  return (
                    <tr key={s.id} onClick={(e) => { if (!(e.target as Element).closest('a')) go(`/students/${s.id}`) }}>
                      <td><Person person={s} to={`/students/${s.id}`} /></td>
                      <td className="mute wide-only">{s.student_no}</td>
                      <td>{s.program.code}{s.section && `-${s.section.name}`}</td>
                      <td><span className={s.study_status === 'dropped_out' ? 'bad-text' : s.study_status === 'studying' ? undefined : 'mute'}>{STUDY[s.study_status]}</span></td>
                      <td className="wide-only">{s.place ?? <span className="mute">–</span>}</td>
                      <td className="att-cell">{percent === null ? <span className="mute">–</span> : <div className="with-bar"><Bar percent={percent} color={goodness(percent)} /><b>{percent}%</b></div>}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Load>
      {total > PAGE && (
        <div className="pages">
          <Button small icon="left" disabled={page === 0} onClick={() => set({ page: String(page - 1 || '') })}>Before</Button>
          <span className="mute">{page * PAGE + 1} to {Math.min(total, (page + 1) * PAGE)} of {total}</span>
          <Button small disabled={(page + 1) * PAGE >= total} onClick={() => set({ page: String(page + 1) })}>Next</Button>
        </div>
      )}
    </>
  )
}
