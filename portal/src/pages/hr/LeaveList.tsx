/** A list of leaves with search and pages: "Answered" of HR, and both lists of who approves. */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { query, request, type ApiError } from '../../lib/api'
import { keyOf } from '../../lib/data'
import { dayMonth, when } from '../../lib/format'
import type { LeaveOut } from '../../lib/types'
import { Button, Empty, Load, Person, SearchBox, useSettled } from '../../ui/kit'
import { datesOf, daysText, kindText, LeaveStatus } from '../shared/leave'

const PAGE = 50
export function LeaveTable({ path, search = {}, waiting, open, onOpen, none }: { path: string; search?: Record<string, string>; waiting?: boolean; open: number | null; onOpen: (id: number) => void; none: string }) {
  const [find, setFind] = useState('')
  const [page, setPage] = useState(0)
  const address = `${path}${query({ ...search, search: useSettled(find.trim()), limit: PAGE, offset: page * PAGE })}`
  const q = useQuery<{ list: LeaveOut[]; total: number }, ApiError>({
    queryKey: keyOf(address), staleTime: 0, refetchInterval: 60_000,
    queryFn: async ({ signal }) => { const r = await request(address, { signal }); return { list: await r.json(), total: Number(r.headers.get('X-Total-Count')) } },
  })
  const total = q.data?.total ?? 0
  return (
    <>
      <div className="filters">
        <SearchBox value={find} onChange={(v) => { setFind(v); setPage(0) }} placeholder="Name or ID" />
        <span className="mute total">{q.data && `${total} ${waiting ? 'waiting' : 'answered'}`}</span>
      </div>
      <Load q={q} lines={6}>
        {({ list }) => list.length === 0 ? <Empty>{find ? 'No leave matches.' : none}</Empty> : (
          <div className="scroll">
            <table className="table pick">
              <thead><tr><th>Employee</th><th>Days</th><th className="wide-only">Kind</th><th>{waiting ? 'Checked by' : 'Answer'}</th></tr></thead>
              <tbody>
                {list.map((l) => (
                  <tr key={l.id} className={l.id === open ? 'on' : ''} onClick={() => onOpen(l.id)}>
                    <td><Person person={l.employee} sub={l.position ?? l.employee.login_id} /></td>
                    <td><button type="button" className="name" aria-label={`Open the leave of ${l.employee.full_name}, ${datesOf(l, dayMonth)}`}>{datesOf(l, dayMonth)}</button><small>{daysText(l.days)}</small></td>
                    <td className="wide-only">{kindText(l)}</td>
                    <td>{waiting ? <>{l.checked_by ?? 'Nobody'}<small>{l.checked_at ? when(l.checked_at) : 'It came directly'}</small></> : <><LeaveStatus l={l} />{l.answered_by && <small>{l.answered_by}</small>}</>}</td>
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
    </>
  )
}
