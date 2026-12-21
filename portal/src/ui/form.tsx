import { useState, type FormEvent, type ReactNode } from 'react'
import { ApiError } from '../lib/api'
import { Area, Button, Check, Dialog, Input, Note, Select } from './kit'

export type Values = Record<string, string | boolean>
export interface FieldSpec {
  name: string
  label: string
  type?: 'text' | 'number' | 'date' | 'email' | 'tel' | 'select' | 'area' | 'check'
  value?: string | number | boolean | null
  options?: [string | number, string][]
  hint?: ReactNode
  required?: boolean
  min?: number
  max?: number
  step?: number | 'any'
  maxLength?: number
  half?: boolean // two of these share a row
  show?: (v: Values) => boolean
}
interface Props {
  title: string
  fields: FieldSpec[] | ((v: Values) => FieldSpec[])
  save?: string
  intro?: ReactNode
  onSave: (v: Values) => Promise<unknown>
  onClose: () => void
  before?: ReactNode // above the fields
}

/** A window with a form. It closes when saving worked, and shows the server's reason when it didn't. */
export function FormDialog({ title, fields, save = 'Save', intro, onSave, onClose, before }: Props) {
  const list = (v: Values) => (typeof fields === 'function' ? fields(v) : fields)
  const [values, setValues] = useState<Values>(() =>
    Object.fromEntries(list({}).map((f) => [f.name, f.type === 'check' ? !!f.value : String(f.value ?? '')])),
  )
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

  return (
    <Dialog title={title} onClose={onClose}>
      <form onSubmit={submit}>
        {intro && <p className="mute intro">{intro}</p>}
        {before}
        <div className="form-grid">
          {list(values).filter((f) => f.show?.(values) ?? true).map((f) => {
            const text = String(values[f.name] ?? '')
            const common = { label: f.label, hint: f.hint, required: f.required, value: text }
            return (
              <div key={f.name} className={f.half ? 'half' : undefined}>
                {f.type === 'check' ? (
                  <Check label={f.label} checked={!!values[f.name]} onChange={(e) => set(f.name, e.target.checked)} />
                ) : f.type === 'select' ? (
                  <Select {...common} onChange={(e) => set(f.name, e.target.value)}>
                    {f.options!.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
                  </Select>
                ) : f.type === 'area' ? (
                  <Area {...common} maxLength={f.maxLength} onChange={(e) => set(f.name, e.target.value)} />
                ) : (
                  <Input {...common} type={f.type ?? 'text'} min={f.min} max={f.max} maxLength={f.maxLength}
                    step={f.type === 'number' ? (f.step ?? 'any') : undefined} onChange={(e) => set(f.name, e.target.value)} />
                )}
              </div>
            )
          })}
        </div>
        {error && <Note kind="bad">{error.message}</Note>}
        <div className="dialog-actions">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" kind="main" busy={busy}>{save}</Button>
        </div>
      </form>
    </Dialog>
  )
}

/** '' -> null, for optional fields */
export const orNull = (v: string | boolean | undefined) => (v === '' || v === undefined ? null : v)
export const numOrNull = (v: string | boolean | undefined) => (v === '' || v === undefined ? null : Number(v))
