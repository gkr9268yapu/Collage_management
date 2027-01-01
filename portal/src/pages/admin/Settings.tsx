import { useState, type ReactNode } from 'react'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { hm, many, num } from '../../lib/format'
import type { ClassHourOut, DocumentKindOut, ScaleOut, SettingOut } from '../../lib/types'
import { useUnsaved } from '../../lib/unsaved'
import { Button, IconButton, Input, Load, PageHead } from '../../ui/kit'
import { Departments } from '../hr/Departments'

type Rule = [key: string, label: string, hint: string, min: number | 'time', max: number, whole?: boolean]
const RULES: [string, Rule[]][] = [
  ['Attendance', [
    ['lp_weight', 'One late day (LP) counts as', '1: the same as present. 0.5: half a day', 0, 1],
    ['late_streak_absent', 'LPs in a row that make one absent day', '0: this rule is off', 0, 50, true],
    ['attendance_max_marks', 'Marks for 100% attendance', 'Part of the subject total', 1, 1000],
    ['past_edit_days', 'Days a teacher can still correct attendance', 'After that only the office can', 0, 365, true],
  ]],
  ['Assignments and DQs', [
    ['late_penalty_percent', 'Marks cut per late day (%)', '', 0, 100],
    ['late_days', 'Days late work is accepted', 'A teacher can choose another closing time for each work', 0, 60, true],
    ['assignments_per_week', 'Assignments in a usual week', 'Shown to teachers as a guide', 0, 20, true],
    ['dq_per_week_min', 'DQs in a usual week, at least', '', 0, 20, true],
    ['dq_per_week_max', 'DQs in a usual week, at most', '', 0, 20, true],
  ]],
  ['Sessions and logins', [
    ['weeks_per_session', 'Weeks in a new session', '', 1, 52, true],
    ['session_days', 'Days a login is remembered', '', 1, 365, true],
    ['study_break_max_days', 'Longest study break in days', '0 = no limit. Who answers the request decides', 0, 3650, true],
    ['known_device_days', 'Days a device stays known', 'For the founder, management, admin and HR. After that they need a code by email again', 1, 365, true],
    ['temp_password_days', 'Days a temporary password works', '', 1, 90, true],
  ]],
  ['Leave of employees', [
    ['paid_leave_days', 'Paid leave days a year', 'HR can write another number for one person', 0, 366],
    ['sick_leave_days', 'Paid sick days a year, counted apart', '0: sick days are a part of the paid days', 0, 366],
    ['leave_year_month', 'The leave year starts in month', '1 is January, 4 is April', 1, 12, true],
    ['leave_year_day', 'And on day', 'For example the first day of Baisakh', 1, 31, true],
    ['half_day_hour', 'The second half of a day starts at', 'As an hour: 13 is 1 pm', 6, 20, true],
  ]],
  ['Arrival of employees', [
    ['work_start', 'The work begins', 'HR can write other hours for one person', 'time', 0],
    ['work_end', 'The work ends', '', 'time', 0],
    ['late_minutes', 'Minutes late that are still on time', 'A change counts from the next day that somebody scans', 0, 120, true],
    ['scan_reminder_minutes', 'Minutes until a reminder to scan', 'After the start of the first class, or of the work', 0, 120, true],
  ]],
  ['Salary', [
    ['salary_day_divisor', 'One day is the monthly salary divided by', 'Salaries that were sent already keep the old rule', 20, 31, true],
    ['salary_late_days', 'Late days in a month that cost something', '0: late days cost nothing', 0, 31, true],
    ['salary_late_cost', 'What these late days cost, in days of salary', '0.5 is half a day', 0, 31],
    ['salary_absent_cost', 'What a day of absence without leave costs', 'In days of salary', 0, 5],
  ]],
  ['Deleted files', [
    ['keep_deleted_days', 'Days a deleted file is kept', 'Until then it can be brought back. After that it is gone for good', 30, 3650, true],
  ]],
]

const TIMES = new Set(RULES.flatMap(([, rules]) => rules.filter((r) => r[3] === 'time').map((r) => r[0])))

