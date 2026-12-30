/** The admin: when and where a class meets. One time for the whole session; a single weekday can be different. */
import { useState } from 'react'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { hm, hours, roomName } from '../../lib/format'
import type { ClassHourOut, ClassTimesOut, OfferingOut, TimetableChoices } from '../../lib/types'
import { Button, Dialog, IconButton, Input, Load, Note, Select } from '../../ui/kit'

export const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
export const AFTER_TIMES = ['/timetable', '/admin/offerings', '/admin/class-hours', '/class-control', '/me/home', '/changes']
export const hourName = (h: ClassHourOut) => `${h.shift} ${h.number}, ${hours(h)}`
export const classLabel = (o: OfferingOut) => `${o.subject.name}, ${o.program.code}-${o.section.name}`

export function TimesOfClass({ o }: { o: OfferingOut }) {
  const [open, setOpen] = useState(false)
  const q = useGet<ClassTimesOut>(`/admin/offerings/${o.id}/times`)
  return (
    <section>
      <div className="block-head"><h2>Time and room</h2>{o.academic_session.status !== 'completed' && <Button small onClick={() => setOpen(true)}>Change</Button>}</div>
      <Load q={q} lines={1}>
        {(t) => !t.usual && !t.days.length ? <p className="soon">No time yet.</p> : (
          <>
            {t.usual && <p>{hours(t.usual)}{t.usual.room && `, ${roomName(t.usual.room)}`}</p>}
            {t.days.map((d) => <p key={d.weekday} className="mute">{WEEKDAYS[d.weekday - 1]}: {hours(d)}{d.room && `, ${roomName(d.room)}`}</p>)}
          </>
        )}
      </Load>
      {open && <TimesDialog o={o} onClose={() => setOpen(false)} />}
    </section>
  )
}

interface Row { weekday: number; hour: string; start: string; end: string; room: string } // hour: '' nothing chosen, 'own' typed, or the id
type Saved = { hour_id: number | null; start: string; end: string; room: string | null }
const rowOf = (weekday: number, t?: Saved | null): Row =>
  t ? { weekday, hour: t.hour_id ? String(t.hour_id) : 'own', start: hm(t.start), end: hm(t.end), room: t.room ?? '' } : { weekday, hour: '', start: '', end: '', room: '' }
const bodyOf = (r: Row) => ({ ...(r.hour === 'own' ? { start: r.start, end: r.end } : { hour_id: Number(r.hour) }), room: r.room.trim() || null })

export function TimesDialog({ o, onClose, more }: { o: OfferingOut; onClose: () => void; more?: React.ReactNode }) {
  const q = useGet<ClassTimesOut>(`/admin/offerings/${o.id}/times`)
  const choices = useGet<TimetableChoices>('/timetable/choices')
  return (
    <Dialog title={classLabel(o)} onClose={onClose}>
      {more}
      <Load q={q}>{(t) => <Load q={choices}>{(c) => <TimesForm key={o.id} o={o} t={t} c={c} onClose={onClose} />}</Load>}</Load>
    </Dialog>
  )
}

export function TimesForm({ o, t, c, onClose }: { o: OfferingOut; t: ClassTimesOut; c: TimetableChoices; onClose: () => void }) {
  const [usual, setUsual] = useState(() => rowOf(0, t.usual))
  const [days, setDays] = useState(() => t.days.map((d) => rowOf(d.weekday, d)))
  const [warnings, setWarnings] = useState<string[]>([])
  const save = useSave((anyway: boolean) => api(`/admin/offerings/${o.id}/times`, { method: 'PUT', json: { usual: usual.hour ? bodyOf(usual) : null, days: days.filter((d) => d.hour).map((d) => ({ weekday: d.weekday, ...bodyOf(d) })), anyway } }), {
    again: AFTER_TIMES, done: 'Time saved', quiet: true, then: onClose,
  })
  const run = (anyway: boolean) => { setWarnings([]); save.mutate(anyway, { onError: (e) => setWarnings(e.status === 409 ? e.details : []) }) }
  const free = t.class_weekdays.filter((w) => !days.some((d) => d.weekday === w))
  const change = <T extends Row>(f: (r: T) => void) => (r: T) => { setWarnings([]); f(r) }
  return (
    <form onSubmit={(e) => { e.preventDefault(); run(false) }}>
      <h3>Every class day</h3>
      <TimeFields r={usual} c={c} old={t.usual} onChange={change(setUsual)} />
      {days.map((d, i) => (
        <section key={d.weekday} className="other-day">
          <div className="spread"><h3>Only on {WEEKDAYS[d.weekday - 1]}</h3><IconButton icon="trash" label={`Remove the time on ${WEEKDAYS[d.weekday - 1]}`} onClick={() => { setWarnings([]); setDays(days.filter((_, j) => j !== i)) }} /></div>
          <TimeFields r={d} c={c} old={t.days.find((x) => x.weekday === d.weekday)} required onChange={change((x) => setDays(days.map((y, j) => (j === i ? x : y))))} />
        </section>
      ))}
      {free.length > 0 && (
        <Select label="Another time on one weekday" value="" onChange={(e) => setDays([...days, { ...usual, weekday: Number(e.target.value) }].sort((a, b) => a.weekday - b.weekday))}>
          <option value="">No, or choose a day</option>{free.map((w) => <option key={w} value={w}>{WEEKDAYS[w - 1]}</option>)}
        </Select>
      )}
      <datalist id="rooms">{c.rooms.map((r) => <option key={r} value={r} />)}</datalist>
      {warnings.length > 0 ? <Note kind="warn"><b>Please check</b><ul className="problems">{warnings.map((w) => <li key={w}>{w}</li>)}</ul></Note> : save.error && !save.isPending && <Note kind="bad">{save.error.message}</Note>}
      <div className="dialog-actions">
        <Button onClick={onClose}>Cancel</Button>
        {warnings.length > 0 ? <Button kind="act" busy={save.isPending} onClick={() => run(true)}>Save anyway</Button> : <Button type="submit" kind="main" busy={save.isPending}>Save</Button>}
      </div>
    </form>
  )
}

/** An hour of the list, or typed freely; and the room, where the rooms used before are offered. */
function TimeFields({ r, c, old, required, onChange }: { r: Row; c: TimetableChoices; old?: Saved | null; required?: boolean; onChange: (r: Row) => void }) {
  const gone = r.hour && r.hour !== 'own' && !c.hours.some((h) => String(h.id) === r.hour) // taken off the list, but this class still has it
  return (
    <div className="form-grid">
      <div className="half">
        <Select label="Class hour" required={required} value={r.hour} onChange={(e) => onChange({ ...r, hour: e.target.value })}>
          <option value="">{required ? 'Choose' : 'No time yet'}</option>
          {gone && old && <option value={r.hour}>{hours(old)}</option>}
          {c.hours.map((h) => <option key={h.id} value={h.id}>{hourName(h)}</option>)}
          <option value="own">Write the time</option>
        </Select>
      </div>
      <div className="half"><Input label="Room" list="rooms" maxLength={40} disabled={!r.hour} value={r.room} onChange={(e) => onChange({ ...r, room: e.target.value })} /></div>
      {r.hour === 'own' && (
        <>
          <div className="half"><Input label="Start" type="time" required value={r.start} onChange={(e) => onChange({ ...r, start: e.target.value })} /></div>
          <div className="half"><Input label="End" type="time" required value={r.end} onChange={(e) => onChange({ ...r, end: e.target.value })} /></div>
        </>
      )}
    </div>
  )
}
