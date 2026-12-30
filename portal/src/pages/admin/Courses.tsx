import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, query } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { day, fullDate, many, num } from '../../lib/format'
import { SessionPicker, useSessions } from '../../lib/sessions'
import type { AcademicSessionOut, OfferingOut, ProgramOut, SectionOut, SessionImportResult, SubjectOut, TimetableResultOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FormDialog, numOrNull, orNull } from '../../ui/form'
import { Button, Check, Dialog, Empty, IconButton, Input, Load, Note, PageHead, Select, TabButtons, Tag } from '../../ui/kit'
import { ClassTable } from '../staff/Classes'
import { ImportDialog } from './common'

type Tab = 'classes' | 'programs' | 'sessions'
export default function CoursesPage() {
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') as Tab) ?? 'classes'
  const [open, setOpen] = useState<'add' | 'import' | null>(null)
  const close = () => setOpen(null)
  return (
    <>
      <PageHead title="Courses">
        {tab === 'classes' && <SessionPicker />}
        {tab === 'classes' && <Button icon="up" onClick={() => setOpen('import')}>Import timetable</Button>}
        {tab === 'sessions' && <Button icon="up" onClick={() => setOpen('import')}>Import sessions</Button>}
        <Button kind="main" icon="plus" onClick={() => setOpen('add')}>{{ classes: 'Add class', programs: 'Add program', sessions: 'Add session' }[tab]}</Button>
      </PageHead>
      <TabButtons value={tab} onChange={(t) => setParams({ tab: t }, { replace: true })} items={[['classes', 'Classes'], ['programs', 'Programs and subjects'], ['sessions', 'Sessions']]} />
      {tab === 'classes' ? <Classes /> : tab === 'programs' ? <Programs /> : <Sessions />}
      {open === 'import' && (tab === 'sessions' ? <ImportSessions onClose={close} /> : <ImportTimetable onClose={close} />)}
      {open === 'add' && (tab === 'classes' ? <AddClass onClose={close} /> : tab === 'programs' ? <ProgramForm onClose={close} /> : <SessionForm session={null} onClose={close} />)}
    </>
  )
}

// ---------- classes ----------
function Classes() {
  const { param } = useSessions()
  const q = useGet<OfferingOut[]>(`/offerings/mine${query({ academic_session: param })}`)
  return <Load q={q}>{(list) => (list.length ? <ClassTable list={list} part="" /> : <Empty>This session has no classes yet. Import a timetable to make them all at once, or add one.</Empty>)}</Load>
}

function AddClass({ onClose }: { onClose: () => void }) {
  const go = useNavigate()
  const { sessions, chosen } = useSessions()
  const programs = useGet<ProgramOut[]>('/admin/programs').data?.filter((p) => p.is_active) ?? []
  const [v, setV] = useState({ session: '', program: '', subject: '', section: '' })
  const session = v.session || String(chosen?.id ?? '')
  const subjects = useGet<SubjectOut[]>(v.program ? `/admin/programs/${v.program}/subjects` : null).data?.filter((s) => s.is_active) ?? []
  const sections = useGet<SectionOut[]>(v.program ? `/admin/programs/${v.program}/sections` : null).data?.filter((s) => s.is_active) ?? []
  const save = useSave(() => api<OfferingOut>('/admin/offerings', { json: { subject_id: Number(v.subject), section_id: Number(v.section), academic_session_id: Number(session) } }), {
    again: ['/offerings', '/admin/offerings'], done: 'Class added. Now add its teacher and students.', then: (o) => go(`/classes/${o.id}`),
  })
  return (
    <Dialog title="Add class" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        <p className="mute intro">One subject for one section, in one session.</p>
        <Select label="Session" required value={session} onChange={(e) => setV({ ...v, session: e.target.value })}><option value="">Choose a session</option>{sessions.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.status})</option>)}</Select>
        <Select label="Program" required value={v.program} onChange={(e) => setV({ ...v, program: e.target.value, subject: '', section: '' })}><option value="">Choose a program</option>{programs.map((p) => <option key={p.id} value={p.id}>{p.code}, {p.name}</option>)}</Select>
        <Select label="Subject" required disabled={!v.program} value={v.subject} onChange={(e) => setV({ ...v, subject: e.target.value })}><option value="">Choose a subject</option>{subjects.map((s) => <option key={s.id} value={s.id}>{s.code}, {s.name}</option>)}</Select>
        <Select label="Section" required disabled={!v.program} value={v.section} onChange={(e) => setV({ ...v, section: e.target.value })}><option value="">Choose a section</option>{sections.map((s) => <option key={s.id} value={s.id}>{s.name}{s.batch_year ? ` (${s.batch_year})` : ''}</option>)}</Select>
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={save.isPending}>Add class</Button></div>
      </form>
    </Dialog>
  )
}

