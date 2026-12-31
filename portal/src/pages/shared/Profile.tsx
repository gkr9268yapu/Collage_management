import { useNavigate } from 'react-router-dom'
import { useState } from 'react'
import { roleName } from '../../lib/access'
import { api, formOf, type ApiError } from '../../lib/api'
import { fullDate, hm, STUDY, weekdayNames } from '../../lib/format'
import { useGet, useSave } from '../../lib/data'
import { useAuth, useMe } from '../../lib/session'
import type { DetailGroup, MeOut, MyEmployeeOut } from '../../lib/types'
import { useConfirm, useToast } from '../../ui/feedback'
import { FormDialog, orNull } from '../../ui/form'
import { Avatar, Back, Button, FileButton, Load, PageHead } from '../../ui/kit'
import { PasswordForm } from '../Login'
import { ChangeEmail } from './SafeLogin'

export function Facts({ rows }: { rows: [string, string | number | null | undefined][] }) {
  return (
    <dl className="facts">
      {rows.map(([k, v]) => (
        <div key={k}><dt>{k}</dt><dd>{v || <span className="mute">–</span>}</dd></div>
      ))}
    </dl>
  )
}

/** All details of a student in their groups, as the server sends them. Nothing known = a dash. */
export const DetailGroups = ({ groups }: { groups: DetailGroup[] }) => (
  <div className="detail-groups">
    {groups.map((g) => (
      <section key={g.key} aria-label={g.title}>
        <h3>{g.title}</h3>
        <Facts rows={g.fields.map((f) => [f.label, f.kind === 'date' && f.value ? fullDate(f.value) : f.value])} />
      </section>
    ))}
  </div>
)

export function ProfilePage() {
  const me = useMe()
  const { setUser } = useAuth()
  const toast = useToast()
  const confirm = useConfirm()
  const [edit, setEdit] = useState(false)
  const [newEmail, setNewEmail] = useState(false)
  const [busy, setBusy] = useState(false)
  const details = useGet<DetailGroup[]>(me.student ? '/me/details' : null)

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
  const work = useGet<MyEmployeeOut>(s ? null : '/me/employee')
  const t = work.data ? null : me.teacher
  return (
    <>
      <PageHead title="My profile" />
      <div className="narrow-page">
        <div className="profile-top">
          <Avatar person={me} size={104} />
          <div>
            <h2>{me.full_name}</h2>
            <p className="mute">{roleName(me)}, {me.login_id}</p>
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
          <div className="block-head"><h2>Contact</h2>{!s && <div className="actions"><Button small icon="edit" onClick={() => setEdit(true)}>{me.email_step ? 'Edit phone' : 'Edit'}</Button>{me.email_step && <Button small onClick={() => setNewEmail(true)}>Change email</Button>}</div>}</div>
          <Facts rows={[['Phone', me.phone], ['Email', me.email]]} />
          {s && <p className="mute">Is your phone or email wrong? The college office changes it.</p>}
        </section>
        {(s || t || (me.job_title && !work.data)) && (
          <section className="block">
            <h2>College record</h2>
            {s && <Facts rows={[
              ['Program', s.program.name], ['Section', s.section?.name], ['Batch', s.batch_year], ['Status', STUDY[s.study_status]],
            ]} />}
            {t && <Facts rows={[['Program', t.program?.name], ['Position', t.designation]]} />}
            {me.job_title && <Facts rows={[['Position', me.job_title]]} />}
            {!s && <p className="mute">Something wrong here? The college office can correct it.</p>}
          </section>
        )}
        {s && (
          <section className="block">
            <h2>My details</h2>
            <p className="mute">Only you and the college office see these. Something wrong or missing? The office can correct it.</p>
            <Load q={details}>{(all) => <DetailGroups groups={all.map((g) => ({ ...g, fields: g.fields.filter((f) => f.key !== 'phone' && f.key !== 'email') }))} />}</Load>
          </section>
        )}
        {work.data && <MyWork d={work.data} />}
      </div>
      {edit && (
        <FormDialog title="Edit contact" onClose={() => setEdit(false)}
          fields={[{ name: 'phone', label: 'Phone', type: 'tel', value: me.phone, maxLength: 30 }, ...(me.email_step ? [] : [{ name: 'email', label: 'Email', type: 'email', value: me.email } as const])]}
          onSave={async (v) => { setUser(await api<MeOut>('/me/contact', { method: 'PUT', json: { phone: orNull(v.phone), ...(me.email_step ? {} : { email: orNull(v.email) }) } })); toast('Saved') }} />
      )}
      {newEmail && <ChangeEmail onClose={() => setNewEmail(false)} />}
    </>
  )
}

/** What the college knows about me. Address and emergency contact are mine to change, HR changes the rest. */
function MyWork({ d }: { d: MyEmployeeOut }) {
  const [edit, setEdit] = useState(false)
  const shown = d.details.map((g) => ({ ...g, fields: g.fields.filter((f) => f.key !== 'phone' && f.key !== 'email') })).filter((g) => g.fields.length)
  const mine = shown.flatMap((g) => g.fields).filter((f) => d.may_change.includes(f.key))
  const save = useSave((details: Record<string, string | boolean | null>) => api('/me/employee', { method: 'PUT', json: { details } }), { again: ['/me/employee'], quiet: true, done: 'Saved' })
  return (
    <>
      <section className="block">
        <h2>My work</h2>
        <Facts rows={[
          ['Position', d.position], ['Department', d.department], ...(d.program ? [['Program', d.program] as [string, string]] : []), ['Time', d.part_time === null ? null : d.part_time ? 'Part time' : 'Full time'],
          ['Working days', weekdayNames(d.weekdays)], ...(d.part_time ? [] : [['Work hours', `${hm(d.work_start)} to ${hm(d.work_end)}`] as [string, string]]), ['First day', d.first_day && fullDate(d.first_day)], ...(d.last_day ? [['Last day', fullDate(d.last_day)] as [string, string]] : []),
        ]} />
      </section>
      <section className="block">
        <div className="block-head"><h2>My details</h2><div className="actions"><Button small icon="edit" onClick={() => setEdit(true)}>Edit address and emergency contact</Button></div></div>
        <p className="mute">Only you, HR and the founder see your national ID and PAN. Is something wrong? HR corrects it.</p>
        <DetailGroups groups={shown} />
      </section>
      {edit && <FormDialog title="Address and emergency contact" onClose={() => setEdit(false)} fields={mine.map((f) => ({ name: f.key, label: f.label, type: f.kind === 'phone' ? 'tel' : 'text', value: f.value, maxLength: f.max }))}
        onSave={(v) => save.mutateAsync(Object.fromEntries(mine.filter((f) => v[f.key] !== (f.value ?? '')).map((f) => [f.key, orNull(v[f.key])])))} />}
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
