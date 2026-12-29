/** Inquiries: everybody who asked about the college, and who has to be called again (Stage 14). The Inquiry department works
 * here; the founder only looks. */
import { useState } from 'react'
import { api, query } from '../../lib/api'
import { useGet, useSave } from '../../lib/data'
import { dayMonth, fullDate, isoDay, many, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { ApplicantChoices, InquiriesOut, InquiryOut, InquiryRow, NoteOut } from '../../lib/types'
import { useUnsaved } from '../../lib/unsaved'
import { useConfirm } from '../../ui/feedback'
import { FormDialog, orNull } from '../../ui/form'
import { Icon } from '../../ui/icons'
import { Area, Button, Empty, IconButton, Input, Load, Note, PageHead, SearchBox, TabButtons, Tag, useSettled } from '../../ui/kit'
import { Facts } from '../shared/Profile'
import { WHY, PAGE, Pages, PersonForm, Phone, StepFilters, Steps, useChosen, useSamePhone } from './common'

type Show = 'today' | 'later' | 'all'
const NONE: Record<Show, string> = { today: 'Nobody left to call today.', later: 'No call is planned for a later day.', all: 'Nobody has asked yet.' }
const again = ['/inquiries', '/applicants', '/applications', '/changes', '/reports']

function State({ p, today }: { p: InquiryRow; today: string }) {
  if (p.status === 'not_coming') return <Tag kind="bad">Not coming</Tag>
  if (p.status !== 'asked') return <Tag kind="good">{{ applied: 'Applied', accepted: 'Accepted', refused: 'Applied' }[p.status]}</Tag>
  if (!p.next_call) return <Tag kind="grey">No call planned</Tag>
  return p.next_call <= today ? <Tag kind="warn">Call today</Tag> : <Tag kind="grey">Next: {dayMonth(p.next_call)}</Tag>
}

export default function InquiriesPage() {
  const works = useMe().levels.includes('inquiry')
  const { get, open, page, choose } = useChosen()
  const [find, setFind] = useState('')
  const [adding, setAdding] = useState(false)
  const [drafts, setDrafts] = useState<Record<number, string>>({}) // half-written notes stay when another person is opened
  const show = (['later', 'all'] as const).find((x) => x === get('show')) ?? 'today'
  const program = get('program'), session = get('session')
  const words = useSettled(find.trim())
  const choices = useGet<ApplicantChoices>('/applicants/choices')
  const q = useGet<InquiriesOut>(`/inquiries${query({ show, search: words, session_id: session, program_id: program, limit: PAGE, offset: page * PAGE })}`, { keep: true })
  const same = useSamePhone()
  const add = useSave((json: object) => same((ok) => api<InquiryOut>('/inquiries', { json: { ...json, same_phone_ok: ok } })), {
    again, quiet: true, done: (p) => `${p.full_name} is added`, then: (p) => choose({ open: p.id }),
  })
  useUnsaved(Object.values(drafts).some((x) => x.trim()))
  const d = q.data
  return (
    <div className={open ? 'with-panel open' : 'with-panel'}>
      <div>
        <PageHead title="Inquiries" sub={works ? 'Everybody who asked about the college. Write what they said, and when to call again.' : 'Everybody who asked about the college. You can only look here.'}>
          {works && <Button kind="main" icon="plus" disabled={!choices.data} onClick={() => setAdding(true)}>Add inquiry</Button>}
        </PageHead>
        <Load q={q} lines={8}>
          {(x) => (
            <>
              <Steps s={x.steps} own="asked" />
              <TabButtons value={show} onChange={(v) => choose({ show: v === 'today' ? null : v, page: null, open: null })}
                items={[['today', `Call today (${x.call_today})`], ['later', `Later (${x.later})`], ['all', `All (${x.all})`]]} />
              <div className="filters">
                <SearchBox value={find} onChange={(v) => { setFind(v); choose({ page: null }) }} placeholder="Name or phone" />
                <StepFilters choices={choices.data} program={program} session={session} onChange={(more) => choose({ ...more, page: null })} />
                <span className="mute total">{many(x.total, 'person', 'people')}</span>
              </div>
              {x.inquiries.length === 0 ? <Empty>{words || program || session ? 'Nobody matches.' : NONE[show]}</Empty> : (
                <div className="scroll">
                  <table className="table pick">
                    <thead><tr><th>Name</th><th>Phone</th><th className="wide-only">First asked</th><th>State</th></tr></thead>
                    <tbody>
                      {x.inquiries.map((p) => (
                        <tr key={p.id} className={p.id === open ? 'on' : ''} onClick={() => choose({ open: p.id })}>
                          <td><button type="button" className="name">{p.full_name}</button><small>{[p.program, p.place].filter(Boolean).join(', ')}</small></td>
                          <td><Phone n={p.phone} /></td>
                          <td className="wide-only">{dayMonth(p.asked_on)}</td>
                          <td><State p={p} today={x.today} /></td>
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
      {open && (
        <aside className="panel roomy" aria-label="One person">
          <OnePerson key={open} id={open} works={works} today={d?.today ?? isoDay(new Date())} choices={choices.data}
            draft={drafts[open] ?? ''} onDraft={(v) => setDrafts((old) => ({ ...old, [open]: v }))} onClose={() => choose({ open: null })} />
        </aside>
      )}
      {adding && choices.data && (
        <PersonForm title="Add inquiry" save="Add" choices={choices.data} onClose={() => setAdding(false)}
          more={[
            { name: 'how', label: 'How did they ask?', type: 'select', value: 'phone', half: true, options: [['phone', 'By phone'], ['college', 'At the college'], ['', 'Another way']] },
            { name: 'next', label: 'Call again on (optional)', type: 'date', half: true },
            { name: 'note', label: 'What did they ask? (optional)', type: 'area', maxLength: 1000 },
          ]}
          onSave={(person, v) => add.mutateAsync({ ...person, how: orNull(v.how), next_call: orNull(v.next), note: orNull(v.note) })} />
      )}
    </div>
  )
}

interface OneProps { id: number; works: boolean; today: string; choices?: ApplicantChoices; draft: string; onDraft: (v: string) => void; onClose: () => void }
function OnePerson({ id, ...rest }: OneProps) {
  const q = useGet<InquiryOut>(`/inquiries/${id}`)
  return <><Load q={q}>{(p) => <Details key={p.next_call} p={p} {...rest} />}</Load>{q.error && <Button onClick={rest.onClose}>Close</Button>}</>
}

function Details({ p, works, today, choices, draft, onDraft, onClose }: { p: InquiryOut } & Omit<OneProps, 'id'>) {
  const confirm = useConfirm(), same = useSamePhone()
  // the day of today's call is over with this note: without a new day no call is planned
  const [day, setDay] = useState(p.next_call && p.next_call > today ? p.next_call : '')
  const [form, setForm] = useState<'edit' | 'not_coming' | null>(null)
  const path = `/inquiries/${p.id}`, text = draft.trim(), asked = p.status === 'asked'
  const save = useSave(() => api(`${path}/notes`, { json: { text: text || null, next_call: day || null } }), { again, done: 'Saved', then: () => onDraft('') })
  const send = useSave(async () => {
    if (text) { await api(`${path}/notes`, { json: { text, next_call: p.next_call } }); onDraft('') } // what is written goes along
    await api(`${path}/send`, { method: 'POST' })
  }, { again })
  const step = useSave((what: 'open-again' | 'take-back') => api(`${path}/${what}`, { method: 'POST' }), { again, done: `${p.full_name} is on the list Call today again` })
  const leave = useSave((json: object) => api(`${path}/not-coming`, { json }), { again, quiet: true, done: 'Marked as not coming' })
  const change = useSave((json: object) => same((ok) => api(path, { method: 'PUT', json: { ...json, how: p.how, same_phone_ok: ok } })), { again, quiet: true, done: 'Saved' })
  const remove = useSave(() => api(path, { method: 'DELETE' }), { again, done: `${p.full_name} is deleted`, then: onClose })
  const askRemove = async () => {
    if (await confirm({ title: `Delete ${p.full_name}?`, text: 'Use this for something written by mistake. Somebody who does not want to come any more is “Not coming”.', yes: 'Delete', danger: true })) remove.mutate()
  }
  const busy = save.isPending || send.isPending || step.isPending || remove.isPending
  return (
    <>
      <div className="panel-head">
        <div><h2>{p.full_name}</h2><p className="mute">First asked {fullDate(p.asked_on)}{p.how && (p.how === 'phone' ? ', by phone' : ', at the college')}</p></div>
        {works && (asked || p.status === 'not_coming') && choices && <IconButton icon="edit" label="Edit the person" onClick={() => setForm('edit')} />}
        <IconButton icon="x" label="Close details" onClick={onClose} />
      </div>
      <a className="btn call-btn" href={`tel:${p.phone.replace(/[^\d+]/g, '')}`}><Icon name="call" size={19} />{p.phone}</a>
      <Facts rows={[['Program', p.program], ['Wants to start in', p.session], ['Home', p.place], ['Gender', p.gender], ...(p.wish ? [['Wish', p.wish] as [string, string]] : [])]} />

      {p.status === 'not_coming' && <Note kind="warn"><b>Not coming: {WHY[p.left_why!]}</b>{p.left_text && <p>{p.left_text}</p>}</Note>}
      {p.status === 'applied' && <Note kind="good">With admission now. The name, phone and notes went along, so nobody types them again.</Note>}
      {p.status === 'accepted' && <Note kind="good">Admission accepted {p.full_name}.</Note>}
      {p.status === 'refused' && <Note>Admission has answered this application.</Note>}
      {works && p.status === 'not_coming' && <Button disabled={busy} busy={step.isPending} onClick={() => step.mutate('open-again')}>Open again</Button>}
      {works && p.can_take_back && <Button disabled={busy} busy={step.isPending} onClick={() => step.mutate('take-back')}>Take it back</Button>}

      {works && asked && (
        <form className="call-form" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
          <Area label="What did they say?" placeholder="Write a short note" rows={3} maxLength={1000} value={draft} onChange={(e) => onDraft(e.target.value)} />
          <Input label="Call again on" type="date" min={today} value={day} onChange={(e) => setDay(e.target.value)} hint="Empty: no call is planned" />
          <div className="two-buttons">
            <Button type="submit" busy={save.isPending} disabled={busy || (!text && day === (p.next_call ?? ''))}>Save note</Button>
            <Button kind="main" busy={send.isPending} disabled={busy} onClick={() => send.mutate()}>Send to admission</Button>
          </div>
        </form>
      )}

      <h3>Notes</h3>
      <Notes path={path} notes={p.notes} works={works} />
      {works && (asked || p.can_delete) && (
        <div className="panel-tools">
          {asked && <Button disabled={busy} onClick={() => setForm('not_coming')}>Not coming</Button>}
          {p.can_delete && <Button kind="quiet" className="bad-text" disabled={busy} onClick={askRemove}>Delete</Button>}
        </div>
      )}
      {form === 'edit' && choices && <PersonForm title={`Edit ${p.full_name}`} choices={choices} person={p} onClose={() => setForm(null)} onSave={(json) => change.mutateAsync(json)} />}
      {form === 'not_coming' && (
        <FormDialog title={`${p.full_name} is not coming`} onClose={() => setForm(null)} intro="You can open the inquiry again at any time."
          fields={(v) => [
            { name: 'why', label: 'Why?', type: 'select', value: 'other_college', options: Object.entries(WHY) },
            { name: 'text', label: v.why === 'other' ? 'The reason' : 'More about it (optional)', maxLength: 300, required: v.why === 'other' },
          ]}
          onSave={(v) => leave.mutateAsync({ why: v.why, text: orNull(v.text) })} />
      )}
    </>
  )
}

function Notes({ path, notes, works }: { path: string; notes: NoteOut[]; works: boolean }) {
  const confirm = useConfirm()
  const [edit, setEdit] = useState<NoteOut | null>(null)
  const change = useSave((text: unknown) => api(`${path}/notes/${edit!.id}`, { method: 'PUT', json: { text } }), { again, quiet: true, done: 'Saved' })
  const remove = useSave((n: NoteOut) => api(`${path}/notes/${n.id}`, { method: 'DELETE' }), { again, done: 'Deleted' })
  const ask = async (n: NoteOut) => { if (await confirm({ title: 'Delete this note?', text: 'The text stays in the change history.', yes: 'Delete', danger: true })) remove.mutate(n) }
  if (!notes.length) return <p className="mute">No notes yet.</p>
  return (
    <>
      <ul className="call-notes">
        {notes.map((n) => (
          <li key={n.id}>
            <div><p className="pre">{n.text}</p><small>{n.by}, {whenIn(n.at)}</small></div>
            {works && <><IconButton icon="edit" label={`Correct the note of ${whenIn(n.at)}`} onClick={() => setEdit(n)} /><IconButton icon="trash" label={`Delete the note of ${whenIn(n.at)}`} disabled={remove.isPending} onClick={() => ask(n)} /></>}
          </li>
        ))}
      </ul>
      {edit && <FormDialog title="Correct the note" onClose={() => setEdit(null)} fields={[{ name: 'text', label: 'Note', type: 'area', value: edit.text, required: true, maxLength: 1000 }]} onSave={(v) => change.mutateAsync(v.text)} />}
    </>
  )
}
