/** The admin checks a section change or a study break and sends it to the founder and management, or asks for one for a
 * student. Before sending, the page shows what happens with every class (Stage 12b). */
import { useState, type FormEvent } from 'react'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import type { AdminRequestOut, SectionMoves, SectionOut, StudentOut } from '../../lib/types'
import { Area, Button, Dialog, Input, Load, Note, Select } from '../../ui/kit'
import { Moves } from '../shared/requests'

type Kind = 'section_change' | 'study_break'
interface Props { studentId: number; name: string; kind: Kind; request?: AdminRequestOut; onClose: () => void; onDone?: () => void }

export function SendOnDialog({ studentId, name, kind, request: r, onClose, onDone }: Props) {
  const student = useGet<StudentOut>(kind === 'section_change' ? `/admin/students/${studentId}` : null)
  const sections = useGet<SectionOut[]>(student.data ? `/admin/programs/${student.data.program.id}/sections` : null)
  const [section, setSection] = useState(String(r?.to_section_id ?? ''))
  const [takes, setTakes] = useState<'next_session' | 'now'>('next_session')
  const [marks, setMarks] = useState<'by_week' | 'attendance_only'>('by_week')
  const [first, setFirst] = useState('')
  const [back, setBack] = useState('')
  const [reason, setReason] = useState('')
  const [advice, setAdvice] = useState('')
  const change = kind === 'section_change'
  const moves = useGet<SectionMoves>(change && section ? `/admin/students/${studentId}/section-moves?section_id=${section}` : null)
  const send = useSave(() => {
    const check = { advice: advice.trim() || null, ...(change && { section_id: Number(section), takes_effect: takes, marks_rule: takes === 'now' ? marks : null }) }
    return r ? api<AdminRequestOut>(`/admin/requests/${r.id}/send-on`, { json: check })
      : api<AdminRequestOut>('/admin/requests', { json: { ...check, student_id: studentId, kind, reason: reason.trim(), ...(!change && { first_day: first, back_on: back }) } })
  }, { again: ['/admin/requests', '/approvals', '/changes'], quiet: true, done: 'Sent on. The founder or management answers', then: () => { onClose(); onDone?.() } })
  const usable = (sections.data ?? []).filter((x) => x.is_active && x.id !== student.data?.section?.id)
  function submit(e: FormEvent) {
    e.preventDefault()
    send.mutate()
  }
  const what = change ? 'section change' : 'study break'
  return (
    <Dialog title={r ? `Send on the ${what} of ${name}` : `Ask for a ${what} for ${name}`} wide={change} onClose={() => !send.isPending && onClose()}>
      <form onSubmit={submit}>
        <p className="mute intro">The founder or management must agree. Nothing changes before that. You can’t agree to a request that you send on yourself.</p>
        {!r && !change && (
          <div className="form-grid">
            <div className="half"><Input label="First day" type="date" required value={first} onChange={(e) => setFirst(e.target.value)} /></div>
            <div className="half"><Input label="Wants to come back on" type="date" required min={first || undefined} value={back} onChange={(e) => setBack(e.target.value)} /></div>
          </div>
        )}
        {change && (
          <>
            <Select label="New section" required value={section} onChange={(e) => setSection(e.target.value)} error={student.error?.message ?? sections.error?.message}
              hint={sections.data && !usable.length ? 'This program has no other section' : undefined}>
              <option value="">Choose a section</option>
              {usable.map((x) => <option key={x.id} value={x.id}>{student.data!.program.code}-{x.name}{x.batch_year ? ` (${x.batch_year})` : ''}</option>)}
            </Select>
            <Choice label="From when?" value={takes} onChange={setTakes} items={[
              ['next_session', 'From the next session on', 'The normal way. The student finishes this session in the old section'],
              ['now', 'Now', 'Only for an exception. The running classes change too, with the attendance'],
            ]} />
            {takes === 'now' && <Choice label="What happens with the marks?" value={marks} onChange={setMarks} items={[
              ['by_week', 'Match by week', 'Each mark goes to the same work of the same week, as a percentage'],
              ['attendance_only', 'Only the attendance goes along', 'The new teacher types the marks'],
            ]} />}
            {section && <><h3>What happens with the classes</h3><Load q={moves} lines={3}>{(m) => <Moves m={m} takes={takes} marks={takes === 'now' ? marks : null} />}</Load></>}
          </>
        )}
        {!r && <Area label="Reason" required rows={2} maxLength={1000} hint="The student reads this too" value={reason} onChange={(e) => setReason(e.target.value)} />}
        <Area label="What should the student do? (if you want)" rows={2} maxLength={500} hint="For example: bring a paper of your parents to the office. The student gets it as a notification." value={advice} onChange={(e) => setAdvice(e.target.value)} />
        {send.error && <Note kind="bad">{send.error.message}</Note>}
        <div className="dialog-actions"><Button disabled={send.isPending} onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={send.isPending}>Send on</Button></div>
      </form>
    </Dialog>
  )
}

function Choice<T extends string>({ label, value, onChange, items }: { label: string; value: T; onChange: (v: T) => void; items: [T, string, string][] }) {
  return (
    <fieldset className="also">
      <legend>{label}</legend>
      {items.map(([v, name, more]) => <label key={v} className="check"><input type="radio" name={label} checked={value === v} onChange={() => onChange(v)} /><span>{name}<small>{more}</small></span></label>)}
    </fieldset>
  )
}
