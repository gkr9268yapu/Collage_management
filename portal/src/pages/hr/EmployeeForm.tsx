/** Add an employee, or change the details of one (Stage 16). Only HR. */
import { box } from '../admin/People'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { num, weekdayNames } from '../../lib/format'
import type { EmployeeChoices, EmployeeFull, NewEmployeeOut } from '../../lib/types'
import { FormDialog, numOrNull, orNull, type FieldSpec, type Values } from '../../ui/form'
import { Dialog, Load } from '../../ui/kit'
import { useMe } from '../../lib/session'

interface Props { employee?: EmployeeFull; onClose: () => void; onAdded?: (r: NewEmployeeOut) => void }
export function EmployeeForm(props: Props) {
  const q = useGet<EmployeeChoices>('/employees/choices')
  return q.data ? <Boxes {...props} c={q.data} /> : <Dialog title={props.employee ? 'Edit' : 'Add an employee'} onClose={props.onClose}><Load q={q}>{() => null}</Load></Dialog>
}

const partOf = (v: string | boolean | undefined) => (v === 'part' ? true : v === 'full' ? false : null)
const partValue = (p: boolean | null | undefined) => (p === true ? 'part' : p === false ? 'full' : '')
const daysOf = (v: string | boolean | undefined) => (v ? String(v).split(',').map(Number) : null)

const timeOf = (v: Values, k: string) => (v.part_time !== 'part' && v[k] ? `${v[k]}:00` : null)

function Boxes({ employee: e, c, onClose, onAdded }: Props & { c: EmployeeChoices }) {
  const own = useMe().id === e?.id // nobody decides about the own work
  const groups = e?.details ?? c.details
  const all = groups.flatMap((g) => g.fields)
  const departments = [...c.departments, ...(e?.department_id && !c.departments.some((d) => d.id === e.department_id) ? [{ id: e.department_id, name: `${e.department} (not in the list)`, people: 0 }] : [])]
  const teacher = (v: Values) => (e ? e.kind === 'teacher' : v.kind === 'teacher')
  const fields: FieldSpec[] = [
    ...(e ? [] : [{ name: 'kind', label: 'What kind?', type: 'select', required: true, value: '', half: true, options: [['', 'Choose'], ['teacher', 'Teacher'], ['other', 'Other employee']], hint: 'Teachers have classes. The system makes the login ID' } as FieldSpec]),
    { name: 'full_name', label: 'Full name', required: true, maxLength: 150, value: e?.full_name, half: true },
    { name: 'position', label: 'Position', maxLength: 100, value: e?.position, half: true, hint: 'For example: Lecturer, Accountant, Guard' },
    { name: 'department_id', label: 'Department', type: 'select', value: e?.department_id, half: true, options: [['', 'Not known'], ...departments.map((d) => [d.id, d.name] as [number, string])] },
    { name: 'program_id', label: 'Program', type: 'select', value: e?.program_id, half: true, show: teacher, options: [['', 'No single program'], ...c.programs.map((p) => [p.id, `${p.code}, ${p.name}`] as [number, string])] },
    { name: 'part_time', label: 'Full or part time', type: 'select', value: partValue(e?.part_time), half: true, disabled: own, options: [['', 'Not written yet (counts as full time)'], ['full', 'Full time'], ['part', 'Part time']], hint: own ? 'Another person in HR writes this' : undefined },
    { name: 'first_day', label: 'First day at the college', type: 'date', value: e?.first_day, half: true, disabled: own },
    { name: 'paid_days', label: 'Paid leave days a year', type: 'number', min: 0, max: 366, step: 0.5, value: e?.paid_days, half: true, disabled: own, show: (v) => v.part_time !== 'part', hint: `Empty: ${num(c.college_paid_days)}, as for everybody` },
    { name: 'work_start', label: 'Work begins', type: 'time', value: e?.work_start?.slice(0, 5), half: true, disabled: own, show: (v) => v.part_time !== 'part', hint: `Empty: ${c.usual_start.slice(0, 5)}, as for everybody` },
    { name: 'work_end', label: 'Work ends', type: 'time', value: e?.work_end?.slice(0, 5), half: true, disabled: own, show: (v) => v.part_time !== 'part', hint: `Empty: ${c.usual_end.slice(0, 5)}` },
    { name: 'weekdays', label: 'Working days', type: 'weekdays', value: e?.weekdays?.join(',') ?? '', show: () => !own, hint: `None chosen: the class days of the college (${weekdayNames(c.usual_weekdays)}). Leave is counted only on working days` },
  ]
  const save = useSave((v: Values): Promise<NewEmployeeOut | EmployeeFull> => {
    const now: Record<string, unknown> = {
      full_name: v.full_name, position: orNull(v.position), department_id: numOrNull(v.department_id), part_time: partOf(v.part_time), first_day: orNull(v.first_day),
      paid_days: v.part_time === 'part' ? null : numOrNull(v.paid_days), weekdays: daysOf(v.weekdays), work_start: timeOf(v, 'work_start'), work_end: timeOf(v, 'work_end'), ...(teacher(v) && { program_id: numOrNull(v.program_id) }),
    }
    const details = Object.fromEntries(all.filter((f) => (v[f.key] ?? '') !== (f.value ?? '')).map((f) => [f.key, orNull(v[f.key])]))
    if (!e) return api<NewEmployeeOut>('/employees', { json: { kind: v.kind, ...now, details } })
    const old = e as unknown as Record<string, unknown>
    const changed = Object.entries(now).filter(([k, x]) => JSON.stringify(x) !== JSON.stringify(old[k] ?? null))
    return api<EmployeeFull>(`/employees/${e.id}`, { method: 'PATCH', json: { ...Object.fromEntries(changed), details } })
  }, { again: ['/employees', '/changes', '/departments', '/admin/teachers'], quiet: true, done: e ? 'Saved' : undefined })
  return (
    <FormDialog title={e ? `Edit ${e.full_name}` : 'Add an employee'} save={e ? 'Save' : 'Add'} fields={fields} onClose={onClose}
      groups={(v) => groups.map((g) => ({ title: g.title, fields: g.fields.map((f) => box(f, v)) }))}
      onSave={async (v) => { const r = await save.mutateAsync(v); if ('employee' in r) onAdded?.(r) }} />
  )
}