export default function CollegeRules({ tabs }: { tabs: ReactNode }) {
  const q = useGet<SettingOut[]>('/admin/settings')
  const scale = useGet<ScaleOut[]>('/grade-scale')
  const hours = useGet<ClassHourOut[]>('/admin/class-hours')
  const papers = useGet<DocumentKindOut[]>('/admin/document-kinds')
  return (
    <>
      <PageHead title="Settings" sub="The rules for the whole college" />
      {tabs}
      <div className="split">
        <Load q={q}>{(s) => <Rules key={JSON.stringify(s)} saved={Object.fromEntries(s.map((x) => [x.key, x.value]))} />}</Load>
        <aside className="wide-aside"><h2>Letter grades</h2><Load q={scale}>{(rows) => <Scale key={JSON.stringify(rows)} saved={rows} />}</Load>
          <h2 className="papers-title">Class hours</h2><Load q={hours} lines={3}>{(rows) => <Hours key={JSON.stringify(rows)} saved={rows} />}</Load>
          <h2 className="papers-title">Documents for admission</h2><Load q={papers} lines={2}>{(rows) => <Papers key={JSON.stringify(rows)} saved={rows} />}</Load>
          <h2 className="papers-title">Departments</h2><Departments /></aside>
      </div>
    </>
  )
}

/** The hours that classes can take: the 1st, 2nd ... class of each shift. */
function Hours({ saved }: { saved: ClassHourOut[] }) {
  const start = saved.map((h) => ({ id: h.id as number | null, shift: h.shift, start: hm(h.start), end: hm(h.end), used: h.used }))
  const [rows, setRows] = useState(start)
  const set = (i: number, change: Partial<(typeof rows)[number]>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...change } : r)))
  const changed = JSON.stringify(rows) !== JSON.stringify(start)
  useUnsaved(changed)
  const save = useSave(() => api('/admin/class-hours', { method: 'PUT', json: { hours: rows.map(({ id, shift, start: from, end }) => ({ id, shift, start: from, end })) } }), {
    again: ['/admin/class-hours', '/timetable', '/admin/offerings', '/class-control', '/me/home'], done: 'Class hours saved',
  })
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <p className="mute">For the timetable: “Day 1” is the first class of the Day shift. When a time changes here, the classes that use it follow.</p>
      {rows.length > 0 && (
        <div className="scroll"><table className="table inputs class-hours">
          <thead><tr><th>Shift</th><th>Start</th><th>End</th><th className="n">Used by</th><th /></tr></thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={r.id ?? `new ${i}`}>
                <td><input aria-label="Shift" required maxLength={40} list="shifts" value={r.shift} onChange={(e) => set(i, { shift: e.target.value })} /></td>
                <td><input type="time" aria-label="Start" required value={r.start} onChange={(e) => set(i, { start: e.target.value })} /></td>
                <td><input type="time" aria-label="End" required value={r.end} onChange={(e) => set(i, { end: e.target.value })} /></td>
                <td className="n mute">{r.used ? many(r.used, 'class', 'classes') : '–'}</td>
                <td className="end"><IconButton icon="trash" label={`Remove ${r.shift} ${r.start}`} onClick={() => setRows(rows.filter((_, j) => j !== i))} /></td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      <datalist id="shifts">{[...new Set(['Morning', 'Day', ...rows.map((r) => r.shift)])].filter(Boolean).map((s) => <option key={s} value={s} />)}</datalist>
      <div className="actions left">
        <Button small icon="plus" disabled={rows.length >= 100} onClick={() => setRows([...rows, { id: null, shift: rows.at(-1)?.shift ?? 'Day', start: '', end: '', used: 0 }])}>Add a class hour</Button>
        <Button small type="submit" kind="main" busy={save.isPending} disabled={!changed}>Save the hours</Button>
      </div>
    </form>
  )
}

