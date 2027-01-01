/** Who opened a document or a link, emojis, and the questions under it (Stage 19). The rules are on the server. */
import { useState, type FormEvent, type ReactNode } from 'react'
import { api } from '../../lib/api'
import { useGet, useOpened, useSave } from '../../lib/data'
import { ago, many, whenIn } from '../../lib/format'
import { useMe } from '../../lib/session'
import type { OpenedBy, OpenedOut, PostOut, QuestionOut, QuestionsOut, Reaction, ResourceOut } from '../../lib/types'
import { useConfirm } from '../../ui/feedback'
import { Icon } from '../../ui/icons'
import { Area, Avatar, Button, Dialog, Empty, Load, Note, Person, Tag, useAway } from '../../ui/kit'

type Emoji = NonNullable<Reaction['mine']>
const EMOJI: Record<Emoji, [string, string]> = {
  like: ['👍', 'I like it'], heart: ['❤️', 'I love it'], idea: ['💡', 'It gave me an idea'], thanks: ['🙏', 'Thank you'], wow: ['😮', 'Wow'], think: ['🤔', 'It makes me think'],
}
const KEYS = Object.keys(EMOJI) as Emoji[]

/** The line below a document: who opened it, the emojis, and the questions. */
export function Feet({ r, canReact, onWho, onQuestions }: { r: ResourceOut; canReact: boolean; onWho: () => void; onQuestions: () => void }) {
  const [picking, setPicking] = useState(false)
  const away = useAway(picking, () => setPicking(false))
  const react = useSave((emoji: Emoji | null) => api<Reaction>(`/resources/${r.id}/reaction`, { method: 'PUT', json: { emoji } }), { again: [`/offerings/${r.offering_id}/resources`] })
  const { counts, mine } = r.reactions
  const tap = (k: Emoji) => { setPicking(false); react.mutate(k === mine ? null : k) }
  return (
    <div className="feet">
      {r.i_opened && <span className="seen"><Icon name="approve" size={17} />Opened</span>}
      {r.opened !== null && <button type="button" className="link" onClick={onWho} aria-label={`${r.title}: opened by ${r.opened} of ${r.students}, see who`}>Opened by {r.opened} of {r.students}</button>}
      <span className="emojis" ref={away}>
        {KEYS.filter((k) => counts[k]).map((k) => (canReact
          ? <button key={k} type="button" className={k === mine ? 'emoji on' : 'emoji'} aria-pressed={k === mine} aria-label={`${EMOJI[k][1]}, ${counts[k]}`} title={EMOJI[k][1]} disabled={react.isPending} onClick={() => tap(k)}>{EMOJI[k][0]} {counts[k]}</button>
          : <span key={k} className="emoji" title={EMOJI[k][1]}>{EMOJI[k][0]} {counts[k]}</span>))}
        {canReact && !mine && <button type="button" className="emoji add" aria-expanded={picking} aria-label={`Give ${r.title} an emoji`} title="Give an emoji" onClick={() => setPicking(!picking)}>🙂 +</button>}
        {picking && <span className="picker">{KEYS.map((k) => <button key={k} type="button" aria-label={EMOJI[k][1]} title={EMOJI[k][1]} onClick={() => tap(k)}>{EMOJI[k][0]}</button>)}</span>}
      </span>
      <button type="button" className="link" onClick={onQuestions} aria-label={`Questions about ${r.title}, ${r.questions}`}><Icon name="chat" size={17} />{r.questions ? many(r.questions, 'question') : 'Questions'}</button>
      {r.open_questions > 0 && <Tag kind="warn">{r.open_questions} without an answer</Tag>}
    </div>
  )
}

/** The names, for the teachers of the class, the admin and the founder. */
export function OpenedDialog({ id, onClose }: { id: number; onClose: () => void }) {
  const path = `/resources/${id}/opened`
  const q = useGet<OpenedOut>(path)
  const remind = useSave(() => api(`/resources/${id}/remind`, { method: 'POST' }), { again: [path], done: 'Reminder sent', quiet: true })
  const row = (x: OpenedBy) => (
    <li key={x.student.id}>
      <Person person={x.student} sub={x.first_at ? <>First {whenIn(x.first_at)}{x.last_at && x.last_at !== x.first_at && <>, last {whenIn(x.last_at)}</>}</> : x.student.login_id} />
      {x.emoji && <span title={EMOJI[x.emoji][1]}>{EMOJI[x.emoji][0]}</span>}
    </li>
  )
  return (
    <Dialog title={q.data?.title ?? 'Who opened it'} onClose={onClose}>
      <Load q={q}>
        {(d) => (
          <div className="readers">
            <h3>Not opened yet, {d.not_opened.length}</h3>
            {d.not_opened.length ? <ul>{d.not_opened.map(row)}</ul> : <p className="mute">Everybody has opened it.</p>}
            {d.not_opened.length > 0 && (d.can_remind || d.reminded_at) && (
              <div className="remind">
                {d.can_remind && <Button small icon="bell" busy={remind.isPending} onClick={() => remind.mutate()}>Remind these {d.not_opened.length}</Button>}
                {d.reminded_at && <span className="mute">Last reminder {whenIn(d.reminded_at)}{!d.can_remind && '. One reminder a day'}</span>}
              </div>
            )}
            {remind.error && <Note kind="bad">{remind.error.message}</Note>}
            <h3>Opened, {d.opened.length}</h3>
            {d.opened.length ? <ul>{d.opened.map(row)}</ul> : <p className="mute">Nobody yet.</p>}
          </div>
        )}
      </Load>
    </Dialog>
  )
}

