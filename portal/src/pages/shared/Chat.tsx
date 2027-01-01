import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { api, formOf, query } from '../../lib/api'
import { keyOf, newOnBell, useGet, useSave } from '../../lib/data'
import { ago, clock, fromInput, isoDay, longDay, many, toDate, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import { SessionPicker, useSessions } from '../../lib/sessions'
import type { ChatOut, MessageOut, MessagesPage, PollOut, VoterOut } from '../../lib/types'
import { useToast } from '../../ui/feedback'
import { ChatPhoto, DocCard, FILE_KINDS, FileList, Linked, MAX_BYTES } from '../../ui/files'
import { Icon } from '../../ui/icons'
import { Avatar, Bar, Button, Check, Dialog, Empty, FileButton, IconButton, Input, Load, Note, PageHead, SearchBox } from '../../ui/kit'
import { NewNotice, NoticesRoom, useNoticesChat } from './Notices'

/** Announcements: the notices and the classes on the left, the messages of one of them on the right. */
export function ChatPage() {
  const me = useMe()
  const { id } = useParams()
  const notices = useLocation().pathname === '/notices'
  const line = useNoticesChat(15_000).data
  const { param } = useSessions()
  const chats = useGet<ChatOut[]>(`/announcements${query({ academic_session: param })}`, { every: 5_000 })
  const [find, setFind] = useState('')
  const title = me.role === 'student' ? 'Class chats' : 'Announcements'
  return (
    <div className={id || notices ? 'chat-page open' : 'chat-page'}>
      <PageHead title={title}><SessionPicker /><NewNotice /></PageHead>
      <Load q={chats}>
        {(all) => {
          const list = all.filter((c) => `${c.offering.subject.name} ${c.offering.subject.code} ${c.offering.section.name}`.toLowerCase().includes(find.toLowerCase()))
          return (
            <div className="chat">
              <aside className="chat-list">
                {all.length > 6 && <SearchBox value={find} onChange={setFind} placeholder="Find a class" />}
                <Link to="/notices" className={notices ? 'on' : ''}>
                  <div className="spread"><b>Notices</b>{line?.last_at && <small>{ago(line.last_at)}</small>}</div>
                  <div className="spread"><p>{line?.last_text ?? 'From the college and your teachers'}</p>{!!line?.unread && <b className="count">{line.unread}</b>}</div>
                </Link>
                {!all.length && <p className="mute pad">There are no class chats in this session.</p>}
                {list.map((c) => (
                  <Link key={c.offering.id} to={`/classes/${c.offering.id}/chat`} className={String(c.offering.id) === id ? 'on' : ''}>
                    <div className="spread"><b>{c.offering.subject.name}</b>{c.last_message && <small>{ago(c.last_message.at)}</small>}</div>
                    <small>{c.offering.program.code}, section {c.offering.section.name}</small>
                    <div className="spread"><p>{c.last_message ? `${c.last_message.sender}: ${c.last_message.preview}` : 'No messages yet'}</p>{c.unread > 0 && <b className="count">{c.unread}</b>}</div>
                  </Link>
                ))}
              </aside>
              {notices ? <NoticesRoom /> : id ? <Room key={id} id={Number(id)} title={all.find((c) => String(c.offering.id) === id)?.offering} /> : <div className="chat-none"><Icon name="chat" size={34} /><p>Choose a class to read its messages.</p></div>}
            </div>
          )
        }}
      </Load>
    </div>
  )
}

function Room({ id, title }: { id: number; title?: ChatOut['offering'] }) {
  const me = useMe()
  const cache = useQueryClient()
  const toast = useToast()
  const base = `/offerings/${id}/messages`
  // an open chat asks for the last few messages every 2 seconds, and for the whole page (votes, removed messages) every 10
  const newest = useGet<MessagesPage>(`${base}?limit=50`, { every: 10_000 })
  const latest = useGet<MessagesPage>(newest.data ? `${base}?limit=10` : null, { every: 2_000 })
  const [older, setOlder] = useState<MessageOut[]>([])
  const [more, setMore] = useState<boolean | null>(null)
  const [loading, setLoading] = useState(false)
  const [poll, setPoll] = useState(false)
  const list = useRef<HTMLDivElement>(null)
  const bottom = useRef(true)
  const keep = useRef<number | null>(null)

  // the newest page moves on when messages arrive: what falls out of it stays in "older"
  const seen = useRef(new Map<number, MessageOut>())
  const [gone, setGone] = useState<number[]>([]) // removed for me: not shown again while the lists still have them
  newest.data?.messages.forEach((m) => seen.current.set(m.id, m))
  latest.data?.messages.forEach((m) => seen.current.set(m.id, m))
  older.forEach((m) => seen.current.has(m.id) || seen.current.set(m.id, m))
  const messages = [...seen.current.values()].filter((m) => !gone.includes(m.id)).sort((a, b) => a.id - b.id)
  const last = messages.at(-1)?.id

  useLayoutEffect(() => {
    const box = list.current
    if (!box) return
    if (keep.current !== null) {
      box.scrollTop = box.scrollHeight - keep.current // older messages were added above: stay where we were
      keep.current = null
    } else if (bottom.current) box.scrollTop = box.scrollHeight
  }, [last, older.length])

  useEffect(() => {
    if (!last) return
    void api(`${base}/read`, { json: { last_message_id: last } })
      .then(() => {
        void cache.invalidateQueries({ queryKey: keyOf('/announcements') })
        void newOnBell(cache)
      })
      .catch(() => {})
  }, [last, base, cache])

  async function loadOlder() {
    setLoading(true)
    try {
      const page = await api<MessagesPage>(`${base}?limit=50&before=${messages[0]!.id}`)
      keep.current = list.current!.scrollHeight - list.current!.scrollTop
      setOlder((o) => [...page.messages, ...o])
      setMore(page.has_more)
    } catch (e) {
      toast((e as Error).message, 'bad')
    } finally {
      setLoading(false)
    }
  }
  const refresh = () => {
    seen.current.clear() // a removed message or a new vote may be in an older page: start again
    setOlder([])
    setMore(null)
    bottom.current = true
    return cache.invalidateQueries({ queryKey: keyOf(base) })
  }

  return (
    <section className="room">
      <header>
        <Link to="/chats" className="icon-btn room-back" aria-label="All chats"><Icon name="left" /></Link>
        <div><h2>{title?.subject.name ?? 'Class chat'}</h2>{title && <small>{title.program.code}, section {title.section.name}{title.teachers.length > 0 && `. ${title.teachers.map((t) => t.full_name).join(', ')}`}</small>}</div>
        <Link to={`/classes/${id}`} className="btn small">Open class</Link>
      </header>
      <Load q={newest}>
        {(page) => (
          <>
            <div className="messages" ref={list} onScroll={(e) => { const b = e.currentTarget; bottom.current = b.scrollHeight - b.scrollTop - b.clientHeight < 80 }}>
              {(more ?? page.has_more) && <Button small busy={loading} onClick={loadOlder}>Show older messages</Button>}
              {messages.length === 0 && <Empty>No messages yet.</Empty>}
              {messages.map((m, i) => {
                const d = isoDay(toDate(m.created_at))
                const before = messages[i - 1]
                const newDay = !before || isoDay(toDate(before.created_at)) !== d
                const follows = !newDay && before.sender.id === m.sender.id && toDate(m.created_at).getTime() - toDate(before.created_at).getTime() < 300_000
                return (
                  <div key={m.id}>
                    {newDay && <div className="day-line"><span>{longDay(d)}</span></div>}
                    <Message m={m} mine={m.sender.id === me.id} follows={follows} onChange={refresh} onGone={() => { setGone((g) => [...g, m.id]); void cache.invalidateQueries({ queryKey: keyOf('/announcements') }) }} />
                  </div>
                )
              })}
            </div>
            {page.can_post ? <Composer base={base} canPoll={page.can_poll} onPoll={() => setPoll(true)} onSent={refresh} /> : <Note>{page.read_only_reason ?? 'This chat is read-only.'}</Note>}
          </>
        )}
      </Load>
      {poll && <PollDialog id={id} onClose={() => setPoll(false)} onSent={refresh} />}
    </section>
  )
}

function Message({ m, mine, follows, onChange, onGone }: { m: MessageOut; mine: boolean; follows: boolean; onChange: () => void; onGone: () => void }) {
  const [asking, setAsking] = useState(false)
  return (
    <article className={`message${follows ? ' follows' : ''}${mine ? ' mine' : ''}`}>
      {follows ? <time className="hover-time">{clock(toDate(m.created_at))}</time> : <Avatar person={m.sender} />}
      <div>
        {!follows && <header><b>{m.sender.full_name}</b>{m.sender.role !== 'student' && <span className="tag">{m.sender.role === 'admin' ? 'Admin' : 'Teacher'}</span>}<small>{clock(toDate(m.created_at))}</small></header>}
        {m.removed ? <p className="mute">Message removed{m.removed_by && ` by ${m.removed_by}`}</p> : (
          <>
            {m.type === 'image' && m.file && <ChatPhoto file={m.file} />}
            {m.file && (m.type === 'image' ? <FileList files={[m.file]} /> : <DocCard file={m.file} />)}
            {m.poll && <Poll poll={m.poll} onChange={onChange} />}
            {m.body && !m.poll && <p className="pre"><Linked text={m.body} /></p>}
          </>
        )}
      </div>
      <IconButton icon="trash" label="Remove message" onClick={() => setAsking(true)} />
      {asking && <RemoveDialog m={m} onClose={() => setAsking(false)} onChange={onChange} onGone={onGone} />}
    </article>
  )
}

/** Like in WhatsApp: only for me, or for everyone (my own message; a teacher also those of students). */
function RemoveDialog({ m, onClose, onChange, onGone }: { m: MessageOut; onClose: () => void; onChange: () => void; onGone: () => void }) {
  const all = m.can_delete && !m.removed
  const everyone = useSave(() => api(`/messages/${m.id}`, { method: 'DELETE' }), { done: 'Message removed for everyone', then: () => { onClose(); onChange() } })
  const me = useSave(() => api(`/messages/${m.id}?for_me=true`, { method: 'DELETE' }), { done: 'Message removed for you', then: () => { onClose(); onGone() } })
  const busy = everyone.isPending || me.isPending
  return (
    <Dialog title="Remove message?" onClose={onClose} narrow={!all}>
      <div className="ask">{all ? 'For everyone: the class sees “Message removed” instead. For you: only you no longer see it.' : 'Only you will no longer see this message.'} It can’t be brought back.</div>
      <div className="dialog-actions">
        <Button disabled={busy} onClick={onClose}>Cancel</Button>
        <Button kind={all ? 'plain' : 'danger'} busy={me.isPending} disabled={busy} onClick={() => me.mutate()}>Remove for me</Button>
        {all && <Button kind="danger" busy={everyone.isPending} disabled={busy} onClick={() => everyone.mutate()}>Remove for everyone</Button>}
      </div>
    </Dialog>
  )
}

function Poll({ poll, onChange }: { poll: PollOut; onChange: () => void }) {
  const me = useMe()
  const [picked, setPicked] = useState<number[] | null>(null)
  const [who, setWho] = useState(false)
  const chosen = picked ?? poll.my_votes
  const vote = useSave((ids: number[]) => api(`/polls/${poll.id}/vote`, { json: { option_ids: ids } }), { done: 'Vote saved', then: () => { setPicked(null); onChange() } })
  const pick = (id: number) => setPicked(poll.allow_multiple ? (chosen.includes(id) ? chosen.filter((x) => x !== id) : [...chosen, id]) : [id])
  return (
    <div className="poll">
      <b>{poll.question}</b>
      <small>{poll.is_open ? (poll.closes_at ? `Open until ${whenIn(poll.closes_at)}` : 'Open') : 'Closed'}, {many(poll.voters, 'vote')}{poll.allow_multiple && '. Pick one or more'}</small>
      {poll.options.map((o) => {
        const share = poll.voters ? Math.round((o.votes / poll.voters) * 100) : 0
        return (
          <label key={o.id} className="poll-option">
            {poll.can_vote && <input type={poll.allow_multiple ? 'checkbox' : 'radio'} name={`poll-${poll.id}`} checked={chosen.includes(o.id)} onChange={() => pick(o.id)} />}
            <div><div className="spread"><span>{o.text}{!poll.can_vote && poll.my_votes.includes(o.id) && ' (your vote)'}</span><small>{o.votes}</small></div><Bar percent={share} color="var(--c)" /></div>
          </label>
        )
      })}
      {poll.can_vote && picked && <Button small kind="main" busy={vote.isPending} disabled={!picked.length} onClick={() => vote.mutate(picked)}>{poll.my_votes.length ? 'Change my vote' : 'Vote'}</Button>}
      {me.role !== 'student' && poll.voters > 0 && <Button small kind="quiet" onClick={() => setWho(true)}>See who voted</Button>}
      {who && <Voters poll={poll} onClose={() => setWho(false)} />}
    </div>
  )
}
function Voters({ poll, onClose }: { poll: PollOut; onClose: () => void }) {
  const q = useGet<VoterOut[]>(`/polls/${poll.id}/votes`)
  return (
    <Dialog title={poll.question} onClose={onClose}>
      <Load q={q}>{(rows) => rows.map((r) => <section key={r.option_id} className="block"><h3>{r.text}</h3><p>{r.students.map((s) => s.full_name).join(', ') || <span className="mute">Nobody</span>}</p></section>)}</Load>
    </Dialog>
  )
}

function Composer({ base, canPoll, onPoll, onSent }: { base: string; canPoll: boolean; onPoll: () => void; onSent: () => void }) {
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const toast = useToast()
  const send = useSave(() => api(base, { form: formOf({ body: text.trim() || null, file }) }), { then: () => { setText(''); setFile(null); onSent() } })
  const ready = (text.trim() !== '' || file !== null) && !send.isPending
  const key = (e: KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      if (ready) send.mutate()
    }
  }
  return (
    <form className="composer" onSubmit={(e) => { e.preventDefault(); if (ready) send.mutate() }}>
      {file && <div className="chosen"><Icon name="clip" size={18} /><span>{file.name}</span><Button small kind="quiet" onClick={() => setFile(null)}>Remove</Button></div>}
      <div className="composer-row">
        <FileButton kind="quiet" icon="clip" accept={FILE_KINDS} aria-label="Attach a file or photo" title="Attach a file or photo"
          onFiles={([f]) => (f!.size > MAX_BYTES ? toast(`${f!.name} is bigger than 10 MB.`, 'bad') : setFile(f!))} />
        {canPoll && <Button kind="quiet" icon="poll" aria-label="New poll" title="New poll" onClick={onPoll} />}
        <textarea aria-label="Message" placeholder={file ? 'Caption (optional)' : 'Write a message'} rows={1} value={text} maxLength={4000}
          onChange={(e) => { setText(e.target.value); e.target.style.height = 'auto'; e.target.style.height = `min(10rem, ${e.target.scrollHeight + 2}px)` }} onKeyDown={key} />
        <Button type="submit" kind="main" icon="send" busy={send.isPending} disabled={!ready}>Send</Button>
      </div>
    </form>
  )
}