/** What an applicant has to bring. Files that were added already stay, also when a line is removed. */
function Papers({ saved }: { saved: DocumentKindOut[] }) {
  const [rows, setRows] = useState<{ id: number | null; name: string }[]>(saved)
  const changed = JSON.stringify(rows) !== JSON.stringify(saved)
  useUnsaved(changed)
  const save = useSave(() => api('/admin/document-kinds', { method: 'PUT', json: { kinds: rows.map((r) => ({ id: r.id, name: r.name.trim() })) } }), {
    again: ['/admin/document-kinds', '/applications'], done: 'List saved',
  })
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <p className="mute">Admission can accept a person when all of these are checked. Files that were added already stay.</p>
      <ul className="paper-kinds">
        {rows.map((r, i) => (
          <li key={r.id ?? `new ${i}`}><input aria-label={`Document ${i + 1}`} required minLength={2} maxLength={80} value={r.name} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
            <IconButton icon="trash" label={`Remove ${r.name || 'this line'}`} onClick={() => setRows(rows.filter((_, j) => j !== i))} /></li>
        ))}
      </ul>
      <div className="actions left">
        <Button small icon="plus" disabled={rows.length >= 20} onClick={() => setRows([...rows, { id: null, name: '' }])}>Add a document</Button>
        <Button small type="submit" kind="main" busy={save.isPending} disabled={!changed}>Save the list</Button>
      </div>
    </form>
  )
}

function Rules({ saved }: { saved: Record<string, string> }) {
  const [v, setV] = useState(saved)
  const changed = Object.keys(v).filter((k) => v[k] !== saved[k])
  useUnsaved(changed.length > 0)
  const save = useSave(() => api('/admin/settings', { method: 'PUT', json: Object.fromEntries(changed.map((k) => [k, TIMES.has(k) ? v[k] : Number(v[k])])) }), {
    again: ['/admin/settings', '/assignment-rules', '/offerings', '/me/leave', '/leave', '/employees', '/me/times', '/times', '/salaries'], done: 'Settings saved',
  })
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      {RULES.map(([title, rules]) => (
        <section key={title} className="block">
          <h2>{title}</h2>
          <div className="form-grid">
            {rules.map(([key, label, hint, min, max, whole]) => (
              <div key={key} className="half"><Input label={label} hint={hint} {...(min === 'time' ? { type: 'time' } : { type: 'number', min, max, step: whole ? 1 : 'any' })} required value={v[key] ?? ''} onChange={(e) => setV({ ...v, [key]: e.target.value })} /></div>
            ))}
          </div>
        </section>
      ))}
      <Button type="submit" kind="main" busy={save.isPending} disabled={!changed.length}>Save settings</Button>
    </form>
  )
}

function Scale({ saved }: { saved: ScaleOut[] }) {
  const start = saved.map((r) => ({ letter: r.letter, min: num(r.min_percent), points: num(r.points), text: r.description ?? '' }))
  const [rows, setRows] = useState(start)
  const set = (i: number, change: Partial<(typeof rows)[number]>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...change } : r)))
  const changed = JSON.stringify(rows) !== JSON.stringify(start)
  useUnsaved(changed)
  const save = useSave(
    () => api('/admin/grade-scale', { method: 'PUT', json: { rows: rows.map((r) => ({ letter: r.letter.trim(), min_percent: r.min, points: r.points, description: r.text.trim() || null })) } }),
    { again: ['/grade-scale', '/offerings', '/students', '/admin/students'], done: 'Letter grades saved' },
  )
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <div className="scroll">
        <table className="table inputs letter-scale">
          <thead><tr><th>Letter</th><th>From %</th><th>Points</th><th>Meaning</th><th /></tr></thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <td><input className="cell" aria-label="Letter" required maxLength={5} value={r.letter} onChange={(e) => set(i, { letter: e.target.value })} /></td>
                <td><input className="cell" type="number" aria-label="From percent" required min={0} max={100} step="any" value={r.min} onChange={(e) => set(i, { min: e.target.value })} /></td>
                <td><input className="cell" type="number" aria-label="Grade points" required min={0} step="any" value={r.points} onChange={(e) => set(i, { points: e.target.value })} /></td>
                <td><input aria-label="Meaning" maxLength={100} value={r.text} onChange={(e) => set(i, { text: e.target.value })} /></td>
                <td className="end"><IconButton icon="trash" label={`Remove ${r.letter}`} onClick={() => setRows(rows.filter((_, j) => j !== i))} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="actions left">
        <Button type="submit" kind="main" busy={save.isPending} disabled={!changed}>Save letter grades</Button>
        {rows.length < 20 && <Button icon="plus" onClick={() => setRows([...rows, { letter: '', min: '', points: '', text: '' }])}>Add</Button>}
      </div>
    </form>
  )
}
