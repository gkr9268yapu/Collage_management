/** The list of the pages Requests (admin) and Approvals (founder, management), with one request beside it. */
import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { query, request, type ApiError } from '../../lib/api'
import { keyOf, useGet } from '../../lib/data'
import { dayMonth, when } from '../../lib/format'
import type { AdminRequestOut } from '../../lib/types'
import { FileList } from '../../ui/files'
import { Avatar, Button, Empty, IconButton, Load, PageHead, Person, SearchBox, TabButtons, Tag, useSettled } from '../../ui/kit'
import { aboutOf, classesOf, fromWhen, REQUEST, RequestFacts, RequestStatus } from './requests'

const PAGE = 50
export interface Tab { key: string; name: string; search: Record<string, string>; none: string }
interface Props { title: string; sub: string; path: string; tabs: Tab[]; link?: boolean; lists?: ReactNode; children: (r: AdminRequestOut, close: () => void) => ReactNode }

const section = (r: AdminRequestOut) => `${r.student.program}${r.student.section ? `-${r.student.section}` : ''}`
const second = (r: AdminRequestOut) => (r.kind === 'leave' ? classesOf(r) : r.kind === 'section_change' && r.takes_effect ? fromWhen(r) : r.asked_by ? 'Asked by the admin' : null)

export function RequestList({ title, sub, path, tabs, link, lists, children }: Props) {
  const [params, setParams] = useSearchParams()
  const tab = tabs.find((t) => t.key === params.get('show')) ?? tabs[0]!
  const answered = tab.key === 'answered'
  const open = Number(params.get('open')) || null
  const [find, setFind] = useState('')
  const [page, setPage] = useState(0)
  const keep: Record<string, string> = tab === tabs[0] ? {} : { show: tab.key }
  const show = (id: number | null) => setParams({ ...keep, ...(id && { open: String(id) }) }, { replace: true })
  const address = `${path}${query({ ...tab.search, search: useSettled(find.trim()), limit: PAGE, offset: page * PAGE })}`
  const q = useQuery<{ list: AdminRequestOut[]; total: number }, ApiError>({
    queryKey: keyOf(address),
    queryFn: async ({ signal }) => {
      const r = await request(address, { signal })
      return { list: await r.json(), total: Number(r.headers.get('X-Total-Count')) }
    },
    staleTime: 0,
    refetchInterval: 60_000,
  })
  const total = q.data?.total ?? 0
  return (
    <div className={open ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead title={title} sub={sub} />
        {lists}
        <TabButtons value={tab.key} onChange={(v) => { setPage(0); setParams(v === tabs[0]!.key ? {} : { show: v }, { replace: true }) }} items={tabs.map((t) => [t.key, t.name])} />
        <div className="filters">
          <SearchBox value={find} onChange={(v) => { setFind(v); setPage(0) }} placeholder="Name or student ID" />
          <span className="mute total">{q.data && `${total} ${answered ? 'answered' : 'waiting'}`}</span>
        </div>
        <Load q={q} lines={6}>
          {({ list }) => list.length === 0 ? <Empty>{find ? 'No request matches.' : tab.none}</Empty> : (
            <div className="scroll">
              <table className="table pick">
                <thead><tr><th>Student</th><th>Request</th><th className="wide-only">Sent</th>{answered && <th>Answer</th>}</tr></thead>
                <tbody>
                  {list.map((r) => (
                    <tr key={r.id} className={r.id === open ? 'on' : ''} onClick={() => show(r.id)}>
                      <td><div className="person"><Avatar person={r.student} size={34} /><div><button type="button" className="name">{r.student.full_name}</button><small>{r.student.login_id}, {section(r)}</small></div></div></td>
                      <td>{REQUEST[r.kind]}, {aboutOf(r, dayMonth)}{r.sent_late && <> <Tag kind="grey">Sent late</Tag></>}<small>{second(r)}</small></td>
                      <td className="mute wide-only">{when(r.sent_at)}</td>
                      {answered && <td><RequestStatus r={r} /></td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Load>
        {total > PAGE && (
          <div className="pages">
            <Button small icon="left" disabled={page === 0} onClick={() => setPage(page - 1)}>Back</Button>
            <span className="mute">{page * PAGE + 1} to {Math.min(total, (page + 1) * PAGE)} of {total}</span>
            <Button small disabled={(page + 1) * PAGE >= total} onClick={() => setPage(page + 1)}>Next</Button>
          </div>
        )}
      </div>
      {open && <aside className="panel" aria-label="One request"><Details key={open} path={`${path}/${open}`} link={link} onClose={() => show(null)}>{children}</Details></aside>}
    </div>
  )
}

/** Read by itself, so that a notification opens it in whatever list it is by now. */
function Details({ path, link, onClose, children }: { path: string; link?: boolean; onClose: () => void; children: Props['children'] }) {
  const q = useGet<AdminRequestOut>(path)
  return (
    <>
      <Load q={q}>
        {(r) => (
          <>
            <div className="panel-head">
              <div><h2>{REQUEST[r.kind]}</h2><p className="mute">Sent: {when(r.sent_at)}</p></div>
              <IconButton icon="x" label="Close details" onClick={onClose} />
            </div>
            <Person person={r.student} to={link ? `/students/${r.student.id}` : undefined} sub={`${r.student.login_id}, ${section(r)}`} />
            <RequestFacts r={r} />
            {r.file && <FileList files={[r.file]} />}
            {children(r, onClose)}
          </>
        )}
      </Load>
      {q.error && !q.data && <Button onClick={onClose}>Close</Button>}
    </>
  )
}
