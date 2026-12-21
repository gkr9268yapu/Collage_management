import { useNavigate } from 'react-router-dom'
import { useState } from 'react'
import { api, formOf, type ApiError } from '../../lib/api'
import { fullDate } from '../../lib/format'
import { useAuth, useMe } from '../../lib/session'
import type { MeOut } from '../../lib/types'
import { ROLE } from '../../shell/Shell'
import { useConfirm, useToast } from '../../ui/feedback'
import { FormDialog, orNull } from '../../ui/form'
import { Avatar, Back, Button, FileButton, PageHead } from '../../ui/kit'
import { PasswordForm } from '../Login'
import { PhoneNotices } from './Notifications'

export function Facts({ rows }: { rows: [string, string | number | null | undefined][] }) {
  return (
    <dl className="facts">
      {rows.map(([k, v]) => (
        <div key={k}><dt>{k}</dt><dd>{v || <span className="mute">Not given</span>}</dd></div>
      ))}
    </dl>
  )
}

export function ProfilePage() {
  const me = useMe()
  const { setUser } = useAuth()
  const toast = useToast()
  const confirm = useConfirm()
  const [edit, setEdit] = useState(false)
  const [busy, setBusy] = useState(false)

  async function change(run: () => Promise<MeOut>, done: string) {
    setBusy(true)
    try {
      setUser(await run())
      toast(done)
    } catch (e) {
      toast((e as ApiError).message, 'bad')
    } finally {
      setBusy(false)
    }
  }
  const s = me.student
  const t = me.teacher
  return (
    <>
      <PageHead title="My profile" />
      <div className="narrow-page">
        <div className="profile-top">
          <Avatar person={me} size={104} />
          <div>
            <h2>{me.full_name}</h2>
            <p className="mute">{ROLE[me.role]}, {me.login_id}</p>
            <div className="actions left">
              <FileButton icon="photo" small busy={busy} accept="image/jpeg,image/png,image/webp"
                onFiles={([f]) => f!.size > 5 * 1024 * 1024 ? toast('The photo can be at most 5 MB.', 'bad') : void change(() => api('/me/photo', { method: 'PUT', form: formOf({ file: f }) }), 'Photo saved')}>
                {me.photo_id ? 'Change photo' : 'Add a photo'}
              </FileButton>
              {me.photo_id && (
                <Button small kind="quiet" onClick={async () => { if (await confirm({ title: 'Remove your photo?', yes: 'Remove', danger: true })) void change(() => api('/me/photo', { method: 'DELETE' }), 'Photo removed') }}>
                  Remove photo
                </Button>
              )}
            </div>
          </div>
        </div>
        <section className="block">
          <div className="block-head"><h2>Contact</h2><Button small icon="edit" onClick={() => setEdit(true)}>Edit</Button></div>
          <Facts rows={[['Phone', me.phone], ['Email', me.email]]} />
        </section>
        {(s || t) && (
          <section className="block">
            <h2>College record</h2>
            {s && <Facts rows={[
              ['Program', s.program.name], ['Section', s.section?.name], ['Batch', s.batch_year],
              ['Date of birth', s.date_of_birth && fullDate(s.date_of_birth)], ['Guardian', s.guardian_name], ['Guardian phone', s.guardian_phone], ['Address', s.address],
            ]} />}
            {t && <Facts rows={[['Program', t.program?.name], ['Position', t.designation]]} />}
            <p className="mute">Something wrong here? The college office can correct it.</p>
          </section>
        )}
        {me.role !== 'admin' && <PhoneNotices />}
      </div>
      {edit && (
        <FormDialog title="Edit contact" onClose={() => setEdit(false)}
          fields={[{ name: 'phone', label: 'Phone', type: 'tel', value: me.phone, maxLength: 30 }, { name: 'email', label: 'Email', type: 'email', value: me.email }]}
          onSave={async (v) => { setUser(await api<MeOut>('/me/contact', { method: 'PUT', json: { phone: orNull(v.phone), email: orNull(v.email) } })); toast('Saved') }} />
      )}
    </>
  )
}

export function PasswordPage() {
  const go = useNavigate()
  const toast = useToast()
  return (
    <>
      <PageHead crumb={<Back to="/profile">My profile</Back>} title="Change password" sub="Your phone and other browsers will be logged out." />
      <div className="form-page"><PasswordForm onDone={() => { toast('Password changed'); go('/profile') }} /></div>
    </>
  )
}
