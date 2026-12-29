/** Applications: collect and check the documents, then accept or refuse (Stage 14). The Admission department works here; the
 * founder only looks. Nobody else can open the files. */
import { useState } from 'react'
import { api, formOf, query } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { dayMonth, fullDate, isoDay, many, toDate, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { ApplicantChoices, ApplicantFile, ApplicationOut, ApplicationRow, ApplicationsOut, FileOut, PaperOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { useFileViewer } from '../../ui/files'
import { FormDialog, orNull } from '../../ui/form'
import { Icon } from '../../ui/icons'
import { Button, Check, Empty, FileButton, IconButton, Load, Note, PageHead, SearchBox, TabButtons, Tag, useSettled } from '../../ui/kit'
import { box } from '../admin/People'
import { DetailGroups, Facts } from '../shared/Profile'
import { PAGE, Pages, PersonForm, Phone, programOptions, sessionOptions, StepFilters, Steps, useChosen, useSamePhone } from './common'

type Show = 'waiting' | 'accepted' | 'refused'
const NONE: Record<Show, string> = { waiting: 'No application is waiting.', accepted: 'Nobody is accepted yet.', refused: 'Nobody was refused.' }
const KINDS = '.pdf,.jpg,.jpeg,.png'
const again = ['/applications', '/applicants', '/inquiries', '/new-students', '/changes', '/reports']
const localDay = (at: string) => isoDay(toDate(at))

function State({ p }: { p: ApplicationRow }) {
  if (p.status === 'accepted') return <Tag kind="good">Accepted</Tag>
  if (p.status === 'refused') return <Tag kind="bad">Refused</Tag>
  if (p.missing) return p.papers_asked ? <Tag kind="grey">Asked for papers</Tag> : <Tag kind="warn">{p.missing} missing</Tag>
  return p.unchecked ? <Tag>Ready to check</Tag> : <Tag kind="good">Ready to accept</Tag>
}

export default function ApplicationsPage() {
  const works = useMe().levels.includes('admission')
  const { get, open, page, choose } = useChosen()
  const [find, setFind] = useState('')
  const [adding, setAdding] = useState(false)
  const show = (['accepted', 'refused'] as const).find((x) => x === get('show')) ?? 'waiting'
  const program = get('program'), session = get('session')
  const words = useSettled(find.trim())
  const choices = useGet<ApplicantChoices>('/applicants/choices')
  const q = useGet<ApplicationsOut>(`/applications${query({ show, search: words, session_id: session, program_id: program, limit: PAGE, offset: page * PAGE })}`, { keep: true })
  const same = useSamePhone()
  const add = useSave((json: object) => same((ok) => api<ApplicationOut>('/applications', { json: { ...json, same_phone_ok: ok } })), {
    again, quiet: true, done: (p) => `${p.full_name} is added`, then: (p) => choose({ open: p.id, show: null }),
  })
  return (
    <div className={open ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead title="Applications" sub={works ? 'Collect and check the documents, then accept or refuse.' : 'Everybody who applied, with their documents. You can only look here.'}>
          {works && <Button kind="main" icon="plus" disabled={!choices.data} onClick={() => setAdding(true)}>Add application</Button>}
        </PageHead>
        <Load q={q} lines={8}>
          {(x) => (
            <>
              <Steps s={x.steps} own="applied" />
              <TabButtons value={show} onChange={(v) => choose({ show: v === 'waiting' ? null : v, page: null, open: null })}
                items={[['waiting', `Waiting (${x.waiting})`], ['accepted', `Accepted (${x.accepted})`], ['refused', `Refused (${x.refused})`]]} />
              <div className="filters">
                <SearchBox value={find} onChange={(v) => { setFind(v); choose({ page: null }) }} placeholder="Name or phone" />
                <StepFilters choices={choices.data} program={program} session={session} onChange={(more) => choose({ ...more, page: null })} />
                <span className="mute total">{many(x.total, 'person', 'people')}</span>
              </div>
              {x.applications.length === 0 ? <Empty>{words || program || session ? 'Nobody matches.' : NONE[show]}</Empty> : (
                <div className="scroll">
                  <table className="table pick">
                    <thead><tr><th>Name</th><th>Program</th><th>Applied</th><th>State</th></tr></thead>
                    <tbody>
                      {x.applications.map((p) => (
                        <tr key={p.id} className={p.id === open ? 'on' : ''} onClick={() => choose({ open: p.id })}>
                          <td><button type="button" className="name">{p.full_name}</button></td>
                          <td>{p.program}</td><td>{dayMonth(localDay(p.applied_at))}</td><td><State p={p} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <Pages page={page} total={x.total} onPage={(n) => choose({ page: n || null })} />
            </>
          )}
        </Load>
      </div>
      {open && <aside className="panel roomy" aria-label="One application"><One key={open} id={open} works={works} choices={choices.data} onClose={() => choose({ open: null })} /></aside>}
      {adding && choices.data && (
        <PersonForm title="Add application" save="Add" choices={choices.data} onClose={() => setAdding(false)}
          intro="For somebody who comes directly to admission. Whoever asked before comes from Inquiry." onSave={(person) => add.mutateAsync(person)} />
      )}
    </div>
  )
}

interface OneProps { works: boolean; choices?: ApplicantChoices; onClose: () => void }
function One({ id, ...rest }: OneProps & { id: number }) {
  const q = useGet<ApplicationOut>(`/applications/${id}`)
  return <><Load q={q}>{(p) => <Details p={p} {...rest} />}</Load>{q.error && <Button onClick={rest.onClose}>Close</Button>}</>
}

const ASK = {
  refuse: { title: 'Refuse this application?', save: 'Refuse', intro: 'You can undo this later.' },
  undo: { title: 'Undo the answer?', save: 'Undo', intro: 'The application waits again. The reason stays in the change history.' },
}

function Details({ p, works, choices, onClose }: { p: ApplicationOut } & OneProps) {
  const confirm = useConfirm()
  const [form, setForm] = useState<'edit' | 'refuse' | 'undo' | null>(null)
  const path = `/applications/${p.id}`
  const waiting = p.status === 'applied', may = works && waiting
  const needed = p.papers.filter((x) => x.needed), right = needed.filter((x) => x.right).length
  const ready = p.papers.every((x) => x.right) // the server checks it again
  const save = useSave(({ to, ...more }: { to: string; method?: string; json?: object; form?: FormData }) => api(path + to, { method: 'POST', ...more }), { again })
  const answer = useSave(({ what, reason }: { what: 'refuse' | 'undo'; reason: unknown }) => api(`${path}/${what}`, { json: { reason } }), { again, quiet: true })
  const change = useSave((json: object) => api(path, { method: 'PUT', json }), { again, quiet: true, done: 'Saved' })
  const remove = useSave(() => api(path, { method: 'DELETE' }), { again, done: `${p.full_name} is deleted`, then: onClose })
  const { show, viewer } = useFileViewer((f) => `${path}/documents/${f.id}/file`)
  const askRemove = async () => {
    if (await confirm({ title: `Delete ${p.full_name}?`, text: 'Use this for something written by mistake.', yes: 'Delete', danger: true })) remove.mutate()
  }
  const busy = save.isPending || remove.isPending
  const fields = p.details.flatMap((g) => g.fields)
  return (
    <>
      <div className="panel-head">
        <div><h2>{p.full_name}</h2><p className="mute">{p.program}. Applied {fullDate(localDay(p.applied_at))}{p.direct && ', came directly'}</p></div>
        <IconButton icon="x" label="Close details" onClick={onClose} />
      </div>
      {p.status === 'accepted' && <Note kind="good">{p.is_student ? <>Accepted. The admin has chosen a section, so {p.full_name} is a student now.</> : <>Accepted. {p.full_name} is in the admin’s list New students now.</>}</Note>}
      {p.status === 'refused' && <Note kind="bad"><b>Refused.</b> {p.answer}</Note>}
      {waiting && p.answer && <Note>The answer was taken back: {p.answer}</Note>}
      {!waiting && works && !p.is_student && <Button className="undo-btn" disabled={busy} onClick={() => setForm('undo')}>Undo</Button>}

      <div className="block-head papers-head"><h3>Documents</h3><span className="mute">{right} of {needed.length} checked</span></div>
      <ul className="papers">{p.papers.map((x) => (
        <Paper key={x.kind_id} x={x} may={may} busy={busy} onOpen={show}
          onAdd={(file) => save.mutate({ to: '/documents', form: formOf({ kind_id: String(x.kind_id), file }) })}
          onRight={(f, yes) => save.mutate({ to: `/documents/${f.id}`, method: 'PUT', json: { right: yes } })}
          onRemove={(f) => save.mutate({ to: `/documents/${f.id}`, method: 'DELETE' })} />
      ))}</ul>
      {may && p.removed.length > 0 && (
        <details className="removed"><summary>{many(p.removed.length, 'removed file')}</summary>
          <ul className="lines">{p.removed.map((f) => <li key={f.id} className="spread"><span>{f.name}<small className="mute"> {p.removed_from[f.id]}</small></span><Button small disabled={busy} onClick={() => save.mutate({ to: `/documents/${f.id}/put-back` })}>Put back</Button></li>)}</ul>
        </details>
      )}
      {may && (
        <>
          <div className="panel-tools answers">
            <Button kind="main" disabled={busy || !ready} onClick={() => save.mutate({ to: '/accept' })}>Accept student</Button>
            {p.papers_asked
              ? <Note>Marked as asked. Add the files here when they arrive. <button type="button" className="link" disabled={busy} onClick={() => save.mutate({ to: '/papers-asked', json: { asked: false } })}>Undo</button></Note>
              : p.missing > 0 && <Button disabled={busy} onClick={() => save.mutate({ to: '/papers-asked', json: { asked: true } })}>Ask for missing papers</Button>}
            <Button kind="quiet" className="bad-text" disabled={busy} onClick={() => setForm('refuse')}>Refuse</Button>
          </div>
          <p className="mute small-print">{ready ? 'Every document is checked.' : 'Accept opens when every document is checked.'} Only admission and the founder can open these files.</p>
        </>
      )}

      <h3>Person</h3>
      <dl className="facts"><div><dt>Phone</dt><dd><Phone n={p.phone} /></dd></div></dl>
      <Facts rows={[['Wants to start in', p.session], ['Wish', p.wish]]} />
      <details className="removed"><summary>All details ({fields.filter((f) => f.value).length} of {fields.length} filled in)</summary><DetailGroups groups={p.details} /></details>
      {works && !p.is_student && p.status !== 'refused' && choices && <Button icon="edit" onClick={() => setForm('edit')}>Fill in the details</Button>}

      {p.notes.length > 0 && <><h3>Notes from Inquiry</h3><ul className="call-notes">{p.notes.map((n) => <li key={n.id}><div><p className="pre">{n.text}</p><small>{n.by}, {whenIn(n.at)}</small></div></li>)}</ul></>}
      {works && p.can_delete && <div className="panel-tools"><Button kind="quiet" className="bad-text" disabled={busy} onClick={askRemove}>Delete</Button></div>}
      {viewer}
      {(form === 'refuse' || form === 'undo') && (
        <FormDialog {...ASK[form]} onClose={() => setForm(null)} fields={[{ name: 'reason', label: 'Reason', type: 'area', required: true, maxLength: 500 }]}
          onSave={(v) => answer.mutateAsync({ what: form, reason: v.reason })} />
      )}
      {form === 'edit' && choices && (
        <FormDialog title={`Details of ${p.full_name}`} onClose={() => setForm(null)} intro="These details become the record of the student later."
          fields={[
            { name: '_name', label: 'Full name', value: p.full_name, required: true, maxLength: 150, half: true },
            { name: '_program', label: 'Program', type: 'select', value: p.program_id, required: true, half: true, options: programOptions(choices, { id: p.program_id, name: p.program }) },
            { name: '_session', label: 'Wants to start in', type: 'select', value: p.academic_session_id, half: true, options: sessionOptions(choices, p.academic_session_id) },
            { name: '_wish', label: 'Wish (optional)', value: p.wish, maxLength: 200, half: true },
          ]}
          groups={(v) => p.details.map((g) => ({ title: g.title, fields: g.fields.map((f) => box(f, v)) }))}
          onSave={(v) => change.mutateAsync({
            full_name: v._name, program_id: Number(v._program), academic_session_id: v._session ? Number(v._session) : null, wish: orNull(v._wish),
            details: Object.fromEntries(fields.filter((f) => v[f.key] !== (f.value ?? '')).map((f) => [f.key, orNull(v[f.key])])),
          })} />
      )}
    </>
  )
}

function Paper({ x, may, busy, onOpen, onAdd, onRight, onRemove }: {
  x: PaperOut; may: boolean; busy: boolean; onOpen: (f: FileOut) => void; onAdd: (f: File) => void; onRight: (f: ApplicantFile, right: boolean) => void; onRemove: (f: ApplicantFile) => void
}) {
  return (
    <li className={x.right ? 'right' : ''}>
      <div className="spread"><b><Icon name={x.right ? 'approve' : 'doc'} size={20} />{x.name}</b>
        {x.files.length === 0 && !may && <Tag kind="warn">Missing</Tag>}
        {may && x.needed && <span className="nowrap">{x.files.length === 0 && <Tag kind="warn">Missing</Tag>} <FileButton small icon="up" accept={KINDS} disabled={busy} aria-label={`Add a file: ${x.name}`} onFiles={([f]) => onAdd(f!)}>{x.files.length ? 'Add another' : 'Add file'}</FileButton></span>}
      </div>
      {!x.needed && <small className="mute">Not on the list any more</small>}
      {x.files.map((f) => (
        <div key={f.id} className="paper-file">
          <button type="button" className="link clip" title={f.name} aria-label={`Open ${f.name}`} onClick={() => onOpen(f)}>{f.name}</button>
          {may ? <><Check checked={f.right} disabled={busy} onChange={(e) => onRight(f, e.target.checked)} label="It is right" /><IconButton icon="trash" label={`Remove ${f.name}`} disabled={busy} onClick={() => onRemove(f)} /></>
            : <Tag kind={f.right ? 'good' : 'grey'}>{f.right ? 'Checked' : 'Not checked'}</Tag>}
        </div>
      ))}
    </li>
  )
}
