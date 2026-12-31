/** My times: when I arrived and left, one month at a time, and "I forgot to scan" (Stage 17). Everybody who works here. */
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, query } from '../../lib/api'
import { useGet, useOpened, useSave } from '../../lib/data'
import type { MyTimesOut, StaffDayOut } from '../../lib/types'
import { Button, Load, PageHead } from '../../ui/kit'
import { atOn, DayTags, ForgotDialog, MonthOfTimes, TIMES } from './times'

export default function MyTimesPage() {
  const [params, setParams] = useSearchParams()
  const month = params.get('month')
  const q = useGet<MyTimesOut>(`/me/times${query({ month })}`, { every: 60_000, keep: true })
  const [asking, setAsking] = useState<StaffDayOut | 'any' | null>(null)
  useOpened('my_times')
  return (
    <>
      <PageHead title="My times" sub="Scan the QR code at the door with the app, when you arrive and when you leave.">
        {q.data?.today && <Button icon="edit" onClick={() => setAsking('any')}>I forgot to scan</Button>}
      </PageHead>
      <Load q={q} lines={8}>
        {(m) => (
          <>
            {m.today && <section className="block today-times"><h2>Today</h2><dl><div><dt>Arrived</dt><dd>{atOn(m.today.arrived, m.today.day)}</dd></div><div><dt>Left</dt><dd>{atOn(m.today.left, m.today.day)}</dd></div><div><dt>State</dt><dd><DayTags d={m.today} /></dd></div></dl></section>}
            <MonthOfTimes m={m} onMonth={(d) => setParams({ month: d }, { replace: true })}>
              {(d) => d.request?.status === 'waiting' ? <TakeBack id={d.request.id} /> : d.may_ask && (d.state === 'missing' || d.late !== null || (d.state === 'here' && !d.left)) && <Button small onClick={() => setAsking(d)}>Correct</Button>}
            </MonthOfTimes>
            {asking && <ForgotDialog d={asking === 'any' ? undefined : asking} onClose={() => setAsking(null)} />}
          </>
        )}
      </Load>
    </>
  )
}

function TakeBack({ id }: { id: number }) {
  const back = useSave(() => api(`/me/times/requests/${id}/take-back`, { method: 'POST' }), { again: TIMES, done: 'Taken back' })
  return <Button small busy={back.isPending} onClick={() => back.mutate()}>Take back</Button>
}
