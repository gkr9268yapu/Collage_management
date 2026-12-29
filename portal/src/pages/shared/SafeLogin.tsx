/** Where I am logged in, backup codes, and another email address (Stage 11d). */
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, type ApiError } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { day, many, whenIn } from '../../lib/format'
import { useAuth, useMe } from '../../lib/session'
import type { BackupCodesOut, LoginDeviceOut, LoginsOut, MeOut, StepOut } from '../../lib/types'
import { useConfirm, useToast } from '../../ui/feedback'
import { FormDialog } from '../../ui/form'
import { Icon } from '../../ui/icons'
import { Button, Dialog, Input, Load, Note, Tag } from '../../ui/kit'
import { BackupCodes } from '../LoginStep'

export function Logins() {
  const q = useGet<LoginsOut>('/me/logins')
  return <Load q={q} lines={3}>{(l) => <>{l.email_step && <SafeLogin l={l} />}<Devices l={l} /></>}</Load>
}

function Devices({ l }: { l: LoginsOut }) {
  const confirm = useConfirm()
  const out = useSave((d: LoginDeviceOut) => api(`/me/logins/${d.id}`, { method: 'DELETE' }), { again: ['/me/logins'], done: (_, d) => `${d.name} is logged out` })
  return (
    <section className="block">
      <h2>Where I am logged in</h2>
      <p className="mute">You don’t know one of these? Log it out, and change your password.</p>
      <ul className="rows devices">
        {l.devices.map((d) => (
          <li key={d.id}>
            <Icon name={d.kind === 'app' ? 'phone' : 'screen'} />
            <span>
              <b>{d.name} {d.current && <Tag kind="good">This device</Tag>} {!d.logged_in && <Tag kind="grey">Logged out</Tag>}</b>
              <small>{d.current ? 'In use now' : `Last used ${whenIn(d.last_at)}`}{d.ip && `, network address ${d.ip}`}</small>
              <small>First login {whenIn(d.first_at)}{d.known_until && `. Needs a new code after ${day(d.known_until.slice(0, 10))}`}</small>
            </span>
            {!d.current && (
              <Button small busy={out.isPending && out.variables?.id === d.id} aria-label={`${d.logged_in ? 'Log out' : 'Forget'} ${d.name}`}
                onClick={async () => { if (await confirm({ title: `${d.logged_in ? 'Log out' : 'Forget'} ${d.name}?`, text: l.email_step ? 'It stops working there at once. The next login there needs a code again.' : 'It stops working there at once. To log in there again, the password is needed.', yes: d.logged_in ? 'Log out' : 'Forget' })) out.mutate(d) }}>
                {d.logged_in ? 'Log out' : 'Forget'}
              </Button>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

function SafeLogin({ l }: { l: LoginsOut }) {
  const [window, open] = useState<'email' | 'codes' | null>(null)
  const [codes, setCodes] = useState<string[] | null>(null)
  return (
    <section className="block">
      <h2>Safe login</h2>
      <p className="mute">A new device needs your password and a code by email. After that it is known for {many(l.known_days, 'day')}.</p>
      <ul className="rows devices">
        <li><Icon name="send" /><span><b>Email for the codes</b><small>{l.email ?? '–'}</small></span><Button small onClick={() => open('email')}>Change email</Button></li>
        <li><Icon name="key" /><span><b>Backup codes</b><small className={l.backup_left < 3 ? 'warn-text' : undefined}>{many(l.backup_left, 'code')} left. For when you can’t open your email</small></span><Button small onClick={() => open('codes')}>New backup codes</Button></li>
      </ul>
      {window === 'email' && <ChangeEmail onClose={() => open(null)} />}
      {window === 'codes' && <NewCodes onClose={() => open(null)} onCodes={setCodes} />}
      {codes && (
        <Dialog title="Your new backup codes" onClose={() => setCodes(null)} narrow>
          <p>The old codes don’t work any more. These are shown only now.</p>
          <BackupCodes codes={codes} />
          <div className="dialog-actions"><Button kind="main" onClick={() => setCodes(null)}>I saved them</Button></div>
        </Dialog>
      )}
    </section>
  )
}

function NewCodes({ onClose, onCodes }: { onClose: () => void; onCodes: (c: string[]) => void }) {
  const make = useSave((password: string) => api<BackupCodesOut>('/me/backup-codes', { json: { password } }), { again: ['/me/logins'], quiet: true })
  return (
    <FormDialog title="New backup codes" save="Make new codes" intro="You get ten new codes. The old ones stop working." onClose={onClose}
      fields={[{ name: 'password', label: 'Your password', type: 'password', required: true, maxLength: 128 }]}
      onSave={async (v) => onCodes((await make.mutateAsync(String(v.password))).codes)} />
  )
}

/** Needs a code from the new address and one from the old address, so a stolen password is not enough. */
export function ChangeEmail({ onClose }: { onClose: () => void }) {
  const me = useMe()
  const { setUser } = useAuth()
  const toast = useToast()
  const [step, setStep] = useState<StepOut | null>(null)
  const [codes, setCodes] = useState({ new_code: '', old_code: '' })
  const [error, setError] = useState<string | null>(null)
  const form = useRef<HTMLFormElement>(null)
  useEffect(() => { form.current?.querySelector('input')?.focus() }, [step])
  const sent = useRef(false) // the first window closes itself after sending; then the second one comes
  const save = useSave(() => api<MeOut>('/me/email/confirm', { json: { ticket: step!.ticket, new_code: codes.new_code, old_code: step!.first ? null : codes.old_code } }), { again: ['/me/logins'], quiet: true })
  if (!step)
    return (
      <FormDialog title="Change email" save="Send the codes" onClose={() => { if (!sent.current) onClose() }}
        intro={me.email ? 'We send one code to your old address and one to the new address.' : 'We send a code to the new address.'}
        fields={[{ name: 'email', label: 'New email address', type: 'email', required: true }, { name: 'password', label: 'Your password', type: 'password', required: true, maxLength: 128 }]}
        onSave={async (v) => { const next = await api<StepOut>('/me/email', { json: { email: v.email, password: v.password } }); sent.current = true; setStep(next) }} />
    )
  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      setUser(await save.mutateAsync())
      toast('Your email address is changed')
      onClose()
    } catch (err) {
      setError((err as ApiError).message)
    }
  }
  const field = (name: keyof typeof codes, label: string, hint?: string) => (
    <Input label={label} hint={hint} value={codes[name]} onChange={(e) => setCodes({ ...codes, [name]: e.target.value })} autoComplete="one-time-code" required minLength={6} maxLength={12} />
  )
  return (
    <Dialog title="Type the codes" onClose={onClose} narrow>
      <form ref={form} onSubmit={submit}>
        {(error ?? step.problem) && <Note kind="bad">{error ?? step.problem}</Note>}
        {field('new_code', `Code sent to ${step.email}`)}
        {!step.first && field('old_code', 'Code sent to your old address', step.backup ? `Can’t open ${me.email}? Type a backup code here` : me.email ?? undefined)}
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={save.isPending}>Change email</Button></div>
      </form>
    </Dialog>
  )
}
