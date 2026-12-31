/** The small parts every page is made of. */
import type { UseQueryResult } from '@tanstack/react-query'
import { useQuery } from '@tanstack/react-query'
import {
  useEffect, useId, useRef, useState,
  type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes,
} from 'react'
import { Link, NavLink } from 'react-router-dom'
import { blob, type ApiError } from '../lib/api'
import { STATUS, initials } from '../lib/format'
import { Icon, rem, type IconName } from './icons'

const cx = (...names: (string | false | null | undefined)[]) => names.filter(Boolean).join(' ')

// ---------- buttons ----------
type Kind = 'plain' | 'main' | 'act' | 'danger' | 'quiet'
interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  kind?: Kind
  icon?: IconName
  busy?: boolean
  small?: boolean
}
export function Button({ kind = 'plain', icon, busy, small, children, className, disabled, type = 'button', ...rest }: ButtonProps) {
  return (
    <button {...rest} type={type} disabled={disabled || busy} aria-busy={busy || undefined} className={cx('btn', kind, small && 'small', className)}>
      {busy ? <span className="spin" /> : icon && <Icon name={icon} size={small ? 17 : 19} />}
      {children}
    </button>
  )
}
export const LinkButton = ({ to, kind = 'plain', icon, small, children }: { to: string; kind?: Kind; icon?: IconName; small?: boolean; children: ReactNode }) => (
  <Link to={to} className={cx('btn', kind, small && 'small')}>
    {icon && <Icon name={icon} size={small ? 17 : 19} />}
    {children}
  </Link>
)
export const IconButton = ({ icon, label, ...rest }: { icon: IconName; label: string } & ButtonHTMLAttributes<HTMLButtonElement>) => (
  <button type="button" {...rest} className={cx('icon-btn', rest.className)} aria-label={label} title={label}>
    <Icon name={icon} />
  </button>
)

// ---------- page ----------
export function PageHead({ title, sub, crumb, children }: { title: ReactNode; sub?: ReactNode; crumb?: ReactNode; children?: ReactNode }) {
  return (
    <header className="page-head">
      <div className="page-title">
        {crumb && <div className="crumb">{crumb}</div>}
        <h1>{title}</h1>
        {sub && <p className="mute">{sub}</p>}
      </div>
      {children && <div className="actions">{children}</div>}
    </header>
  )
}
export const Back = ({ to, children }: { to: string; children: ReactNode }) => (
  <Link to={to} className="back">
    <Icon name="left" size={16} />
    {children}
  </Link>
)
export const Empty = ({ children, action }: { children: ReactNode; action?: ReactNode }) => (
  <div className="empty">
    <p>{children}</p>
    {action}
  </div>
)
export const Note = ({ children, kind = 'info' }: { children: ReactNode; kind?: 'info' | 'good' | 'warn' | 'bad' }) => (
  <div className={`note ${kind}`} role={kind === 'bad' ? 'alert' : undefined}>
    <Icon name={kind === 'good' ? 'approve' : 'info'} />
    <div>{children}</div>
  </div>
)

/** Shows a read: loading, the problem with "Try again", or the data. */
export function Load<T>({ q, children, lines = 5 }: { q: UseQueryResult<T, ApiError>; children: (data: T) => ReactNode; lines?: number }) {
  if (q.data !== undefined) return <>{children(q.data)}</>
  if (q.error)
    return (
      <Empty action={q.error.status !== 403 && q.error.status !== 404 && <Button onClick={() => q.refetch()}>Try again</Button>}>
        {q.error.message}
      </Empty>
    )
  return (
    <div className="loading" role="status" aria-label="Loading">
      {Array.from({ length: lines }, (_, i) => (
        <i key={i} />
      ))}
    </div>
  )
}

export function Tabs({ items }: { items: { to: string; label: ReactNode; end?: boolean }[] }) {
  return (
    <nav className="tabs">
      {items.map((t) => (
        <NavLink key={t.to} to={t.to} end={t.end ?? true}>
          {t.label}
        </NavLink>
      ))}
    </nav>
  )
}
export function TabButtons<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: [T, ReactNode][] }) {
  return (
    <div className="tabs" role="tablist">
      {items.map(([v, label]) => (
        <button key={v} type="button" role="tab" aria-selected={v === value} className={v === value ? 'active' : ''} onClick={() => onChange(v)}>
          {label}
        </button>
      ))}
    </div>
  )
}

// ---------- small things ----------
export const Tag = ({ children, kind = '' }: { children: ReactNode; kind?: '' | 'good' | 'warn' | 'bad' | 'grey' }) => (
  <span className={`tag ${kind}`}>{children}</span>
)
const STATUS_KIND = { missing: 'grey', submitted: '', late: 'warn', graded: 'good' } as const
export const Status = ({ value }: { value: keyof typeof STATUS_KIND }) => <Tag kind={STATUS_KIND[value]}>{STATUS[value]}</Tag>
export const Bar = ({ percent, color }: { percent: number; color?: string }) => (
  <div className="bar" aria-hidden="true">
    <i style={{ width: `${Math.max(0, Math.min(100, percent))}%`, background: color ?? (percent < 60 ? 'var(--bad)' : percent < 85 ? 'var(--amber)' : 'var(--ok)') }} />
  </div>
)
export const Mark = ({ value }: { value: 'P' | 'LP' | 'A' | null }) =>
  value ? <span className={`dot ${value}`}>{value}</span> : <span className="dot none">·</span>

