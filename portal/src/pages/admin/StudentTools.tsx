/** The admin's buttons on the page of a student: edit, PDF, and the rest under "More". */
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { download } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import type { ProgramOut, StudentOut } from '../../lib/types'
import { Button, LinkButton, useAway } from '../../ui/kit'
import { Icon } from '../../ui/icons'
import { PasswordDialog, type Account } from './common'
import { PersonForm, usePersonTools } from './People'
import { SendOnDialog } from './SendOn'
import { BringBackDialog, LeaveDialog, type Leaving } from './StudentStatus'

export default function StudentTools({ id }: { id: number }) {
  const go = useNavigate()
  const { data: p } = useGet<StudentOut>(`/admin/students/${id}`)
  const { data: programs = [] } = useGet<ProgramOut[]>('/admin/programs')
  const [open, setOpen] = useState(false)
  const [edit, setEdit] = useState(false)
  const [leaving, setLeaving] = useState<Leaving | null>(null)
  const [asking, setAsking] = useState<'section_change' | 'study_break' | null>(null)
  const [back, setBack] = useState(false)
  const [account, setAccount] = useState<Account | null>(null)
  const ref = useAway(open, () => setOpen(false))
  const tools = usePersonTools('students', id, setAccount, () => go('/students', { replace: true }))
  const pdf = useSave(() => download(`/admin/students/${id}/history/pdf`))
  const studying = p?.study_status === 'studying'
  const closed = p?.study_status === 'dropped_out'
  return (
    <div className="actions">
      {p && !studying && (p.coming_back ? <LinkButton to="/new-students">Waits for a section</LinkButton> : <Button kind="main" onClick={() => setBack(true)}>Bring back</Button>)}
      <Button icon="edit" disabled={!p} onClick={() => setEdit(true)}>Edit</Button>
      <Button icon="save" busy={pdf.isPending} title="Academic history as a PDF" onClick={() => pdf.mutate()}>PDF</Button>
      {!(closed && !p.photo_id) && <div className="more" ref={ref}>
        <Button disabled={!p} busy={tools.busy} aria-expanded={open} onClick={() => setOpen(!open)}>More<Icon name="down" size={18} /></Button>
        {open && p && (
          <div className="pop menu" onClick={() => setOpen(false)}>
            {studying && p.section && <button type="button" onClick={() => setAsking('section_change')}><Icon name="mail" />Ask for a section change</button>}
            {studying && <button type="button" onClick={() => setAsking('study_break')}><Icon name="mail" />Ask for a study break</button>}
            {!closed && p.study_status !== 'passed_out' && <button type="button" onClick={() => setLeaving('dropped_out')}><Icon name="logout" />Mark as dropped out</button>}
            {studying && <button type="button" onClick={() => setLeaving('passed_out')}><Icon name="cap" />Mark as passed out</button>}
            {!closed && !p.no_login && <button type="button" onClick={() => tools.reset(p)}><Icon name="key" />Reset password</button>}
            {p.photo_id && <button type="button" onClick={tools.removePhoto}><Icon name="photo" />Remove photo</button>}
            {!closed && !p.no_login && <button type="button" onClick={() => tools.turn(p, !p.is_active)}><Icon name="lock" />{p.is_active ? 'Turn login off' : 'Turn login on'}</button>}
            {studying && !p.no_login && <button type="button" className="bad-text" onClick={() => tools.remove(p)}><Icon name="trash" />Delete</button>}
          </div>
        )}
      </div>}
      {edit && p && <PersonForm kind="students" person={p} programs={programs} onClose={() => setEdit(false)} />}
      {leaving && <LeaveDialog status={leaving} ids={[id]} onClose={() => setLeaving(null)} />}
      {asking && p && <SendOnDialog studentId={id} name={p.full_name} kind={asking} onClose={() => setAsking(null)} />}
      {back && p && <BringBackDialog student={p} onClose={() => setBack(false)} />}
      {account && <PasswordDialog account={account} onClose={() => setAccount(null)} />}
    </div>
  )
}
