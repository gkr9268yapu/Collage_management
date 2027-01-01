/** My salary: every month that was paid, the slip as a PDF, and a question to HR (Stage 18). Everybody who works here. */
import { useState } from 'react'
import { api, download } from '../../lib/api'
import { useGet, useOpened, useSave } from '../../lib/data'
import { fullDate } from '../../lib/format'
import type { MySalaryOut, SalaryPerson } from '../../lib/types'
import { FormDialog } from '../../ui/form'
import { Button, Empty, Load, PageHead } from '../../ui/kit'
import { Icon } from '../../ui/icons'
import { monthName, Questions, rs, SALARY, SalaryLines } from './salary'
import { Facts } from './Profile'

export default function MySalaryPage() {
  const q = useGet<MySalaryOut>('/me/salary')
  useOpened('my_salary')
  return (
    <>
      <PageHead title="My salary" sub="Every month that was paid. Only you, HR, the founder and those who agree to salaries see it." />
      <Load q={q} lines={6}>
        {(d) => (
          <div className="split">
            <div>{d.months.length === 0 ? <Empty>No salary is marked as paid yet.</Empty> : d.months.map((m, i) => <Month key={m.slip_id} m={m} first={i === 0} />)}</div>
            <aside>
              <h2>Bank account</h2>
              {d.account ? <><Facts rows={[['Bank', d.account.bank], ['Name', d.account.account_name], ['Number', d.account.account_number]]} /><p className="mute">Is it wrong? Tell HR: only they change it.</p></> : <p className="mute">No bank account is written. Please tell HR.</p>}
            </aside>
          </div>
        )}
      </Load>
    </>
  )
}

function Month({ m, first }: { m: SalaryPerson; first: boolean }) {
  const [asking, setAsking] = useState(false)
  const pdf = useSave(() => download(`/me/salary/${m.slip_id}/pdf`))
  const ask = useSave<string>((question) => api(`/me/salary/${m.slip_id}/questions`, { json: { question } }), { again: SALARY, quiet: true, done: 'Asked. You get a notification with the answer' })
  const back = useSave<number>((id) => api(`/me/salary/questions/${id}`, { method: 'DELETE' }), { again: SALARY, done: 'Taken back' })
  const waiting = m.questions.some((q) => !q.answer)
  return (
    <details className="block my-month" open={first}>
      <summary><Icon name="right" size={17} /><span><b>{monthName(m.month)}</b><small>Paid on {fullDate(m.paid_on!)}</small></span><b className="money">{rs(m.total)}</b></summary>
      <SalaryLines p={m} />
      <Questions list={m.questions} title="Your questions" tools={(q) => !q.answer && <Button small busy={back.isPending} onClick={() => back.mutate(q.id)}>Take back</Button>} />
      <div className="actions"><Button icon="save" busy={pdf.isPending} onClick={() => pdf.mutate()}>Salary slip as PDF</Button>{!waiting && <Button onClick={() => setAsking(true)}>Ask HR about it</Button>}</div>
      {asking && <FormDialog title={`Question about ${monthName(m.month)}`} save="Ask" onClose={() => setAsking(false)} intro="HR answers here. Nobody else of the staff reads it." fields={[{ name: 'question', label: 'Your question', type: 'area', required: true, maxLength: 500 }]} onSave={(v) => ask.mutateAsync(String(v.question))} />}
    </details>
  )
}
