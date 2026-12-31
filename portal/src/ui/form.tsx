import { useState, type FormEvent, type ReactNode } from 'react'
import { ApiError } from '../lib/api'
import { Area, Button, Check, Dialog, Input, Note, Select } from './kit'

export type Values = Record<string, string | boolean>
export interface FieldSpec {
  name: string
  label: string
  type?: 'text' | 'number' | 'date' | 'time' | 'email' | 'tel' | 'password' | 'select' | 'area' | 'check' | 'weekdays'
  value?: string | number | boolean | null
  options?: [string | number, string][]
  hint?: ReactNode
  required?: boolean
  min?: number
  max?: number | string // a date: 2026-12-31
  step?: number | 'any'
  maxLength?: number
  half?: boolean // two of these share a row
  disabled?: boolean
  show?: (v: Values) => boolean
  clears?: string // changing this one empties that one
}
/** Fields under a title that opens and closes, for a long form. */
export interface FieldGroup {
  title: string
  fields: FieldSpec[]
}
interface Props {
  title: string
  fields: FieldSpec[] | ((v: Values) => FieldSpec[])
  save?: string
  intro?: ReactNode
  onSave: (v: Values) => Promise<unknown>
  onClose: () => void
  before?: ReactNode // above the fields
  groups?: FieldGroup[] | ((v: Values) => FieldGroup[]) // below the fields
}

/** A window with a form. It closes when saving worked, and shows the server's reason when it didn't. */
export function FormDialog({ title, fields, save = 'Save', intro, onSave, onClose, before, groups: below = [] }: Props) {
  const list = (v: Values) => (typeof fields === 'function' ? fields(v) : fields)
  const parts = (v: Values) => (typeof below === 'function' ? below(v) : below)
  const [values, setValues] = useState<Values>(() =>
    Object.fromEntries([...list({}), ...parts({}).flatMap((g) => g.fields)].map((f) => [f.name, f.type === 'check' ? !!f.value : String(f.value ?? '')])),
  )
  const groups = parts(values)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const set = (name: string, v: string | boolean) => setValues((old) => ({ ...old, [name]: v }))

  async function submit(e: FormEvent) {
    e.preventDefault()
    e.stopPropagation()
    setBusy(true)
    setError(null)
    try {
      await onSave(Object.fromEntries(Object.entries(values).map(([k, v]) => [k, typeof v === 'string' ? v.trim() : v])))
      onClose()
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError((err as Error).message, 0))
      setBusy(false)
    }
  }

  const boxes = (all: FieldSpec[]) => (
    <div className="form-grid">
      {all.filter((f) => f.show?.(values) ?? true).map((f) => {
        const text = String(values[f.name] ?? '')
        const common = { label: f.label, hint: f.hint, required: f.required, disabled: f.disabled, value: text }
        return (
          <div key={f.name} className={f.half ? 'half' : undefined}>
            {f.type === 'check' ? (
              <Check label={f.label} checked={!!values[f.name]} onChange={(e) => set(f.name, e.target.checked)} />
            ) : f.type === 'select' ? (
              <Select {...common} onChange={(e) => { set(f.name, e.target.value); if (f.clears) set(f.clears, '') }}>
                {f.options!.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
              </Select>
            ) : f.type === 'weekdays' ? (
              <Weekdays label={f.label} hint={f.hint} value={text} onChange={(v) => set(f.name, v)} />
            ) : f.type === 'area' ? (
              <Area {...common} maxLength={f.maxLength} onChange={(e) => set(f.name, e.target.value)} />
            ) : (
              <Input {...common} type={f.type ?? 'text'} autoComplete={f.type === 'password' ? 'current-password' : undefined} min={f.min} max={f.max} maxLength={f.maxLength}
                step={f.type === 'number' ? (f.step ?? 'any') : undefined} onChange={(e) => set(f.name, e.target.value)} />
            )}
          </div>
        )
      })}
    </div>
  )
  const filled = (g: FieldGroup) => g.fields.filter((f) => values[f.name]).length

  return (
    <Dialog title={title} onClose={onClose} wide={groups.length > 0}>
      {/* a wrong box in a closed group: open it, so the browser can show it */}
      <form onSubmit={submit} className={groups.length > 0 ? 'long-form' : undefined} onInvalidCapture={(e) => { const g = (e.target as HTMLElement).closest('details'); if (g) g.open = true }}>
        {intro && <p className="mute intro">{intro}</p>}
        {before}
        {boxes(list(values))}
        {groups.map((g) => (
          <details key={g.title} className="form-group">
            <summary><b>{g.title}</b><span className="mute">{filled(g) ? `${filled(g)} of ${g.fields.length} filled in` : 'empty'}</span></summary>
            {boxes(g.fields)}
          </details>
        ))}
        {error && <Note kind="bad">{error.message}</Note>}
        <div className="dialog-actions">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" kind="main" busy={busy}>{save}</Button>
        </div>
      </form>
    </Dialog>
  )
}

const WEEK = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
/** Seven buttons. The value is "1,2,5" (Monday is 1); empty = none chosen. */
function Weekdays({ label, hint, value, onChange }: { label: string; hint?: ReactNode; value: string; onChange: (v: string) => void }) {
  const on = value.split(',').filter(Boolean).map(Number)
  return (
    <fieldset className="weekdays">
      <legend>{label}</legend>
      <div className="chips">{[7, 1, 2, 3, 4, 5, 6].map((d) => (
        <button key={d} type="button" className={on.includes(d) ? 'chip on' : 'chip'} aria-pressed={on.includes(d)} onClick={() => onChange((on.includes(d) ? on.filter((x) => x !== d) : [...on, d]).sort().join(','))}>{WEEK[d - 1]}</button>
      ))}</div>
      {hint && <small>{hint}</small>}
    </fieldset>
  )
}

/** '' -> null, for optional fields */
export const orNull = (v: string | boolean | undefined) => (v === '' || v === undefined ? null : v)
export const numOrNull = (v: string | boolean | undefined) => (v === '' || v === undefined ? null : Number(v))
