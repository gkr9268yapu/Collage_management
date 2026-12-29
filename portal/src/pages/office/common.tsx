/** What the pages from the first question to the login share (Stage 14). */
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ApiError } from '../../lib/api'
import type { ApplicantChoices, StepsOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FormDialog, orNull, type FieldSpec, type Values } from '../../ui/form'
import { Button, Filter } from '../../ui/kit'

/** Why somebody does not come. */
export const WHY = { other_college: 'Goes to another college', too_expensive: 'Too expensive', too_far: 'Too far away', other: 'Another reason' }
export const PAGE = 50

/** What is chosen on a page stands in its address, so the back button and a reload keep it. */
export function useChosen() {
  const [params, setParams] = useSearchParams()
  const choose = (more: Record<string, string | number | null>) => setParams((old) => {
    for (const [k, v] of Object.entries(more)) if (v === null || v === '') old.delete(k); else old.set(k, String(v))
    return old
  }, { replace: true })
  return { get: (key: string) => params.get(key) ?? '', open: Number(params.get('open')) || null, page: Number(params.get('page')) || 0, choose }
}

export const Phone = ({ n }: { n: string | null }) => n
  ? <a className="nowrap" href={`tel:${n.replace(/[^\d+]/g, '')}`} onClick={(e) => e.stopPropagation()}>{n}</a>
  : <span className="mute">No number</span>

export function Pages({ page, total, onPage }: { page: number; total: number; onPage: (page: number) => void }) {
  if (total <= PAGE) return null
  return (
    <div className="pages">
      <Button small icon="left" disabled={page === 0} onClick={() => onPage(page - 1)}>Before</Button>
      <span className="mute">{page * PAGE + 1} to {Math.min(total, (page + 1) * PAGE)} of {total}</span>
      <Button small disabled={(page + 1) * PAGE >= total} onClick={() => onPage(page + 1)}>Next</Button>
    </div>
  )
}

type Step = 'asked' | 'applied' | 'accepted' | 'enrolled'
/** The way of a person in four numbers. The step of this page is highlighted. */
export function Steps({ s, own }: { s: StepsOut; own: Step }) {
  const all: [Step, string, string][] = [
    ['asked', 'Asked', `${s.open} not applied yet`], ['applied', 'Applied', `${s.waiting} waiting`],
    ['accepted', 'Accepted', `${s.no_section} without a section`], ['enrolled', 'Enrolled', `${s.no_login} without a login`],
  ]
  return (
    <ol className="steps" aria-label="All steps">
      {all.map(([key, name, line]) => (
        <li key={key} className={key === own ? 'own' : ''}><span>{name}</span><b>{s[key]}</b><small>{line}</small></li>
      ))}
    </ol>
  )
}

/** The two filters of Inquiries and Applications. "All sessions" from the start, so that nobody is hidden. */
export function StepFilters({ choices, program, session, onChange }: {
  choices: ApplicantChoices | undefined; program: string; session: string; onChange: (more: { program?: string; session?: string }) => void
}) {
  return (
    <>
      <Filter label="Program" value={program} onChange={(e) => onChange({ program: e.target.value })}>
        <option value="">All programs</option>{choices?.programs.map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
      </Filter>
      <Filter label="Session" value={session} onChange={(e) => onChange({ session: e.target.value })}>
        <option value="">All sessions</option>{choices?.sessions.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
      </Filter>
    </>
  )
}

export const programOptions = (c: ApplicantChoices, now?: { id: number; name: string }): FieldSpec['options'] =>
  [['', 'Choose a program'], ...c.programs.map((p): [number, string] => [p.id, `${p.code}, ${p.name}`]), ...(now && !c.programs.some((p) => p.id === now.id) ? [[now.id, now.name] as [number, string]] : [])]
/** Sessions that are not over; the one that is saved already stays in the list. */
export const sessionOptions = (c: ApplicantChoices, now?: number | null): FieldSpec['options'] =>
  [['', 'Not known yet'], ...c.sessions.filter((s) => s.open || s.id === now).map((s): [number, string] => [s.id, s.name])]

/** Saves a person. Somebody with the same phone number is there already: asks, because it can be a brother or a sister. */
export function useSamePhone() {
  const confirm = useConfirm()
  return async <R,>(send: (samePhoneOk: boolean) => Promise<R>): Promise<R> => {
    try {
      return await send(false)
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.message.endsWith('has the same phone number')
        && await confirm({ title: 'The same phone number', text: `${e.message}. Is this another person, for example a brother or a sister?`, yes: 'Another person' })) return send(true)
      throw e
    }
  }
}

type Known = { full_name: string; phone: string; program_id: number; program: string; gender?: string | null; province?: string | null; district?: string | null; academic_session_id: number | null; wish: string | null }
/** Name, phone, program and the other things both departments write down. `more`: fields of one page only. */
export function PersonForm({ title, save = 'Save', choices: c, person: p, intro, more = [], onSave, onClose }: {
  title: string; save?: string; choices: ApplicantChoices; person?: Known; intro?: string; more?: FieldSpec[]
  onSave: (person: object, v: Values) => Promise<unknown>; onClose: () => void
}) {
  const [first] = useState(() => p ? p.academic_session_id : c.next_session_id)
  const fields = (v: Values): FieldSpec[] => {
    const province = String(v.province ?? p?.province ?? '')
    return [
      { name: 'name', label: 'Full name', value: p?.full_name, required: true, maxLength: 150, half: true },
      { name: 'phone', label: 'Phone', type: 'tel', value: p?.phone, required: true, maxLength: 30, half: true },
      { name: 'program', label: 'Program', type: 'select', value: p?.program_id, required: true, half: true, options: programOptions(c, p && { id: p.program_id, name: p.program }) },
      { name: 'session', label: 'Wants to start in', type: 'select', value: first, half: true, options: sessionOptions(c, p?.academic_session_id) },
      { name: 'gender', label: 'Gender', type: 'select', value: p?.gender, half: true, options: [['', 'Not known'], ['Female', 'Female'], ['Male', 'Male'], ['Other', 'Other']] },
      { name: 'wish', label: 'Wish (optional)', value: p?.wish, maxLength: 200, half: true, hint: 'For example: morning classes' },
      { name: 'province', label: 'Province', type: 'select', value: p?.province, half: true, clears: 'district', options: [['', 'Not known'], ...Object.keys(c.provinces).map((x): [string, string] => [x, x])] },
      { name: 'district', label: 'District', type: 'select', value: p?.district, half: true, options: [['', province ? 'Not known' : 'Choose the province first'], ...(c.provinces[province] ?? []).map((x): [string, string] => [x, x])] },
      ...more,
    ]
  }
  return (
    <FormDialog title={title} save={save} intro={intro} fields={fields} onClose={onClose}
      onSave={(v) => onSave({
        full_name: v.name, phone: v.phone, program_id: Number(v.program), academic_session_id: v.session ? Number(v.session) : null,
        gender: orNull(v.gender), province: orNull(v.province), district: orNull(v.district), wish: orNull(v.wish),
      }, v)} />
  )
}
