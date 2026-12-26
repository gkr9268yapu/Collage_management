import { useState, type FormEvent, type ReactNode } from 'react'
import type { ApiError } from '../lib/api'
import { useBrand } from '../lib/brand'
import { useAuth } from '../lib/session'
import type { StepOut } from '../lib/types'
import { Logo } from '../shell/Shell'
import { Icon } from '../ui/icons'
import { Button, Note } from '../ui/kit'
import { LoginStep } from './LoginStep'

/** The campus photo with the college's name on the left, a form on the right. */
export function LoginFrame({ children }: { children: ReactNode }) {
  const b = useBrand()
  return (
    <div className="login on-paper">
      <section className="campus" style={b.photo ? { backgroundImage: `url(${b.photo})` } : undefined}>
        <div className="campus-shade" />
        <svg className="wave" viewBox="0 0 1000 300" preserveAspectRatio="none" aria-hidden="true">
          <path className="w1" d="M0 20C180 150 420 170 760 300H0z" />
          <path className="w2" d="M0 90C240 110 560 190 800 300H0z" />
        </svg>
        <div className="campus-text">
          <div className="campus-logo">
            <Logo light height={62} />
            <p>{b.full_name}</p>
          </div>
          <div>
            <h1>Welcome <span>Back!</span></h1>
            {b.motto && <p className="motto">{b.motto}</p>}
          </div>
          {b.tagline && <div className="tagline"><Icon name="cap" size={58} /><p>{b.tagline}</p></div>}
        </div>
      </section>
      <main className="login-side">
        <i className="deco a" /><i className="deco b" />
        <div className="login-box">{children}</div>
        <Skyline />
      </main>
    </div>
  )
}

const Skyline = () => (
  <svg className="skyline" viewBox="0 0 560 130" aria-hidden="true">
    <path d="M0 122h560v8H0zM34 122V96h8v26zM38 74a16 16 0 1 0 0 32 16 16 0 0 0 0-32zM80 122l-14-18h8l-9-14h8l-8-16 15-26 15 26-8 16h8l-9 14h8z" />
    <path d="M104 78h50l8-6 8 6h28v44h-94zM204 70h46l10-7 10 7h38v52H204zM346 62h128v60H346zM490 122V46l10-6V22l8-16 8 16v18l10 6v76z" />
    <path className="holes" d="M112 88h8v9h-8zm16 0h8v9h-8zm16 0h8v9h-8zm26 0h8v9h-8zm14 0h8v9h-8zM112 104h8v9h-8zm16 0h8v9h-8zm42 0h8v9h-8zm14 0h8v9h-8zM214 80h9v11h-9zm17 0h9v11h-9zm34 0h9v11h-9zm17 0h9v11h-9zM214 99h9v11h-9zm17 0h9v11h-9zm34 0h9v11h-9zm17 0h9v11h-9zM358 74h13v14h-13zm22 0h13v14h-13zm22 0h13v14h-13zm22 0h13v14h-13zm22 0h13v14h-13zM358 98h13v14h-13zm22 0h13v14h-13zm44 0h13v14h-13zm22 0h13v14h-13zM503 54h10v12h-10zm0 22h10v12h-10zm0 22h10v12h-10z" />
  </svg>
)

export function PasswordField({ label, value, onChange, name, hint }: { label: string; value: string; onChange: (v: string) => void; name: string; hint?: string }) {
  const [shown, setShown] = useState(false)
  return (
    <label className="login-field">
      <span>{label}</span>
      <div className="login-input">
        <Icon name="lock" size={22} />
        <input type={shown ? 'text' : 'password'} autoComplete={name} value={value} onChange={(e) => onChange(e.target.value)} required maxLength={128} />
        <button type="button" onClick={() => setShown(!shown)} aria-label={shown ? 'Hide password' : 'Show password'}>{shown ? 'Hide' : 'Show'}</button>
      </div>
      {hint && <small>{hint}</small>}
    </label>
  )
}

export function LoginPage() {
  const { login, ended, problem } = useAuth()
  const [id, setId] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [step, setStep] = useState<StepOut | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setStep(await login(id.trim(), password))
    } catch (err) {
      setError((err as ApiError).message)
      setBusy(false)
    }
  }

  if (step) return <LoginStep start={step} onBack={(why) => { setStep(null); setPassword(''); setBusy(false); setError(why) }} />
  return (
    <LoginFrame>
      <form onSubmit={submit}>
        <Logo height={70} paper />
        <h2>Log In</h2>
        {(error ?? problem) ? <Note kind="bad">{error ?? problem}</Note> : ended && <Note>Your login has ended. Please log in again.</Note>}
        <label className="login-field">
          <span>Student or Staff ID</span>
          <div className="login-input">
            <Icon name="user" size={22} />
            <input value={id} onChange={(e) => setId(e.target.value)} autoComplete="username" autoCapitalize="none" spellCheck={false} required maxLength={50} autoFocus />
          </div>
        </label>
        <PasswordField label="Password" name="current-password" value={password} onChange={setPassword} />
        <Button type="submit" kind="main" icon="login" busy={busy} className="login-btn">Log in</Button>
        <p className="forgot"><Icon name="info" size={22} />Forgot your password? The college office can give you a new temporary one.</p>
        <p className="policy"><a href="/privacy" target="_blank" rel="noreferrer">Privacy Policy</a></p>
      </form>
    </LoginFrame>
  )
}

export function PasswordForm({ first, onDone }: { first?: boolean; onDone?: () => void }) {
  const { changePassword } = useAuth()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [again, setAgain] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (next.length < 8) return setError('The new password needs at least 8 characters.')
    if (next !== again) return setError('The two new passwords are not the same.')
    setBusy(true)
    setError(null)
    try {
      await changePassword(current, next)
      onDone?.()
    } catch (err) {
      setError((err as ApiError).message)
      setBusy(false)
    }
  }
  return (
    <form onSubmit={submit} className="password-form">
      {error && <Note kind="bad">{error}</Note>}
      <PasswordField label={first ? 'Temporary password' : 'Current password'} name="current-password" value={current} onChange={setCurrent} />
      <PasswordField label="New password" name="new-password" value={next} onChange={setNext} hint="At least 8 characters" />
      <PasswordField label="New password again" name="new-password" value={again} onChange={setAgain} />
      <Button type="submit" kind="main" busy={busy} className="login-btn">Save new password</Button>
    </form>
  )
}

/** After the first login with a temporary password. */
export function FirstPasswordPage() {
  const { logout } = useAuth()
  return (
    <LoginFrame>
      <Logo height={70} paper />
      <h2>Choose your password</h2>
      <p className="mute">You logged in with a temporary password. Choose your own to continue.</p>
      <PasswordForm first />
      <p className="policy"><button type="button" className="link" onClick={() => void logout().catch(() => {})}>Log out</button></p>
    </LoginFrame>
  )
}
