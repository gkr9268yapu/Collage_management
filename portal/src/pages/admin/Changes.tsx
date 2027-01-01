/** Change history: who changed what and when, and a way to revert it. The server decides who sees and reverts what. */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import { isAdmin } from '../../lib/access'
import { api, query, request, type ApiError } from '../../lib/api'
import { keyOf, useGet, useSave } from '../../lib/data'
import { many, when, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { ChangeDetail, ChangeItem, ChangeOut, OfferingOut } from '../../lib/types'
import { FormDialog } from '../../ui/form'
import { Button, Empty, Filter, IconButton, Load, Note, PageHead, SearchBox, TabButtons, Tag, useSettled } from '../../ui/kit'
import { ClassCrumb } from '../staff/Classes'

const PAGE = 50
type Kinds = Partial<Record<ChangeOut['kind'], string>>
const OFFICE: Kinds = {
  access: 'Access', people: 'People', programs: 'Programs, subjects, sections', sessions: 'Sessions and holidays', classes: 'Classes and teachers',
  enrollments: 'Students in classes', requests: 'Requests of students', leave: 'Leave of employees', times: 'Arrival times', salary: 'Salary', calls: 'Calls of Reception', applicants: 'Inquiries and applications', grades: 'Mark parts and letters', settings: 'Settings', notices: 'Notices',
}
const CLASSES: Kinds = { attendance: 'Attendance', marks: 'Marks', work: 'Assignments and DQs', resources: 'Resources', notices: 'Notices' }
const DONE = { added: 'Added', changed: 'Changed', deleted: 'Deleted' }

/** All changes this person may see, or with a class in the address only the work in that class. */
export default function ChangesPage() {
  const me = useMe()
  const { id: offering } = useParams()
  const o = useGet<OfferingOut>(offering ? `/offerings/${offering}` : null)
  const founder = me.levels.includes('founder')
  const both = !offering && (founder || isAdmin(me)) // who sees the work of the office and of all classes
  const [params, setParams] = useSearchParams()
  const [find, setFind] = useState('')
  const [kind, setKind] = useState('')
  const [first, setFirst] = useState('')
  const [last, setLast] = useState('')
  const [page, setPage] = useState(0)
  const open = params.get('open')
  const area = both ? (params.get('area') === 'classes' ? 'classes' : 'office') : ''
  const inClass = !!offering || area === 'classes'
  const kinds = inClass ? CLASSES : OFFICE
  const keep = area === 'classes' ? { area } : undefined
  const show = (id: number | null) => setParams({ ...keep, ...(id ? { open: String(id) } : {}) }, { replace: true })
  const filter = (set: (v: string) => void) => (v: string) => { set(v); setPage(0) }
  const path = `/changes${query({ search: useSettled(find.trim()), kind, first, last, area, offering_id: offering, limit: PAGE, offset: page * PAGE })}`
  const q = useQuery<{ list: ChangeOut[]; total: number }, ApiError>({
    queryKey: keyOf(path),
    queryFn: async ({ signal }) => {
      const r = await request(path, { signal })
      return { list: await r.json(), total: Number(r.headers.get('X-Total-Count')) }
    },
    placeholderData: (old) => old,
    staleTime: 0, // every page of the website adds to it
  })
  const total = q.data?.total ?? 0
  const searching = !!(find || kind || first || last)
  return (
    <div className={open ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead crumb={o.data && <ClassCrumb o={o.data} />} title="Change history"
          sub={`${offering ? 'Attendance, marks, assignments, resources and notices of this class.' : founder ? 'Every change in the college.' : both ? 'What the admins changed, and the work in all classes.' : 'What your level changed.'} Click a change to see it, or to revert it.`} />
        {both && <TabButtons value={area as 'office' | 'classes'} onChange={(v) => { setKind(''); setPage(0); setParams(v === 'classes' ? { area: v } : {}, { replace: true }) }} items={[['office', 'Office'], ['classes', 'Classes']]} />}
        <div className="filters">
          <SearchBox value={find} onChange={filter(setFind)} placeholder="Person or thing" />
          <Filter label="Kind" value={kind} onChange={(e) => filter(setKind)(e.target.value)}>
            <option value="">All</option>{Object.entries(kinds).map(([k, name]) => <option key={k} value={k}>{name}</option>)}
          </Filter>
          <label className="filter"><span>From</span><input type="date" value={first} max={last || undefined} onChange={(e) => filter(setFirst)(e.target.value)} /></label>
          <label className="filter"><span>To</span><input type="date" value={last} min={first || undefined} onChange={(e) => filter(setLast)(e.target.value)} /></label>
          {searching && <Button small kind="quiet" onClick={() => { setFind(''); setKind(''); setFirst(''); setLast(''); setPage(0) }}>Clear</Button>}
          <span className="mute total">{q.data && many(total, 'change')}</span>
        </div>
        <Load q={q} lines={8}>
          {({ list }) => list.length === 0 ? <Empty>{searching ? 'No change matches.' : 'No changes yet. From now on every change is written here.'}</Empty> : (
            <div className="scroll">
              <table className="table pick changes">
                <thead><tr><th>When</th><th>What</th><th>Who</th></tr></thead>
                <tbody>
                  {list.map((c) => (
                    <tr key={c.id} className={String(c.id) === open ? 'on' : ''} onClick={() => show(c.id)}>
                      <td className="mute">{when(c.made_at)}</td>
                      <td><button type="button" className="name">{c.title}</button>{c.reverted_by && <Tag kind="grey">Reverted</Tag>}</td>
                      <td>{c.actor_name}<small className="mute">{c.level}</small></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Load>
        {total > PAGE && (
          <div className="pages">
            <Button small icon="left" disabled={page === 0} onClick={() => setPage(page - 1)}>Newer</Button>
            <span className="mute">{page * PAGE + 1} to {Math.min(total, (page + 1) * PAGE)} of {total}</span>
            <Button small disabled={(page + 1) * PAGE >= total} onClick={() => setPage(page + 1)}>Older</Button>
          </div>
        )}
      </div>
      {open && <Panel key={open} id={Number(open)} onShow={show} />}
    </div>
  )
}

function Panel({ id, onShow }: { id: number; onShow: (id: number | null) => void }) {
  const [asking, setAsking] = useState(false)
  // asked again each time it opens: somebody may have changed the same thing since
  const q = useQuery<ChangeDetail, ApiError>({ queryKey: keyOf(`/changes/${id}`), queryFn: ({ signal }) => api(`/changes/${id}`, { signal }), staleTime: 0, gcTime: 0 })
  const revert = useSave((reason: string) => api<ChangeDetail>(`/changes/${id}/revert`, { json: { reason } }), {
    again: [''], quiet: true, done: 'Reverted. It is a new line in the history', // '' = every page: a revert can touch anything
  })
  return (
    <aside className="panel" aria-label="One change">
      <Load q={q}>
        {(d) => (
          <>
            <div className="panel-head">
              <div><h2>{d.change.title}</h2><p className="mute">{d.change.actor_name}, {d.change.level}<br />{when(d.change.made_at)}</p></div>
              <IconButton icon="x" label="Close details" onClick={() => onShow(null)} />
            </div>
            {d.change.reason && <p><b>Reason:</b> {d.change.reason}</p>}
            {d.reverts && <p><button type="button" className="link" onClick={() => onShow(d.reverts!.id)}>See the change that this reverted</button></p>}
            <Items items={d.items} total={d.items_total} />
            {d.can_revert ? (
              <section className="block">
                <h3>Before you revert</h3>
                <p className="mute">The old values come back at once, and everybody sees them.</p>
                {d.warnings.length > 0 && <Note kind="warn"><ul className="plain">{d.warnings.map((w) => <li key={w}>{w}.</li>)}</ul></Note>}
                {d.also.length > 0 && <><h3>This changes too</h3><Items items={d.also} total={d.also.length} /></>}
                <div className="panel-tools"><Button kind="main" icon="history" onClick={() => setAsking(true)}>Revert this change</Button></div>
              </section>
            ) : d.change.reverted_by ? (
              <>
                <Note>{d.change.reverted_by.actor_name} already reverted this {whenIn(d.change.reverted_by.made_at)}.</Note>
                <p><button type="button" className="link" onClick={() => onShow(d.change.reverted_by!.id)}>See the revert</button></p>
              </>
            ) : <Note>{d.why_not}.</Note>}
            {asking && (
              <FormDialog title="Revert this change?" save="Revert" intro={d.change.title} onClose={() => setAsking(false)}
                fields={[{ name: 'reason', label: 'Why?', type: 'area', required: true, maxLength: 500, hint: 'The reason is kept in the history' }]}
                before={d.warnings.length > 0 && <Note kind="warn"><ul className="plain">{d.warnings.map((w) => <li key={w}>{w}.</li>)}</ul></Note>}
                onSave={async (v) => { await revert.mutateAsync(String(v.reason)) }} />
            )}
          </>
        )}
      </Load>
      {q.error && <Button onClick={() => onShow(null)}>Close</Button>}
    </aside>
  )
}

const Items = ({ items, total }: { items: ChangeItem[]; total: number }) => (
  <div className="change-items">
    {items.map((i, n) => (
      <section key={n}>
        <h4>{i.what}: {i.label} <Tag kind={i.action === 'added' ? 'good' : i.action === 'deleted' ? 'bad' : 'grey'}>{DONE[i.action]}</Tag></h4>
        {i.fields.length > 0 && (
          <dl>
            {i.fields.map((f) => (
              <div key={f.name}>
                <dt>{f.name}</dt>
                <dd>{i.action === 'changed' ? <><del>{f.old}</del> <span aria-hidden="true">→</span> <ins>{f.new}</ins></> : (f.new ?? f.old)}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>
    ))}
    {total > items.length && <p className="mute">And {total - items.length} more.</p>}
  </div>
)
