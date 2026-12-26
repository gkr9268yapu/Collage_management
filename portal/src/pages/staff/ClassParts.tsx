import { useState } from 'react'
import { api } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { many, num } from '../../lib/format'
import type { ComponentOut, Gradebook, OfferingOut, PartsOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { Button, Dialog, IconButton, Load } from '../../ui/kit'

/** On the page of a class: what its total is made of, and a button to add parts to this class. */
export function MarksOfClass({ o, canEdit }: { o: OfferingOut; canEdit: boolean }) {
  const q = useGet<PartsOut>(`/offerings/${o.id}/grade-parts`)
  const [open, setOpen] = useState(false)
  return (
    <section className="marks-of">
      <div className="block-head"><h2>Marks</h2>{canEdit && <Button small icon="plus" onClick={() => setOpen(true)}>Add or change parts</Button>}</div>
      <Load q={q}>
        {(p) => (
          <table className="table fit">
            <tbody>{p.parts.map((x, i) => <tr key={i}><td>{x.name}{x.class_only && <small>Only this class</small>}</td><td className="n">{num(x.max_marks)}</td></tr>)}</tbody>
            <tfoot><tr><td>Full marks until now</td><td className="n">{num(p.total_max)}</td></tr></tfoot>
          </table>
        )}
      </Load>
      {open && <ClassPartsDialog id={o.id} onClose={() => setOpen(false)} />}
    </section>
  )
}

export function ClassPartsDialog({ id, onClose }: { id: number; onClose: () => void }) {
  const q = useGet<Gradebook>(`/offerings/${id}/grades`) // also says who has marks already
  return <Dialog title="Extra parts of this class" onClose={onClose}><Load q={q}>{(g) => <Form g={g} onClose={onClose} />}</Load></Dialog>
}

interface Row { id: number | null; name: string; max: string }
function Form({ g, onClose }: { g: Gradebook; onClose: () => void }) {
  const id = g.offering.id
  const confirm = useConfirm()
  const mine = g.parts.filter((p) => p.class_only)
  const [rows, setRows] = useState<Row[]>(() => (mine.length ? mine.map((p) => ({ id: p.id, name: p.name, max: num(p.max_marks) })) : [{ id: null, name: '', max: '' }]))
  const set = (i: number, change: Partial<Row>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...change } : r)))
  const marked = (p: ComponentOut) => g.students.filter((s) => s.parts[g.parts.indexOf(p)] != null).length
  const save = useSave(
    (remove: boolean) => api(`/offerings/${id}/grade-parts`, { method: 'PUT', json: { remove_marks: remove, parts: rows.map((r) => ({ id: r.id, name: r.name.trim(), max_marks: r.max })) } }),
    { again: [`/offerings/${id}/grade`, '/students'], done: 'Parts saved', then: onClose },
  )
  async function submit() {
    const lost = mine.filter((p) => !rows.some((r) => r.id === p.id) && marked(p) > 0)
    if (lost.length) {
      const text = lost.map((p) => `${p.name} already has marks for ${many(marked(p), 'student')}.`).join(' ')
      if (!(await confirm({ title: `Remove ${lost.map((p) => p.name).join(' and ')}?`, text: `${text} These marks are deleted too. You can get them back in the change history of the class.`, yes: 'Remove', danger: true }))) return
    }
    save.mutate(lost.length > 0)
  }
  return (
    <form onSubmit={(e) => { e.preventDefault(); void submit() }}>
      <p>For example Class participation, 10 marks. It counts in the total of {g.offering.section.name && `section ${g.offering.section.name}`} only. You can change it at any time; all other marks stay.</p>
      {rows.length > 0 && (
        <table className="table inputs class-parts">
          <thead><tr><th>Part</th><th className="n">Full marks</th><th /></tr></thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <td><input aria-label={`Name of part ${i + 1}`} required maxLength={100} placeholder="Class participation" value={r.name} onChange={(e) => set(i, { name: e.target.value })} /></td>
                <td className="n"><input className="cell" type="number" min={0.01} max={1000} step="any" required placeholder="10" aria-label={`Full marks of part ${i + 1}`} value={r.max} onChange={(e) => set(i, { max: e.target.value })} /></td>
                <td className="end"><IconButton icon="trash" label={`Remove ${r.name || `part ${i + 1}`}`} onClick={() => setRows(rows.filter((_, j) => j !== i))} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {rows.length < 20 && <Button small icon="plus" onClick={() => setRows([...rows, { id: null, name: '', max: '' }])}>Add a part</Button>}
      <p className="mute">To give the marks, open Grades and press “Type marks” above the part.</p>
      <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={save.isPending}>Save</Button></div>
    </form>
  )
}
