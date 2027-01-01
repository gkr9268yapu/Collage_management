/** Reports, the tab Study material: what the teachers put in, how much the students open, and open questions (Stage 19).
 * For the admin and the founder. It has names of teachers, so Level 1 and management do not get it. */
import { Fragment, useState } from 'react'
import { useGet } from '../../lib/data'
import { day, isoDay, sectionName, toDate } from '../../lib/format'
import type { MaterialClass, MaterialGroup, MaterialReport, ResourceNumbers } from '../../lib/types'
import type { Cell, Sheet } from '../../lib/xlsx'
import { Icon } from '../../ui/icons'
import { Dialog, Empty, Load, TabButtons, Tag } from '../../ui/kit'
import { OpenedDialog } from '../shared/Material'

type By = 'teachers' | 'subjects'
const who = (c: MaterialClass, by: By) => (by === 'teachers' ? `${c.offering.subject.name}, ${sectionName(c.offering)}` : `${sectionName(c.offering)}${c.offering.teachers.length ? `. ${c.offering.teachers.map((t) => t.full_name).join(', ')}` : ''}`)

export function Material({ r }: { r: MaterialReport }) {
  const [by, setBy] = useState<By>('teachers')
  const [open, setOpen] = useState<number[]>([])
  const [shown, setShown] = useState<MaterialClass | null>(null)
  const rows = r[by]
  const turn = (id: number) => setOpen((old) => (old.includes(id) ? old.filter((x) => x !== id) : [...old, id]))
  return (
    <section className="rcard material" aria-label="Study material">
      <div className="block-head"><h2>Documents and links{r.session && `, ${r.session}`}</h2>
        <TabButtons value={by} onChange={(v) => { setBy(v); setOpen([]) }} items={[['teachers', 'By teacher'], ['subjects', 'By course']]} /></div>
      <p className="mute">“Opened” is how much of everything the students could open they have opened. Click a name to see the classes.</p>
      {!rows.length ? <Empty>{r.session ? 'No classes in this session.' : 'No session has started yet.'}</Empty> : (
        <div className="scroll">
          <table className="table programs">
            <thead><tr><th>{by === 'teachers' ? 'Teacher' : 'Course'}</th><th className="n">Documents</th><th className="n">Links</th><th className="n">Opened</th><th className="n">Questions</th><th className="n">Without an answer</th></tr></thead>
            <tbody>{rows.map((g) => (
              <Fragment key={g.id}>
                <tr><td><button type="button" className="name" aria-expanded={open.includes(g.id)} onClick={() => turn(g.id)}><Icon name={open.includes(g.id) ? 'down' : 'right'} size={18} />{g.name}</button></td><Numbers g={g} /></tr>
                {open.includes(g.id) && g.classes.map((c) => (
                  <tr key={c.offering.id} className="sub"><td>{c.documents + c.links ? <button type="button" className="link" onClick={() => setShown(c)}>{who(c, by)}</button> : who(c, by)}</td><Numbers g={c} /></tr>
                ))}
              </Fragment>
            ))}</tbody>
          </table>
        </div>
      )}
      {shown && <ClassMaterial c={shown} onClose={() => setShown(null)} />}
    </section>
  )
}

function Numbers({ g }: { g: MaterialGroup | MaterialClass }) {
  return (
    <>
      <td className="n">{g.documents}</td><td className="n">{g.links}</td>
      <td className="n">{g.opened_percent === null ? <span className="mute" title="Nothing to open yet">–</span> : <span className="with-bar">{g.opened_percent}%<span className="track"><i style={{ width: `${g.opened_percent}%` }} /></span></span>}</td>
      <td className="n">{g.questions}</td><td className="n">{g.open_questions > 0 ? <Tag kind="warn">{g.open_questions}</Tag> : 0}</td>
    </>
  )
}

/** One class: each document and link, and with a click the names. */
function ClassMaterial({ c, onClose }: { c: MaterialClass; onClose: () => void }) {
  const q = useGet<ResourceNumbers[]>(`/reports/material/${c.offering.id}`)
  const [id, setId] = useState<number | null>(null)
  return (
    <Dialog title={`${c.offering.subject.name}, ${sectionName(c.offering)}`} onClose={onClose} wide>
      <Load q={q}>{(rows) => (
        <div className="scroll"><table className="table">
          <thead><tr><th>Name</th><th>Added</th><th className="n">Opened by</th><th className="n">Questions</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id}><td><b>{r.title}</b><small>{r.is_link ? 'Link' : 'Document'}</small></td><td className="nowrap">{day(isoDay(toDate(r.created_at)))}</td>
              <td className="n"><button type="button" className="link" aria-label={`${r.title}: opened by ${r.opened} of ${r.students}, see who`} onClick={() => setId(r.id)}>{r.opened} of {r.students}</button></td>
              <td className="n">{r.questions}{r.open_questions > 0 && <small>{r.open_questions} without an answer</small>}</td></tr>
          ))}</tbody>
        </table></div>
      )}</Load>
      {id !== null && <OpenedDialog id={id} onClose={() => setId(null)} />}
    </Dialog>
  )
}

export function materialSheets(r: MaterialReport): Sheet[] {
  const sheet = (by: By, name: string, first: string): Sheet => ({
    name, widths: [34, 44, 14, 10, 14, 12, 20],
    rows: [[first, 'Class', 'Documents', 'Links', 'Opened (%)', 'Questions', 'Without an answer'],
      ...r[by].flatMap((g): Cell[][] => g.classes.map((c) => [g.name, who(c, by), c.documents, c.links, c.opened_percent ?? '', c.questions, c.open_questions]))],
  })
  return [sheet('teachers', 'By teacher', 'Teacher'), sheet('subjects', 'By course', 'Course')]
}
