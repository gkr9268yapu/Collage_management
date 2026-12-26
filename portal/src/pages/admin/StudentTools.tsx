/** The admin's buttons on the page of a student: edit, PDF, and the rest under "More". */
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { download } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import type { ProgramOut, StudentOut } from '../../lib/types'
import { Button, useAway } from '../../ui/kit'
import { Icon } from '../../ui/icons'
import { PasswordDialog, type Account } from './common'
import { PersonForm, usePersonTools } from './People'

export default function StudentTools({ id }: { id: number }) {
  const go = useNavigate()
  const { data: p } = useGet<StudentOut>(`/admin/students/${id}`)
  const { data: programs = [] } = useGet<ProgramOut[]>('/admin/programs')
  const [open, setOpen] = useState(false)
  const [edit, setEdit] = useState(false)
  const [account, setAccount] = useState<Account | null>(null)
  const ref = useAway(open, () => setOpen(false))
  const tools = usePersonTools('students', id, setAccount, () => go('/students', { replace: true }))
  const pdf = useSave(() => download(`/admin/students/${id}/history/pdf`))
  return (
    <div className="actions">
      <Button icon="edit" disabled={!p} onClick={() => setEdit(true)}>Edit</Button>
      <Button icon="save" busy={pdf.isPending} title="Academic history as a PDF" onClick={() => pdf.mutate()}>PDF</Button>
      <div className="more" ref={ref}>
        <Button disabled={!p} busy={tools.busy} aria-expanded={open} onClick={() => setOpen(!open)}>More<Icon name="down" size={18} /></Button>
        {open && p && (
          <div className="pop menu" onClick={() => setOpen(false)}>
            <button type="button" onClick={() => tools.reset(p)}><Icon name="key" />Reset password</button>
            {p.photo_id && <button type="button" onClick={tools.removePhoto}><Icon name="photo" />Remove photo</button>}
            <button type="button" onClick={() => tools.turn(p, !p.is_active)}><Icon name="lock" />{p.is_active ? 'Turn account off' : 'Turn account on'}</button>
            <button type="button" className="bad-text" onClick={() => tools.remove(p)}><Icon name="trash" />Delete</button>
          </div>
        )}
      </div>
      {edit && p && <PersonForm kind="students" person={p} programs={programs} onClose={() => setEdit(false)} />}
      {account && <PasswordDialog account={account} onClose={() => setAccount(null)} />}
    </div>
  )
}