/** A picture that needs the login. Kept in memory while it is on a page. */
export function useBlobUrl(path: string | null) {
  const q = useQuery<Awaited<ReturnType<typeof blob>>, ApiError>({
    queryKey: ['blob', path],
    queryFn: () => blob(path!),
    enabled: path !== null,
    staleTime: Infinity,
    retry: false,
  })
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    if (!q.data) return setUrl(null)
    const u = URL.createObjectURL(q.data.blob)
    setUrl(u)
    return () => URL.revokeObjectURL(u)
  }, [q.data])
  return { url, error: q.error, data: q.data?.blob, pages: q.data?.pages }
}
export function Avatar({ person, size = 36 }: { person: { id: number; full_name: string; photo_id?: number | null }; size?: number }) {
  const { url } = useBlobUrl(person.photo_id ? `/users/${person.id}/photo?v=${person.photo_id}` : null)
  return (
    <span className="avatar" style={{ width: rem(size), height: rem(size), fontSize: `max(11px, ${rem(size * 0.38)})` }} aria-hidden="true">
      {url ? <img src={url} alt="" /> : initials(person.full_name)}
    </span>
  )
}
export const Person = ({ person, sub, to }: { person: { id: number; full_name: string; photo_id?: number | null }; sub?: ReactNode; to?: string }) => (
  <div className="person">
    <Avatar person={person} size={34} />
    <div>
      {to ? <Link to={to}>{person.full_name}</Link> : <b>{person.full_name}</b>}
      {sub && <small>{sub}</small>}
    </div>
  </div>
)

/** Closes a small window (a menu) with Escape or a click outside. */
export function useAway(open: boolean, close: () => void) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const click = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && close()
    const key = (e: KeyboardEvent) => e.key === 'Escape' && close()
    document.addEventListener('mousedown', click)
    document.addEventListener('keydown', key)
    return () => {
      document.removeEventListener('mousedown', click)
      document.removeEventListener('keydown', key)
    }
  })
  return ref
}

// ---------- forms ----------
interface Wrap {
  label: ReactNode
  hint?: ReactNode
  error?: string | null
}
/** What every box gets: its id, and the hint or the problem below it, so a screen reader reads that too. */
type Box = { id: string; 'aria-describedby'?: string; 'aria-invalid'?: true }
function Field({ label, hint, error, children }: Wrap & { children: (box: Box) => ReactNode }) {
  const id = useId(), below = `${id}-below`
  return (
    <div className={error ? 'field wrong' : 'field'}>
      <label htmlFor={id}>{label}</label>
      {children({ id, 'aria-describedby': error || hint ? below : undefined, 'aria-invalid': error ? true : undefined })}
      {error ? <small id={below} className="error" role="alert">{error}</small> : hint && <small id={below}>{hint}</small>}
    </div>
  )
}
export const Input = ({ label, hint, error, ...rest }: Wrap & InputHTMLAttributes<HTMLInputElement>) => (
  <Field label={label} hint={hint} error={error}>{(box) => <input {...box} {...rest} />}</Field>
)
export const Area = ({ label, hint, error, ...rest }: Wrap & TextareaHTMLAttributes<HTMLTextAreaElement>) => (
  <Field label={label} hint={hint} error={error}>{(box) => <textarea {...box} rows={4} {...rest} />}</Field>
)
export const Select = ({ label, hint, error, children, ...rest }: Wrap & SelectHTMLAttributes<HTMLSelectElement>) => (
  <Field label={label} hint={hint} error={error}>{(box) => <select {...box} {...rest}>{children}</select>}</Field>
)
export const Check = ({ label, ...rest }: { label: ReactNode } & InputHTMLAttributes<HTMLInputElement>) => (
  <label className="check">
    <input type="checkbox" {...rest} />
    <span>{label}</span>
  </label>
)
/** A filter above a list: "Program: BIT". */
export const Filter = ({ label, children, ...rest }: { label: string } & SelectHTMLAttributes<HTMLSelectElement>) => (
  <label className="filter">
    <span>{label}</span>
    <select {...rest}>{children}</select>
  </label>
)
export function SearchBox({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return (
    <label className="search-box">
      <Icon name="search" size={18} />
      <input type="search" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder} />
    </label>
  )
}
/** The value a moment after typing stops (so not every letter asks the server). */
export function useSettled<T>(value: T, ms = 250): T {
  const [settled, set] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => set(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return settled
}

// ---------- dialog ----------
export function Dialog({ title, onClose, children, wide, narrow }: { title: ReactNode; onClose: () => void; children: ReactNode; wide?: boolean; narrow?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const d = ref.current!
    if (!d.open) d.showModal()
    return () => d.close()
  }, [])
  return (
    <dialog ref={ref} className={cx('dialog', wide && 'wide', narrow && 'narrow')} aria-labelledby={id}
      onCancel={(e) => { if (e.target === e.currentTarget) { e.preventDefault(); onClose() } }}>
      <div className="dialog-head">
        <h2 id={id}>{title}</h2>
        <IconButton icon="x" label="Close" onClick={onClose} />
      </div>
      {children}
    </dialog>
  )
}

/** Files: the button opens the computer's file window. */
export function FileButton({ onFiles, accept, multiple, ...rest }: { onFiles: (f: File[]) => void; accept?: string; multiple?: boolean } & Omit<ButtonProps, 'onClick'>) {
  const ref = useRef<HTMLInputElement>(null)
  return (
    <>
      <Button {...rest} onClick={() => ref.current!.click()} />
      <input ref={ref} type="file" hidden accept={accept} multiple={multiple}
        onChange={(e) => {
          const files = [...(e.target.files ?? [])]
          e.target.value = '' // the same file can be chosen again
          if (files.length) onFiles(files)
        }} />
    </>
  )
}