export function ImportTimetable({ onClose }: { onClose: () => void }) {
  const done = useSave(async () => {}, { again: ['/offerings', '/admin/offerings', '/announcements', '/timetable', '/class-control', '/me/home'] })
  const counts = (r: TimetableResultOut) => (
    <ul><li>{many(r.rows, 'row')} read</li><li>{many(r.classes_created, 'new class', 'new classes')}</li><li>{many(r.teachers_assigned, 'teacher')} assigned</li><li>{many(r.students_enrolled, 'enrolment')}</li><li>{many(r.times_set, 'class', 'classes')} with a new time or room</li></ul>
  )
  const warnings = (r: TimetableResultOut) => r.warnings.length > 0 && <Note kind="warn"><b>Please check</b><ul className="problems">{r.warnings.map((x) => <li key={x}>{x}</li>)}</ul></Note>
  return (
    <ImportDialog<TimetableResultOut> title="Import a timetable" path="/admin/timetable/import" columns="session, subject_code, section_name, employee_no, hour, room" example="Jan-Feb 2027, IT101, N, T001, Day 1, 204"
      help={<><p>One row says: in this session, this section studies this subject with this teacher. The class is made if it is new, the teacher is assigned, and every student of the section is enrolled.</p><p>The sessions must exist first. The teacher can be empty. Add program_code or batch_year only when two sections or subjects have the same name. Importing the same file twice adds nothing twice.</p><p>The time is optional: <b>hour</b> is a class hour from Settings (“Day 1” is the first class of the Day shift), or write <b>start_time</b> and <b>end_time</b>. With <b>on_days</b> (“Fri”) the time is only for these days.</p></>}
      preview={(r) => <><p>This file will do:</p>{counts(r)}{warnings(r)}</>} result={(r) => <><p><b>Timetable imported.</b></p>{counts(r)}{warnings(r)}</>} onDone={() => done.mutate()} onClose={onClose} />
  )
}

