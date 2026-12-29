import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { many, num } from '../../lib/format'
import type { ComponentIn, PartsOut, ProgramOut, SectionOut, SubjectImportResult, SubjectOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { FormDialog, numOrNull, orNull } from '../../ui/form'
import { Back, Button, Dialog, Empty, IconButton, Load, PageHead, Tag } from '../../ui/kit'
import { ImportDialog } from './common'
import { ProgramForm } from './Courses'

/** One program: its subjects (with how each is marked) and its sections. */
export default function ProgramPage() {
  const { id } = useParams()
  const go = useNavigate()
  const confirm = useConfirm()
  const q = useGet<ProgramOut>(`/admin/programs/${id}`)
  const subjects = useGet<SubjectOut[]>(`/admin/programs/${id}/subjects`)
  const sections = useGet<SectionOut[]>(`/admin/programs/${id}/sections`)
  const [edit, setEdit] = useState(false)
  const [importing, setImporting] = useState(false)
  const [subject, setSubject] = useState<SubjectOut | 'new' | null>(null)
  const [section, setSection] = useState<SectionOut | 'new' | null>(null)
  const [parts, setParts] = useState<SubjectOut | null>(null)
  const again = [`/admin/programs`, '/offerings']
  const remove = useSave((path: string) => api(path, { method: 'DELETE' }), { again, done: 'Deleted' })
  const drop = async (path: string, name: string, then?: () => void) => {
    if (await confirm({ title: `Delete ${name}?`, text: 'Only something that was never used can be deleted. Otherwise edit it and switch off “In use”.', yes: 'Delete', danger: true })) remove.mutate(path, { onSuccess: then })
  }
  return (
    <Load q={q}>
      {(p) => (
        <>
          <PageHead crumb={<Back to="/courses?tab=programs">Programs</Back>} title={p.name} sub={<>{p.code}{p.total_credits !== null && `, ${num(Number(p.total_credits))} credits for the degree`} {!p.is_active && <Tag kind="grey">Not used any more</Tag>}</>}>
            <Button icon="edit" onClick={() => setEdit(true)}>Edit</Button>
            <Button icon="trash" onClick={() => drop(`/admin/programs/${id}`, p.name, () => go('/courses?tab=programs'))}>Delete</Button>
          </PageHead>
          <div className="split">
            <section>
              <div className="block-head"><h2>Subjects</h2><div className="actions"><Button small icon="up" onClick={() => setImporting(true)}>Import subjects</Button><Button small icon="plus" onClick={() => setSubject('new')}>Add subject</Button></div></div>
              <Load q={subjects}>
                {(list) => list.length === 0 ? <Empty>No subjects yet.</Empty> : (
                  <div className="scroll">
                    <table className="table">
                      <thead><tr><th>Subject</th><th className="n">Credits</th><th /></tr></thead>
                      <tbody>
                        {list.map((s) => (
                          <tr key={s.id}>
                            <td><b>{s.name}</b><small>{s.code}{!s.is_active && ', not used any more'}</small></td><td className="n">{s.credits === null ? <span className="soon">Missing</span> : num(Number(s.credits))}</td>
                            <td className="end nowrap"><Button small onClick={() => setParts(s)}>Mark parts</Button> <Button small onClick={() => setSubject(s)}>Edit</Button> <IconButton icon="trash" label={`Delete ${s.name}`} onClick={() => drop(`/admin/subjects/${s.id}`, s.name)} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Load>
            </section>
            <aside>
              <div className="block-head"><h2>Sections</h2><Button small icon="plus" onClick={() => setSection('new')}>Add section</Button></div>
              <Load q={sections}>
                {(list) => list.length === 0 ? <Empty>No sections yet.</Empty> : (
                  <table className="table"><tbody>
                    {list.map((s) => (
                      <tr key={s.id}><td><b>Section {s.name}</b><small>{[s.batch_year && `Batch ${s.batch_year}`, s.seats && many(s.seats, 'seat')].filter(Boolean).join(', ')}{!s.is_active && ' not used any more'}</small></td><td className="end nowrap"><Button small onClick={() => setSection(s)}>Edit</Button> <IconButton icon="trash" label={`Delete section ${s.name}`} onClick={() => drop(`/admin/sections/${s.id}`, `section ${s.name}`)} /></td></tr>
                    ))}
                  </tbody></table>
                )}
              </Load>
            </aside>
          </div>
          {edit && <ProgramForm program={p} onClose={() => setEdit(false)} />}
          {subject && <SubjectForm program={p.id} subject={subject === 'new' ? null : subject} onClose={() => setSubject(null)} />}
          {section && <SectionForm program={p.id} section={section === 'new' ? null : section} onClose={() => setSection(null)} />}
          {importing && <ImportSubjects p={p} onClose={() => setImporting(false)} />}
          {parts && <PartsDialog subject={parts} onClose={() => setParts(null)} />}
        </>
      )}
    </Load>
  )
}

const inUse = (x: { is_active: boolean } | null) => (x ? [{ name: 'on', label: 'In use', type: 'check' as const, value: x.is_active }] : [])

function SubjectForm({ program, subject: s, onClose }: { program: number; subject: SubjectOut | null; onClose: () => void }) {
  const save = useSave((json: object) => api(s ? `/admin/subjects/${s.id}` : '/admin/subjects', { method: s ? 'PUT' : 'POST', json }), { again: ['/admin/programs', '/offerings'], done: 'Saved', quiet: true })
  return (
    <FormDialog title={s ? 'Edit subject' : 'Add subject'} onClose={onClose}
      fields={[
        { name: 'name', label: 'Name', required: true, maxLength: 150, value: s?.name },
        { name: 'code', label: 'Code', required: true, maxLength: 20, value: s?.code, half: true, hint: 'For example: CSE 215' },
        { name: 'credits', label: 'Credits', type: 'number', min: 0, value: s?.credits == null ? '' : num(Number(s.credits)), half: true, hint: 'Needed for the GPA' },
        ...inUse(s),
      ]}
      onSave={(v) => save.mutateAsync({ name: v.name, code: v.code, credits: orNull(v.credits), ...(s ? { is_active: v.on } : { program_id: program }) })} />
  )
}

function SectionForm({ program, section: s, onClose }: { program: number; section: SectionOut | null; onClose: () => void }) {
  const save = useSave((json: object) => api(s ? `/admin/sections/${s.id}` : '/admin/sections', { method: s ? 'PUT' : 'POST', json }), { again: ['/admin/programs', '/offerings'], done: 'Saved', quiet: true })
  return (
    <FormDialog title={s ? 'Edit section' : 'Add section'} onClose={onClose}
      fields={[
        { name: 'name', label: 'Name', required: true, maxLength: 20, value: s?.name, half: true, hint: 'For example: N' },
        { name: 'batch', label: 'Batch year (optional)', type: 'number', step: 1, min: 1990, max: 2100, value: s?.batch_year, half: true },
        { name: 'seats', label: 'Seats (optional)', type: 'number', step: 1, min: 1, max: 1000, value: s?.seats, hint: 'New students warns when the section is full. Empty means no limit' },
        ...inUse(s),
      ]}
      onSave={(v) => save.mutateAsync({ name: v.name, batch_year: numOrNull(v.batch), seats: numOrNull(v.seats), ...(s ? { is_active: v.on } : { program_id: program }) })} />
  )
}

const TYPES: [ComponentIn['type'], string][] = [['assignment', 'Filled from assignments'], ['discussion', 'Filled from DQs'], ['exam', 'Exam, typed by the teacher'], ['other', 'Other, typed by the teacher']]

/** What a subject's total is made of. Attendance is always a part. */
function PartsDialog({ subject, onClose }: { subject: SubjectOut; onClose: () => void }) {
  const q = useGet<PartsOut>(`/admin/subjects/${subject.id}/grade-components`)
  return <Dialog title={`Mark parts, ${subject.name}`} onClose={onClose} wide><Load q={q}>{(p) => <Parts data={p} onClose={onClose} />}</Load></Dialog>
}
function Parts({ data, onClose }: { data: PartsOut; onClose: () => void }) {
  const attendance = data.parts.find((p) => p.type === 'attendance')
  const [rows, setRows] = useState(() => data.parts.filter((p) => p.type !== 'attendance').map((p) => ({ id: p.id, name: p.name, type: p.type as ComponentIn['type'], max: num(p.max_marks) })))
  const set = (i: number, change: Partial<(typeof rows)[number]>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...change } : r)))
  const save = useSave(
    () => api(`/admin/subjects/${data.subject_id}/grade-components`, { method: 'PUT', json: { components: rows.map((r) => ({ id: r.id, name: r.name.trim(), type: r.type, max_marks: r.max })) } }),
    { again: ['/admin/subjects', '/offerings'], done: 'Mark parts saved', then: onClose },
  )
  const total = (attendance?.max_marks ?? 0) + rows.reduce((n, r) => n + (Number(r.max) || 0), 0)
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <div className="scroll">
        <table className="table inputs">
          <thead><tr><th>Part</th><th>Where the marks come from</th><th className="n">Marks</th><th /></tr></thead>
          <tbody>
            <tr><td><b>Attendance</b></td><td className="mute">Worked out by the server</td><td className="n">{num(attendance?.max_marks)}</td><td /></tr>
            {rows.map((r, i) => (
              <tr key={i}>
                <td><input aria-label="Name of the part" required maxLength={100} value={r.name} onChange={(e) => set(i, { name: e.target.value })} /></td>
                <td><select aria-label="Where the marks come from" value={r.type} onChange={(e) => set(i, { type: e.target.value as ComponentIn['type'] })}>{TYPES.map(([t, name]) => <option key={t} value={t}>{name}</option>)}</select></td>
                <td className="n"><input className="cell" type="number" min={0.01} step="any" required aria-label="Marks" value={r.max} onChange={(e) => set(i, { max: e.target.value })} /></td>
                <td className="end"><IconButton icon="trash" label={`Remove ${r.name || 'part'}`} onClick={() => setRows(rows.filter((_, j) => j !== i))} /></td>
              </tr>
            ))}
          </tbody>
          <tfoot><tr><td colSpan={2}>Total</td><td className="n">{num(total)}</td><td /></tr></tfoot>
        </table>
      </div>
      {rows.length < 20 && <Button small icon="plus" onClick={() => setRows([...rows, { id: null, name: '', type: 'exam', max: '' }])}>Add a part</Button>}
      <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={save.isPending}>Save</Button></div>
    </form>
  )
}

function ImportSubjects({ p, onClose }: { p: ProgramOut; onClose: () => void }) {
  const done = useSave(async () => {}, { again: ['/admin/programs'] })
  const list = (r: SubjectImportResult) => (
    <div className="scroll short"><table className="table"><tbody>{r.created.map((s) => <tr key={s.code}><td>{s.name}</td><td className="mute">{s.code}</td><td className="n">{s.credits === null ? <span className="soon">No credits</span> : many(Number(s.credits), 'credit')}</td></tr>)}</tbody></table></div>
  )
  return (
    <ImportDialog<SubjectImportResult> title={`Import subjects of ${p.code}`} path={`/admin/programs/${p.id}/subjects/import`} columns="subject_code, subject_name, credits" example="CSE101, Programming in Python, 3"
      help={<p>One row per subject, all for {p.name}. The code and name are needed. Credits can be empty, but the GPA needs them. If one row is wrong, nothing is added and you see every problem.</p>}
      preview={(r) => <><p><b>{many(r.created.length, 'subject')} will be added to {p.code}</b></p>{list(r)}</>}
      result={(r) => <><p><b>{many(r.created.length, 'subject')} added to {p.code}.</b></p>{list(r)}</>} onDone={() => done.mutate()} onClose={onClose} />
  )
}
