/** Notices (Stage 19): the chat "Notices" on top of Announcements. The admin writes to everybody or to a part of the
 * college, a teacher to the own classes. Everybody else only reads. */
import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { isAdmin } from '../../lib/access'
import { api, formOf, type ApiError } from '../../lib/api'
import { keyOf, newOnBell, useAsk, useGet, useSave } from '../../lib/data'
import { day, fileSize, isoDay, longDay, many, when, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { AudienceIn, Choice, ComingUp, NoticeChoices, NoticeCount, NoticeOut, NoticeReader, NoticeReaders, NoticesChat, NoticesPage } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { ChatPhoto, DocCard, FILE_KINDS, FileList, Linked, MAX_BYTES } from '../../ui/files'
import { FormDialog, orNull } from '../../ui/form'
import { Icon } from '../../ui/icons'
import { Area, Avatar, Button, Check, Dialog, Empty, FileButton, IconButton, Input, Load, Note, PageHead, Person, SearchBox, Select, Tag } from '../../ui/kit'

export const useNoticesChat = (every = 60_000) => useGet<NoticesChat>('/notices/chat', { every })

/** For people without class chats: the founder, HR, Reception and the others of the office. */
export default function NoticesOnlyPage() {
  return <div className="chat-page alone"><PageHead title="Notices" sub="What the college wrote to you." /><div className="chat"><NoticesRoom /></div></div>
}

/** The button for who may write. */
export function NewNotice() {
  const go = useNavigate()
  const { data } = useNoticesChat()
  const [open, setOpen] = useState(false)
  if (!data?.can_write) return null
  return <><Button kind="main" icon="plus" onClick={() => setOpen(true)}>New notice</Button>{open && <NoticeDialog college={data.can_write === 'college'} onClose={() => setOpen(false)} onSent={() => go('/notices')} />}</>
}

export function NoticesRoom() {
  const cache = useQueryClient()
  const list = useRef<HTMLDivElement>(null)
  const fresh = useRef(new Set<number>()) // new when I came: they stay marked while I am here
  const q = useInfiniteQuery<NoticesPage, ApiError, { pages: NoticesPage[] }, readonly unknown[], number | null>({
    queryKey: [...keyOf('/notices'), 'pages'],
    queryFn: ({ pageParam, signal }) => api<NoticesPage>(`/notices${pageParam ? `?before=${pageParam}` : ''}`, { signal }),
    initialPageParam: null,
    getNextPageParam: (last) => (last.has_more ? last.notices.at(-1)!.id : undefined),
    refetchInterval: 20_000,
    staleTime: 0,
  })
  const rows = (q.data?.pages.flatMap((p) => p.notices) ?? []).reverse() // like a chat: the newest at the bottom
  const unread = rows.filter((n) => n.is_new).map((n) => n.id)
  unread.forEach((id) => fresh.current.add(id))
  const ids = unread.join(), last = rows.at(-1)?.id
  useLayoutEffect(() => { if (last && list.current) list.current.scrollTop = list.current.scrollHeight }, [last])
  useEffect(() => {
    if (!ids) return
    void api('/notices/opened', { json: { ids: ids.split(',').map(Number) } })
      .then(() => Promise.all([cache.invalidateQueries({ queryKey: keyOf('/notices') }), newOnBell(cache)]))
      .catch(() => {})
  }, [ids, cache])
  return (
    <section className="room" aria-label="Notices">
      <header>
        <Link to="/chats" className="icon-btn room-back" aria-label="All chats"><Icon name="left" /></Link>
        <div><h2>Notices</h2><small>From the college and your teachers. Nobody answers here.</small></div>
      </header>
      <div className="messages" ref={list}>
        {q.hasNextPage && <Button small busy={q.isFetchingNextPage} onClick={() => void q.fetchNextPage()}>Show older notices</Button>}
        {q.error && !q.data ? <Empty action={<Button onClick={() => void q.refetch()}>Try again</Button>}>{q.error.message}</Empty>
          : !q.data ? <div className="loading" role="status" aria-label="Loading"><i /><i /><i /></div>
          : rows.length === 0 ? <Empty>No notices yet.</Empty>
          : rows.map((n) => <Notice key={n.id} n={n} fresh={fresh.current.has(n.id)} />)}
      </div>
    </section>
  )
}

function Notice({ n, fresh }: { n: NoticeOut; fresh: boolean }) {
  const confirm = useConfirm()
  const [editing, setEditing] = useState(false)
  const [who, setWho] = useState(false)
  const save = useSave((v: { body: string; event_date: string | null }) => api(`/notices/${n.id}`, { method: 'PUT', json: v }), { again: ['/notices', '/me/home'], done: 'Saved', quiet: true })
  const remove = useSave(() => api(`/notices/${n.id}`, { method: 'DELETE' }), { again: ['/notices', '/me/home'], done: 'Notice removed' })
  const photo = n.file?.mime_type.startsWith('image/') && n.file.mime_type !== 'image/heic'
  async function ask() {
    if (await confirm({ title: 'Remove this notice?', text: 'It is gone for everybody, also from Home and the bell. You can get it back in the change history.', yes: 'Remove', danger: true })) remove.mutate()
  }
  return (
    <article className={fresh ? 'notice fresh' : 'notice'}>
      <header>
        <Avatar person={n.writer} />
        <div><b>{n.writer.full_name}</b> <Tag>{n.as_admin ? 'Admin' : 'Teacher'}</Tag>{fresh && <> <Tag kind="warn">New</Tag></>}<small>For: {n.sent_to}</small></div>
        <small className="mute">{when(n.created_at)}{n.changed_at && <><br />Changed {whenIn(n.changed_at)}</>}</small>
      </header>
      {n.event_date && <p className="event"><Icon name="week" size={18} /><b>{longDay(n.event_date)}</b></p>}
      {n.body && <p className="pre"><Linked text={n.body} /></p>}
      {n.file && (photo ? <><ChatPhoto file={n.file} /><FileList files={[n.file]} /></> : <DocCard file={n.file} />)}
      {(n.people !== null || n.can_change) && (
        <footer>
          {n.people !== null && <button type="button" className="link" onClick={() => setWho(true)}>Opened by {n.opened} of {n.people}</button>}
          {n.can_change && <span><IconButton icon="edit" label="Change this notice" onClick={() => setEditing(true)} /><IconButton icon="trash" label="Remove this notice" disabled={remove.isPending} onClick={() => void ask()} /></span>}
        </footer>
      )}
      {who && <Readers id={n.id} onClose={() => setWho(false)} />}
      {editing && (
        <FormDialog title="Change notice" intro={`For: ${n.sent_to}. It then says “changed” and counts as new again, without another notification.`} onClose={() => setEditing(false)}
          fields={[{ name: 'body', label: 'Text', type: 'area', value: n.body, maxLength: 4000, required: !n.file }, { name: 'event_date', label: 'Date (optional)', type: 'date', value: n.event_date, hint: 'It stands on Home until this day is over' }]}
          onSave={(v) => save.mutateAsync({ body: String(v.body).trim(), event_date: orNull(v.event_date) as string | null })} />
      )}
    </article>
  )
}

function Readers({ id, onClose }: { id: number; onClose: () => void }) {
  const q = useGet<NoticeReaders>(`/notices/${id}/people`)
  const row = (r: NoticeReader) => <li key={r.person.id}><Person person={r.person} sub={r.opened_at ? when(r.opened_at) : r.person.login_id} /></li>
  return (
    <Dialog title="Who opened this notice" onClose={onClose}>
      <Load q={q}>
        {(d) => (
          <div className="readers">
            <h3>Not opened yet, {d.not_opened.length}</h3>
            {d.not_opened.length ? <ul>{d.not_opened.map(row)}</ul> : <p className="mute">Everybody has opened it.</p>}
            <h3>Opened, {d.opened.length}</h3>
            {d.opened.length ? <ul>{d.opened.map(row)}</ul> : <p className="mute">Nobody yet.</p>}
          </div>
        )}
      </Load>
    </Dialog>
  )
}

// ---------- writing ----------
type Audience = AudienceIn['audience']
const AUDIENCE: [Audience, string][] = [['all', 'Everybody'], ['programs', 'Programs'], ['sections', 'Sections'], ['subjects', 'Subjects'], ['classes', 'Classes']]

/** "84 students and 6 teachers" */
export function peopleText(c: NoticeCount): string {
  const parts = [c.students && many(c.students, 'student'), c.teachers && many(c.teachers, 'teacher'), c.others && many(c.others, 'other employee')].filter(Boolean)
  return parts.length ? parts.join(', ').replace(/, ([^,]*)$/, ' and $1') : 'Nobody'
}

function NoticeDialog({ college, onClose, onSent }: { college: boolean; onClose: () => void; onSent: () => void }) {
  const admin = isAdmin(useMe())
  const choices = useGet<NoticeChoices>('/notices/choices')
  const [audience, setAudience] = useState<Audience>(college ? 'all' : 'classes')
  const [ids, setIds] = useState<number[]>([])
  const [staff, setStaff] = useState(false)
  const [body, setBody] = useState('')
  const [date, setDate] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const ready = audience === 'all' || ids.length > 0
  const count = useAsk<NoticeCount>('/notices/count', ready ? { audience, ids, with_staff: audience === 'all' && staff } : null)
  const all = count.data ? count.data.students + count.data.teachers + count.data.others : 0
  const send = useSave(
    () => api('/notices', { form: formOf({ audience, ids: ids.join(','), with_staff: String(audience === 'all' && staff), body: body.trim(), event_date: date || null, file }) }),
    { again: ['/notices', '/me/home'], done: `Notice sent to ${many(all, 'person', 'people')}`, quiet: true, then: () => { onClose(); onSent() } },
  )
  function submit(e: FormEvent) {
    e.preventDefault()
    const wrong = !ready ? 'Choose who gets this notice.' : !body.trim() && !file ? 'Write a text, or add a file.' : null
    setProblem(wrong)
    if (!wrong) send.mutate()
  }
  const pick = (f: File | undefined) => { if (f) { const big = f.size > MAX_BYTES; setProblem(big ? `${f.name} is bigger than 10 MB.` : null); if (!big) setFile(f) } }
  const error = problem ?? send.error?.message
  return (
    <Dialog title="New notice" onClose={() => !send.isPending && onClose()}>
      <form className="new-notice" onSubmit={submit}>
        {college && <Select label="Who gets it" value={audience} onChange={(e) => { setAudience(e.target.value as Audience); setIds([]) }}>{AUDIENCE.map(([k, name]) => <option key={k} value={k}>{name}</option>)}</Select>}
        {audience === 'all' ? <Check label={<>Also all other employees<small>HR, Reception, Management and the other offices</small></>} checked={staff} onChange={(e) => setStaff(e.target.checked)} />
          : <Load q={choices} lines={3}>{(c) => <Choose key={audience} list={c[audience]} programs={audience === 'programs' ? [] : c.programs} what={college ? AUDIENCE.find(([k]) => k === audience)![1] : 'My classes'} ids={ids} onChange={setIds} />}</Load>}
        <Area label="Text" rows={5} maxLength={4000} value={body} onChange={(e) => setBody(e.target.value)} />
        <div className="attach pick"><div className="spread">
          <span>{file ? <><b>{file.name}</b> <small>{fileSize(file.size)}</small></> : <><b>Photo or file (optional)</b> <small>up to 10 MB</small></>}</span>
          <span className="row-actions">{file && <Button small kind="quiet" onClick={() => setFile(null)}>Remove</Button>}<FileButton small icon="clip" accept={FILE_KINDS} onFiles={([f]) => pick(f)}>{file ? 'Choose another' : 'Choose a file'}</FileButton></span>
        </div></div>
        <Input label="Date of the event (optional)" type="date" min={isoDay(new Date())} value={date} onChange={(e) => setDate(e.target.value)} hint="It then stands on Home until this day is over" />
        <Note>A notice does not cancel a class. {admin ? <>Do that in <Link to="/class-control">Class control</Link>.</> : 'Ask the admin for that.'}</Note>
        {error && <Note kind="bad">{error}</Note>}
        <p className="gets" role="status">{!ready ? 'Nobody is chosen yet.' : count.error ? count.error.message : count.data ? <><b>{peopleText(count.data)}</b> get this notice.</> : 'Counting…'}</p>
        <div className="dialog-actions"><Button disabled={send.isPending} onClick={onClose}>Cancel</Button><Button type="submit" kind="main" icon="send" busy={send.isPending} disabled={ready && (!count.data || all === 0)}>Send</Button></div>
      </form>
    </Dialog>
  )
}

const MANY = 8
/** Ticks for programs, sections, subjects or classes; with a filter when there are many. */
function Choose({ list, programs, what, ids, onChange }: { list: Choice[]; programs: Choice[]; what: string; ids: number[]; onChange: (ids: number[]) => void }) {
  const [find, setFind] = useState('')
  const [program, setProgram] = useState('')
  const shown = list.filter((c) => (!program || c.program_id === Number(program)) && c.name.toLowerCase().includes(find.trim().toLowerCase()))
  const all = shown.length > 0 && shown.every((c) => ids.includes(c.id))
  if (!list.length) return <Note>There is nothing to choose here in this session.</Note>
  return (
    <fieldset className="choose">
      <legend>{what}{ids.length > 0 && `, ${ids.length} chosen`}</legend>
      {list.length > MANY && (
        <div className="spread">
          <SearchBox value={find} onChange={setFind} placeholder="Find" />
          {programs.length > 1 && <label className="filter"><span>Program</span><select value={program} onChange={(e) => setProgram(e.target.value)}><option value="">All</option>{programs.map((p) => <option key={p.id} value={p.id}>{p.name.split(' · ')[0]}</option>)}</select></label>}
        </div>
      )}
      <div className="choices">
        {shown.length > 1 && <Check label={<b>All {shown.length}</b>} checked={all} onChange={() => { const now = shown.map((c) => c.id); onChange(all ? ids.filter((i) => !now.includes(i)) : [...new Set([...ids, ...now])]) }} />}
        {shown.map((c) => <Check key={c.id} label={c.name} checked={ids.includes(c.id)} onChange={(e) => onChange(e.target.checked ? [...ids, c.id] : ids.filter((i) => i !== c.id))} />)}
        {!shown.length && <p className="mute">Nothing found.</p>}
      </div>
    </fieldset>
  )
}

// ---------- Home ----------
/** Notices with a date that is not over yet. Nothing at all when there are none. */
export function ComingUpCard({ rows = [] }: { rows?: ComingUp[] }) {
  if (!rows.length) return null
  return (
    <section className="block coming" aria-labelledby="coming-up">
      <h2 id="coming-up">Coming up</h2>
      <ul>
        {rows.map((c) => (
          <li key={c.id}>
            <Link to="/notices"><b className="nowrap">{c.event_date === isoDay(new Date()) ? 'Today' : day(c.event_date)}</b><span><em>{c.text}</em><small>For: {c.sent_to}</small></span></Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