// ---------- programs ----------
function Programs() {
  const go = useNavigate()
  const q = useGet<ProgramOut[]>('/admin/programs')
  return (
    <Load q={q}>
      {(list) => list.length === 0 ? <Empty>No programs yet. Add the first one, for example BIT.</Empty> : (
        <div className="scroll">
          <table className="table pick">
            <thead><tr><th>Program</th><th>Code</th><th className="n">Credits for the degree</th><th /></tr></thead>
            <tbody>
              {list.map((p) => (
                <tr key={p.id} onClick={() => go(`/courses/programs/${p.id}`)}>
                  <td><Link to={`/courses/programs/${p.id}`} onClick={(e) => e.stopPropagation()}><b>{p.name}</b></Link></td><td>{p.code}</td><td className="n">{p.total_credits === null ? '–' : num(Number(p.total_credits))}</td><td className="end">{!p.is_active && <Tag kind="grey">Not used any more</Tag>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Load>
  )
}

export function ProgramForm({ program, onClose }: { program?: ProgramOut; onClose: () => void }) {
  const save = useSave((json: object) => api(program ? `/admin/programs/${program.id}` : '/admin/programs', { method: program ? 'PUT' : 'POST', json }), { again: ['/admin/programs'], done: 'Saved', quiet: true })
  return (
    <FormDialog title={program ? 'Edit program' : 'Add program'} onClose={onClose}
      fields={[
        { name: 'name', label: 'Name', required: true, maxLength: 150, value: program?.name, hint: 'For example: Bachelor of Information Technology' },
        { name: 'code', label: 'Code', required: true, maxLength: 20, value: program?.code, half: true, hint: 'For example: BIT' },
        { name: 'credits', label: 'Credits for the degree', type: 'number', min: 0, value: program?.total_credits === null ? '' : program && num(Number(program.total_credits)), half: true },
        ...(program ? [{ name: 'on', label: 'In use', type: 'check' as const, value: program.is_active }] : []),
      ]}
      onSave={(v) => save.mutateAsync({ name: v.name, code: v.code, total_credits: orNull(v.credits), ...(program ? { is_active: v.on } : {}) })} />
  )
}

// ---------- sessions ----------
const STATUS_TAG = { planned: ['', 'Planned'], current: ['good', 'Current'], completed: ['grey', 'Completed'] } as const
const NEXT = {
  planned: ['current', 'Start session', 'Teachers and students see its classes, and teachers can take attendance.'],
  current: ['completed', 'End session', 'Teachers can’t change attendance any more. Attendance marks and totals are worked out, and each teacher can publish the grades.'],
  completed: ['current', 'Open again', 'Published grades are hidden from students until the teachers publish them again.'],
} as const

function Sessions() {
  const confirm = useConfirm()
  const [edit, setEdit] = useState<AcademicSessionOut | null>(null)
  const q = useGet<AcademicSessionOut[]>('/admin/academic-sessions')
  const again = ['/admin/academic-sessions', '/academic-sessions', '/offerings', '/me/home', '/announcements']
  const move = useSave((s: AcademicSessionOut & { to: string }) => api(`/admin/academic-sessions/${s.id}/status`, { method: 'PATCH', json: { status: s.to } }), { again, done: 'Saved' })
  const remove = useSave((s: AcademicSessionOut) => api(`/admin/academic-sessions/${s.id}`, { method: 'DELETE' }), { again, done: 'Deleted' })
  return (
    <Load q={q}>
      {(list) => list.length === 0 ? <Empty>No sessions yet. Add one, or import them from Excel.</Empty> : (
        <div className="scroll">
          <table className="table">
            <thead><tr><th>Session</th><th>Dates</th><th className="n">Weeks</th><th className="n">Class days</th><th>Status</th><th /></tr></thead>
            <tbody>
              {[...list].sort((a, b) => b.start_date.localeCompare(a.start_date)).map((s) => {
                const status = s.status as keyof typeof NEXT
                const [to, label, text] = NEXT[status]
                return (
                  <tr key={s.id}>
                    <td><b>{s.name}</b>{s.holidays.length > 0 && <small>{many(s.holidays.length, 'holiday')}</small>}</td>
                    <td className="nowrap">{fullDate(s.start_date)} to {fullDate(s.end_date)}</td><td className="n">{s.weeks}</td><td className="n">{s.class_days}</td>
                    <td><Tag kind={STATUS_TAG[status][0]}>{STATUS_TAG[status][1]}</Tag></td>
                    <td className="end nowrap">
                      <Button small busy={move.isPending && move.variables?.id === s.id} onClick={async () => { if (await confirm({ title: `${label}: ${s.name}?`, text, yes: label })) move.mutate({ ...s, to }) }}>{label}</Button>{' '}
                      <Button small onClick={() => setEdit(s)}>Edit</Button>{' '}
                      {status === 'planned' && <IconButton icon="trash" label={`Delete ${s.name}`} onClick={async () => { if (await confirm({ title: `Delete ${s.name}?`, text: 'You can bring it back on the page Change history.', yes: 'Delete', danger: true })) remove.mutate(s) }} />}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {edit && <SessionForm session={edit} onClose={() => setEdit(null)} />}
        </div>
      )}
    </Load>
  )
}

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
function ImportSessions({ onClose }: { onClose: () => void }) {
  const done = useSave(async () => {}, { again: ['/admin/academic-sessions', '/academic-sessions', '/offerings', '/me/home'] })
  const list = (r: SessionImportResult) => (
    <div className="scroll short"><table className="table">
      <thead><tr><th>Session</th><th>Dates</th><th>Class on</th><th className="n">Weeks</th><th className="n">Class days</th></tr></thead>
      <tbody>{r.created.map((s) => (
        <tr key={s.name}>
          <td><b>{s.name}</b>{s.holidays.map((h) => <small key={h.date}>{h.name}, {day(h.date)}</small>)}</td>
          <td>{fullDate(s.start_date)} to {fullDate(s.end_date)}</td><td>{s.class_weekdays.map((d) => DAYS[d - 1]).join(', ')}</td><td className="n">{s.weeks}</td><td className="n">{s.class_days}</td>
        </tr>
      ))}</tbody>
    </table></div>
  )
  return (
    <ImportDialog<SessionImportResult> title="Import sessions" path="/admin/academic-sessions/import" columns="session, start_date, end_date, weeks, class_days, holidays" example="Feb-Mar, 2027-02-01, 2027-03-26, 8, Mon-Fri, 2027-03-08 Women’s Day; 2027-03-22 Holi"
      help={<><p>One row per session. Only the name and the two dates are needed. Empty weeks are worked out from the dates, and empty class days mean Monday to Friday.</p><p>Write dates like 2027-02-01 or 1 Feb 2027. Put a semicolon between holidays.</p></>}
      preview={(r) => <><p><b>{many(r.created.length, 'session')} will be added.</b> Check the dates:</p>{list(r)}</>}
      result={(r) => <><p><b>{many(r.created.length, 'session')} added as “Planned”.</b> Only the office sees them until you press Start session.</p>{list(r)}</>} onDone={() => done.mutate()} onClose={onClose} />
  )
}

function SessionForm({ session: s, onClose }: { session: AcademicSessionOut | null; onClose: () => void }) {
  const { data: settings } = useGet<{ key: string; value: string }[]>('/admin/settings')
  const usual = settings?.find((x) => x.key === 'weeks_per_session')?.value ?? ''
  const [v, setV] = useState({ name: s?.name ?? '', start: s?.start_date ?? '', end: s?.end_date ?? '', weeks: s ? String(s.weeks) : '' })
  const [weekdays, setWeekdays] = useState(s?.class_weekdays ?? [1, 2, 3, 4, 5])
  const [holidays, setHolidays] = useState(s?.holidays ?? [])
  const set = (name: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [name]: e.target.value })
  const save = useSave(
    () => api(s ? `/admin/academic-sessions/${s.id}` : '/admin/academic-sessions', {
      method: s ? 'PUT' : 'POST',
      json: { name: v.name.trim(), start_date: v.start, end_date: v.end, weeks: numOrNull(v.weeks || usual) ?? undefined, class_weekdays: weekdays, holidays: holidays.filter((h) => h.date).map((h) => ({ date: h.date, name: h.name.trim() })) },
    }),
    { again: ['/admin/academic-sessions', '/academic-sessions', '/offerings', '/me/home'], done: s ? 'Saved' : 'Session added as “Planned”: only the office sees it until you start it.', then: onClose },
  )
  return (
    <Dialog title={s ? `Edit ${s.name}` : 'Add session'} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        <Input label="Name" required maxLength={100} value={v.name} onChange={set('name')} hint="For example: Jan-Feb 2027" />
        <div className="form-grid">
          <div className="third"><Input label="First day" type="date" required value={v.start} onChange={set('start')} /></div>
          <div className="third"><Input label="Last day" type="date" required min={v.start} value={v.end} onChange={set('end')} /></div>
          <div className="third"><Input label="Weeks" type="number" min={1} max={52} step={1} placeholder={usual} value={v.weeks} onChange={set('weeks')} /></div>
        </div>
        <fieldset>
          <legend>Class days</legend>
          <div className="day-checks">{DAYS.map((d, i) => <Check key={d} label={d} checked={weekdays.includes(i + 1)} onChange={(e) => setWeekdays(e.target.checked ? [...weekdays, i + 1].sort() : weekdays.filter((x) => x !== i + 1))} />)}</div>
        </fieldset>
        <fieldset>
          <legend>Holidays</legend>
          {holidays.map((h, i) => (
            <div key={i} className="holiday-row">
              <input type="date" aria-label="Date of the holiday" required min={v.start} max={v.end} value={h.date} onChange={(e) => setHolidays(holidays.map((x, j) => (j === i ? { ...x, date: e.target.value } : x)))} />
              <input aria-label="Name of the holiday" required placeholder="Name, for example Dashain" maxLength={100} value={h.name} onChange={(e) => setHolidays(holidays.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
              <IconButton icon="trash" label="Remove holiday" onClick={() => setHolidays(holidays.filter((_, j) => j !== i))} />
            </div>
          ))}
          <Button small icon="plus" onClick={() => setHolidays([...holidays, { date: '', name: '' }])}>Add a holiday</Button>
        </fieldset>
        {s?.status === 'current' && <Note>Changing the class days or holidays changes the number of class days, so attendance percents change too.</Note>}
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={save.isPending} disabled={!weekdays.length}>Save</Button></div>
      </form>
    </Dialog>
  )
}