// ---------- questions ----------
/** Read by the whole class, with the names. Classmates and teachers answer. */
export function QuestionsDialog({ id, offering, onClose }: { id: number; offering: number; onClose: () => void }) {
  const path = `/resources/${id}/questions`
  const again = [path, `/offerings/${offering}/resources`, '/me/home']
  const q = useGet<QuestionsOut>(path, { every: 20_000 })
  useOpened('questions', [id])
  return (
    <Dialog title={q.data ? `Questions: ${q.data.title}` : 'Questions'} onClose={onClose} wide>
      <Load q={q}>
        {(d) => (
          <>
            {d.can_ask && <Write label="Your question" hint="The whole class reads it with your name." button="Ask" to={`${path}`} again={again} />}
            {d.questions.length === 0 ? <Empty>{d.can_ask ? 'No questions yet. Ask the first one.' : 'No questions yet.'}</Empty>
              : <ol className="questions">{d.questions.map((x) => <Question key={x.question.id} q={x} d={d} again={again} />)}</ol>}
          </>
        )}
      </Load>
    </Dialog>
  )
}

function Question({ q, d, again }: { q: QuestionOut; d: QuestionsOut; again: string[] }) {
  const [answering, setAnswering] = useState(false)
  return (
    <li>
      <Post p={q.question} again={again} tag={q.answered ? <Tag kind="good">Answered</Tag> : <Tag kind="warn">Open</Tag>} />
      {(q.answers.length > 0 || d.can_answer) && (
        <div className="answers">
          {q.answers.map((a) => <Post key={a.id} p={a} again={again} canMark={d.can_mark} tag={a.is_right && <Tag kind="good">Right answer</Tag>} />)}
          {d.can_answer && (answering
            ? <Write label="Your answer" button="Answer" to={`/questions/${q.question.id}/answers`} again={again} onDone={() => setAnswering(false)} focus />
            : <Button small kind="quiet" icon="reply" onClick={() => setAnswering(true)}>Answer</Button>)}
        </div>
      )}
    </li>
  )
}

function Post({ p, again, tag, canMark }: { p: PostOut; again: string[]; tag?: ReactNode; canMark?: boolean }) {
  const me = useMe(), confirm = useConfirm()
  const [editing, setEditing] = useState(false)
  const remove = useSave(() => api(`/questions/${p.id}`, { method: 'DELETE' }), { again, done: 'Removed' })
  const mark = useSave((right: boolean) => api(`/questions/${p.id}/right`, { method: 'PUT', json: { right } }), { again })
  if (p.removed) return <p className="mute">This question was removed by the student who asked it.</p>
  const mine = p.author.id === me.id
  async function ask() {
    const text = mine && me.role === 'student' ? 'You cannot bring it back.' : 'You can get it back in the change history of the class.'
    if (await confirm({ title: 'Remove this text?', text: <><p>{p.body?.slice(0, 200)}</p><p className="mute">{text}</p></>, yes: 'Remove', danger: true })) remove.mutate()
  }
  return (
    <article className="qpost">
      <Avatar person={p.author} size={32} />
      <div>
        <header><b>{p.author.full_name}{mine && ' (you)'}</b>{p.from_teacher && <Tag>{p.author.role === 'admin' ? 'Admin' : 'Teacher'}</Tag>}{tag}<small>{ago(p.created_at)}{p.changed_at && ', changed'}</small></header>
        {editing ? <Write label="Change the text" button="Save" value={p.body ?? ''} to={`/questions/${p.id}`} method="PUT" again={again} onDone={() => setEditing(false)} focus /> : (
          <>
            <p className="pre">{p.body}</p>
            <div className="post-tools">
              {canMark && <button type="button" className="link" disabled={mark.isPending} onClick={() => mark.mutate(!p.is_right)}>{p.is_right ? 'Not the right answer' : 'Mark as right'}</button>}
              {p.can_change && <button type="button" className="link" onClick={() => setEditing(true)}>Change</button>}
              {p.can_remove && <button type="button" className="link" disabled={remove.isPending} onClick={() => void ask()}>Remove</button>}
            </div>
          </>
        )}
      </div>
    </article>
  )
}

function Write({ label, hint, button, to, method = 'POST', value = '', again, onDone, focus }: {
  label: string; hint?: string; button: string; to: string; method?: 'POST' | 'PUT'; value?: string; again: string[]; onDone?: () => void; focus?: boolean
}) {
  const [text, setText] = useState(value)
  const save = useSave(() => api(to, { method, json: { body: text.trim() } }), { again, quiet: true, then: () => { setText(''); onDone?.() } })
  const submit = (e: FormEvent) => { e.preventDefault(); if (text.trim()) save.mutate() }
  return (
    <form className="write" onSubmit={submit}>
      <Area label={label} hint={hint} rows={2} maxLength={1000} value={text} autoFocus={focus} error={save.error?.message} onChange={(e) => setText(e.target.value)} />
      <div className="actions left"><Button type="submit" small kind="main" busy={save.isPending} disabled={!text.trim()}>{button}</Button>{onDone && <Button small disabled={save.isPending} onClick={onDone}>Cancel</Button>}</div>
    </form>
  )
}

/** On Home of a teacher: questions of the own students without an answer. */
export const openLink = (q: { offering_id: number; resource_id: number }) => `/classes/${q.offering_id}/resources?questions=${q.resource_id}`
