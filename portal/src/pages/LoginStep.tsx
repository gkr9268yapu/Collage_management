/** The second step of the login: a code by email on a new device (founder, management, admin and HR). */
import { useEffect, useState, type FormEvent } from 'react'
import { api, ApiError, saveBlob } from '../lib/api'
import { useAuth } from '../lib/session'
import type { StepOut } from '../lib/types'
import { Logo } from '../shell/Shell'
import { useToast } from '../ui/feedback'
import { Icon } from '../ui/icons'
import { Button, Note } from '../ui/kit'
import { LoginFrame } from './Login'

/** Seconds until a new code can be sent. */
export function useCountdown(step: StepOut) {
  const [left, setLeft] = useState(step.wait_seconds)
  useEffect(() => {
    const until = Date.now() + step.wait_seconds * 1000
    const tick = () => setLeft(Math.max(0, Math.ceil((until - Date.now()) / 1000)))
    tick()
    const t = setInterval(tick, 500)
    return () => clearInterval(t)
  }, [step])
  return left
}

export function LoginStep({ start, onBack }: { start: StepOut; onBack: (why: string | null) => void }) {
  const { finishLogin } = useAuth()
  const [step, setStep] = useState(start)
  const [typing, setTyping] = useState(start.needs_email) // the email address
  const [backup, setBackup] = useState(false)
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)
  const wait = useCountdown(step)

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setError(null)
    setSent(false)
    try {
      await work()
    } catch (e) {
      const err = e as ApiError
      if (err.status === 410) return onBack(err.message) // too late, or too many wrong codes
      setError(err.message)
    }
    setBusy(false)
  }
  const ask = (path: string, more: object = {}) => run(async () => {
    const next = await api<StepOut>(path, { json: { ticket: step.ticket, ...more } })
    setStep(next)
    setTyping(false)
    setCode('')
    setSent(!next.problem && path.endsWith('resend'))
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    void (typing ? ask('/auth/step/email', { email: email.trim() }) : run(() => finishLogin(step.ticket, code)))
  }
  const again = () => { setError(null); setSent(false); setCode('') }
  const why = error ?? (backup || typing ? null : step.problem)
  return (
    <LoginFrame>
      <form onSubmit={submit} key={typing ? 'email' : backup ? 'backup' : 'code'}>
        <Logo height={70} paper />
        <h2>{typing ? 'Confirm your email' : backup ? 'Backup code' : 'Check your email'}</h2>
        {typing ? <p className="step-text">Your account can change important things, so a new device needs a code by email. Type an email address that only you can open.</p>
          : backup ? <p className="step-text">Type one of the backup codes you saved at your first login. Each one works once.</p>
          : step.problem === null ? <p className="step-text">{step.first ? 'We confirm once that this is your address.' : 'This device is new for your account.'} We sent a code with 6 numbers to <b>{step.email}</b>. It works for {step.minutes} minutes.</p>
          : <p className="step-text">The code goes to <b>{step.email}</b>.</p>}
        {why && <Note kind="bad">{why}</Note>}
        {sent && !why && <p className="sent" role="status">We sent a new code.</p>}
        {typing ? (
          <label className="login-field">
            <span>Email address</span>
            <div className="login-input"><Icon name="send" size={22} />
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required maxLength={255} autoFocus /></div>
          </label>
        ) : (
          <label className="login-field">
            <span>{backup ? 'Backup code' : 'Code'}</span>
            <div className="login-input code"><Icon name="key" size={22} />
              <input value={code} onChange={(e) => setCode(e.target.value)} autoComplete="one-time-code" inputMode={backup ? 'text' : 'numeric'} autoCapitalize="characters" spellCheck={false}
                placeholder={backup ? 'ABCD-1234' : '000000'} required minLength={6} maxLength={12} autoFocus /></div>
          </label>
        )}
        <Button type="submit" kind="main" busy={busy} className="login-btn">{typing ? 'Send the code' : 'Log in'}</Button>
        <div className="step-more">
          {!typing && !backup && <button type="button" className="link" disabled={busy || wait > 0} onClick={() => void ask('/auth/step/resend')}>{wait > 0 ? `Send a new code in ${wait} s` : 'Send a new code'}</button>}
          {!typing && step.may_change_email && <button type="button" className="link" onClick={() => { again(); setEmail(step.email ?? ''); setTyping(true) }}>Another email address</button>}
          {!typing && step.backup && <button type="button" className="link" onClick={() => { again(); setBackup(!backup) }}>{backup ? 'Use a code by email' : 'Use a backup code'}</button>}
          <button type="button" className="link" onClick={() => onBack(null)}>Start again</button>
        </div>
        {!typing && !backup && <p className="forgot"><Icon name="info" size={22} />{step.first ? 'No email? Look in the spam folder too.' : 'No email, or no backup code? The person who gave you your access can help.'}</p>}
      </form>
    </LoginFrame>
  )
}

/** Ten codes, with buttons to keep them. */
export function BackupCodes({ codes }: { codes: string[] }) {
  const toast = useToast()
  const text = codes.join('\r\n')
  const copy = () => navigator.clipboard
    ? navigator.clipboard.writeText(text).then(() => toast('Copied'), () => toast('Copying did not work. Save the file instead.', 'bad'))
    : toast('Copying needs https. Save the file instead.', 'bad')
  return (
    <>
      <ol className="backup-codes" aria-label="Backup codes">{codes.map((c) => <li key={c}>{c}</li>)}</ol>
      <div className="actions left no-print">
        <Button small icon="save" onClick={() => saveBlob(new Blob([`Backup codes. Each one works once.\r\n\r\n${text}\r\n`], { type: 'text/plain' }), 'backup-codes.txt')}>Save as a file</Button>
        <Button small onClick={() => window.print()}>Print</Button>
        <Button small onClick={copy}>Copy</Button>
      </div>
    </>
  )
}

/** After the first login with a code. They are shown only here. */
export function BackupCodesPage() {
  const { newCodes, codesSaved } = useAuth()
  return (
    <LoginFrame>
      <Logo height={70} paper />
      <h2>Your backup codes</h2>
      <p className="step-text">When you can’t open your email, one of these codes lets you in. Each one works once. Keep them somewhere safe, not on this device only. <b>They are shown only now.</b></p>
      <BackupCodes codes={newCodes!} />
      <Button kind="main" className="login-btn no-print" onClick={codesSaved}>I saved them</Button>
    </LoginFrame>
  )
}