function PollDialog({ id, onClose, onSent }: { id: number; onClose: () => void; onSent: () => void }) {
  const [question, setQuestion] = useState('')
  const [options, setOptions] = useState(['', ''])
  const [multiple, setMultiple] = useState(false)
  const [closes, setCloses] = useState('')
  const filled = options.map((o) => o.trim()).filter(Boolean)
  const send = useSave(() => api(`/offerings/${id}/polls`, { json: { question: question.trim(), options: filled, allow_multiple: multiple, closes_at: fromInput(closes) } }), { done: 'Poll sent', then: () => { onSent(); onClose() } })
  return (
    <Dialog title="New poll" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); send.mutate() }}>
        <Input label="Question" value={question} maxLength={500} required onChange={(e) => setQuestion(e.target.value)} />
        {options.map((o, i) => (
          <Input key={i} label={`Option ${i + 1}`} value={o} maxLength={200} required={i < 2} onChange={(e) => setOptions(options.map((x, j) => (j === i ? e.target.value : x)))} />
        ))}
        {options.length < 10 && <Button small icon="plus" onClick={() => setOptions([...options, ''])}>Add an option</Button>}
        <Check label="Students may pick more than one" checked={multiple} onChange={(e) => setMultiple(e.target.checked)} />
        <Input label="Closing time (optional)" type="datetime-local" value={closes} onChange={(e) => setCloses(e.target.value)} hint="After this, no one can vote" />
        <div className="dialog-actions"><Button onClick={onClose}>Cancel</Button><Button type="submit" kind="main" busy={send.isPending} disabled={!question.trim() || filled.length < 2}>Send poll</Button></div>
      </form>
    </Dialog>
  )
}
