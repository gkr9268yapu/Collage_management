import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { NoticeOut, QuestionsOut, ResourceOut } from '../lib/types'
import { base, CLASS, fail, open, person, SESSION, serve } from './server'

const find = (role: string, name: string | RegExp) => screen.findByRole(role, { name }, { timeout: 5000 })
const dialog = () => within(screen.getAllByRole('dialog', { hidden: true }).at(-1)!)
const hari = { id: 9, login_id: 'T1', full_name: 'Hari Thapa', role: 'teacher', photo_id: null }
const asha = { id: 1, login_id: '115472', full_name: 'Asha Rai', role: 'student', photo_id: null }
const sita = { id: 2, login_id: '115473', full_name: 'Sita Lama', role: 'student', photo_id: null }
const notice = (id: number, more: Partial<NoticeOut> = {}): NoticeOut => ({
  id, body: `Notice ${id}`, file: null, event_date: null, sent_to: 'Everybody', writer: { ...hari, role: 'admin', full_name: 'Office' }, as_admin: true, created_at: `2026-12-2${id}T05:00:00`, changed_at: null, is_new: false, can_change: false, people: null, opened: null, ...more,
})
const line = (can_write: string | null, unread = 0) => ({ unread, last_text: 'Notice 2', last_at: '2026-12-22T05:00:00', can_write })
beforeEach(() => vi.unstubAllGlobals())

describe('notices', () => {
  it('a student reads them on top of the chats, and they count as opened', async () => {
    const sent = serve({ ...base(person('student')), 'GET /notices/chat': line(null, 1), 'GET /notices': { notices: [notice(2, { is_new: true, event_date: '2027-01-20' }), notice(1)], has_more: false, can_write: null }, 'POST /notices/opened': undefined })
    open('/chats')
    await userEvent.click(await find('link', /^Notices/))
    const all = await screen.findAllByRole('article')
    expect(all.map((a) => within(a).getByText(/^Notice \d$/).textContent)).toEqual(['Notice 1', 'Notice 2']) // the newest at the bottom
    expect(within(all[1]!).getByText('New')).toBeVisible()
    expect(within(all[1]!).getByText('For: Everybody')).toBeVisible()
    await waitFor(() => expect(sent.find((s) => s.path === '/notices/opened')?.body).toEqual({ ids: [2] }))
    for (const name of ['New notice', 'Change this notice', 'Remove this notice', /^Opened by/]) expect(screen.queryByRole('button', { name })).toBeNull()
    expect(screen.queryByRole('textbox', { name: 'Message' })).toBeNull() // nobody answers
  })
  it('the admin writes to two sections, and sees first how many get it', async () => {
    const choices = { programs: [{ id: 1, name: 'BIT · Bachelor of IT', program_id: 1 }], sections: [{ id: 3, name: 'BIT-N', program_id: 1 }, { id: 4, name: 'BIT-M', program_id: 1 }], subjects: [], classes: [] }
    const sent = serve({ ...base(person('admin')), 'GET /notices/chat': line('college'), 'GET /notices': { notices: [], has_more: false, can_write: 'college' }, 'GET /notices/choices': choices, 'POST /notices/count': { students: 84, teachers: 6, others: 0 }, 'POST /notices': notice(3) })
    open('/chats')
    await userEvent.click(await find('button', 'New notice'))
    expect(await screen.findByText('84 students and 6 teachers')).toBeInTheDocument()
    expect(dialog().getByText(/does not cancel a class/)).toBeInTheDocument()
    expect(dialog().getByRole('link', { name: 'Class control', hidden: true })).toHaveAttribute('href', '/class-control')
    await userEvent.selectOptions(dialog().getByLabelText('Who gets it'), 'sections')
    expect(dialog().queryByLabelText(/other employees/)).toBeNull()
    expect(dialog().getByText('Nobody is chosen yet.')).toBeInTheDocument()
    await userEvent.click(await dialog().findByLabelText('BIT-N'))
    await userEvent.click(dialog().getByLabelText('BIT-M'))
    await userEvent.type(dialog().getByLabelText('Text'), 'Sports day')
    await userEvent.type(dialog().getByLabelText(/^Date of the event/), '2099-01-20')
    const send = dialog().getByRole('button', { name: 'Send', hidden: true })
    await waitFor(() => expect(send).toBeEnabled())
    await userEvent.click(send)
    await waitFor(() => expect(sent.some((s) => s.method === 'POST' && s.path === '/notices')).toBe(true))
    expect(sent.filter((s) => s.path === '/notices/count').at(-1)!.body).toEqual({ audience: 'sections', ids: [3, 4], with_staff: false })
    const form = sent.find((s) => s.method === 'POST' && s.path === '/notices')!.body as FormData
    expect(['audience', 'ids', 'body', 'event_date'].map((k) => form.get(k))).toEqual(['sections', '3,4', 'Sports day', '2099-01-20'])
  })
  it('a teacher can only choose the own classes', async () => {
    serve({ ...base(person('teacher')), 'GET /notices/chat': line('classes'), 'GET /notices/choices': { programs: [], sections: [], subjects: [], classes: [{ id: 7, name: 'Database, N', program_id: 1 }] } })
    open('/chats')
    await userEvent.click(await find('button', 'New notice'))
    expect(await dialog().findByLabelText('Database, N')).toBeInTheDocument()
    expect(dialog().queryByLabelText('Who gets it')).toBeNull()
    expect(dialog().getByText(/Ask the admin for that/)).toBeInTheDocument()
  })
  it('the writer sees who has not opened it, changes and removes it', async () => {
    const mine = notice(1, { can_change: true, people: 2, opened: 1, sent_to: 'BIT-N' })
    const sent = serve({ ...base(person('admin')), 'GET /notices/chat': line('college'), 'GET /notices': { notices: [mine], has_more: false, can_write: 'college' }, 'GET /notices/1/people': { opened: [{ person: asha, opened_at: '2026-12-22T05:00:00' }], not_opened: [{ person: sita, opened_at: null }] }, 'PUT /notices/1': mine, 'DELETE /notices/1': undefined })
    open('/notices')
    await userEvent.click(await find('button', 'Opened by 1 of 2'))
    expect(await screen.findByText('Not opened yet, 1')).toBeInTheDocument()
    expect(screen.getByText('Sita Lama')).toBeInTheDocument()
    await userEvent.click(dialog().getByRole('button', { name: 'Close', hidden: true }))
    await userEvent.click(screen.getByRole('button', { name: 'Change this notice' }))
    await userEvent.clear(dialog().getByLabelText('Text'))
    await userEvent.type(dialog().getByLabelText('Text'), 'New text')
    await userEvent.click(dialog().getByRole('button', { name: 'Save', hidden: true }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ body: 'New text', event_date: null }))
    await userEvent.click(screen.getByRole('button', { name: 'Remove this notice' }))
    expect(sent.some((s) => s.method === 'DELETE')).toBe(false)
    await userEvent.click(dialog().getByRole('button', { name: 'Remove', hidden: true }))
    await waitFor(() => expect(sent.some((s) => s.method === 'DELETE' && s.path === '/notices/1')).toBe(true))
  })
  it('the office has a page Notices of its own, and the dates stand on Home', async () => {
    const me = person('staff', { levels: ['reception'] })
    serve({ ...base(me), 'GET /notices/chat': line(null, 2), 'GET /notices': { notices: [notice(1)], has_more: false, can_write: null }, 'GET /me/home': { coming_up: [{ id: 1, text: 'Sports day', event_date: '2099-01-20', sent_to: 'Everybody' }], work: [], questions: [], classes_today: [], classes_total: 0, classes_taken: 0 } })
    open('/')
    expect(await find('link', /Sports day/)).toHaveAttribute('href', '/notices')
    await userEvent.click(await find('link', /^Notices\s*2/))
    expect(await screen.findByText('Notice 1')).toBeVisible()
    expect(screen.queryByText(/class chats/)).toBeNull()
  })
  it('a student and a teacher find the dates on Home too', async () => {
    for (const role of ['student', 'teacher']) {
      serve({ ...base(person(role)), 'GET /me/home': { coming_up: [{ id: 1, text: 'Sports day', event_date: '2099-01-20', sent_to: 'Everybody' }], work: [], questions: [], classes_today: [], classes_total: 0, classes_taken: 0 } })
      const page = open('/')
      expect(await find('link', /Sports day/)).toBeVisible()
      page.unmount()
    }
  })
  it('the bell leads to the notice and to the question', async () => {
    const item = (id: number, title: string, data: Record<string, string>) => ({ id, kind: 'work', title, body: '', data, created_at: '2026-12-20T05:00:00', read: false })
    serve({ ...base(person('student')), 'GET /me/notifications': { items: [item(1, 'Notice for everybody', { type: 'notice', notice_id: '1' }), item(2, 'Answer to your question', { type: 'answer', offering_id: '7', resource_id: '4' })], more: false }, 'POST /me/notifications/read-all': undefined })
    open('/notifications')
    expect(await find('link', /Notice for everybody/)).toHaveAttribute('href', '/notices')
    expect(await find('link', /Answer to your question/)).toHaveAttribute('href', '/classes/7/resources?questions=4')
  })
})

describe('who opened a document, emojis and questions', () => {
  const r = (id: number, more: Partial<ResourceOut> = {}): ResourceOut => ({
    id, offering_id: 7, title: `Link ${id}`, description: null, file: null, url: 'https://example.com', created_at: '2026-12-20T05:00:00', i_opened: null, opened: null, students: null, reactions: { counts: {}, mine: null }, questions: 0, open_questions: 0, ...more,
  })
  const page = (links: ResourceOut[], more = {}) => ({ documents: [], links, can_edit: false, can_react: false, other_classes: [], max_file_mb: 50, ...more })
  const post = (id: number, body: string, author = asha, more = {}) => ({ id, author, body, created_at: '2026-12-21T05:00:00', changed_at: null, from_teacher: author === hari, is_right: false, removed: false, can_change: false, can_remove: false, ...more })
  const asked: QuestionsOut = { resource_id: 1, title: 'Link 1', can_ask: true, can_answer: true, can_mark: false, questions: [{ question: post(11, 'What is a key?', sita), answered: true, answers: [post(12, 'It names a row', hari, { is_right: true })] }] }

  it('a student opens a link, gives an emoji and sees only the own tick', async () => {
    const sent = serve({ ...base(person('student')), 'GET /offerings/7': CLASS, 'GET /offerings/7/resources': page([r(1, { i_opened: false, reactions: { counts: { like: 2 }, mine: null } })], { can_react: true }), 'POST /resources/1/opened': undefined, 'PUT /resources/1/reaction': { counts: { heart: 1, like: 2 }, mine: 'heart' } })
    open('/classes/7/resources')
    const a = await find('link', 'Link 1')
    expect(screen.getByText('Your teacher sees which documents and links you have opened.')).toBeVisible()
    expect(screen.queryByText('Opened')).toBeNull()
    a.addEventListener('click', (e) => e.preventDefault())
    await userEvent.click(a)
    expect(await screen.findByText('Opened')).toBeVisible()
    await waitFor(() => expect(sent.some((s) => s.method === 'POST' && s.path === '/resources/1/opened')).toBe(true))
    expect(screen.queryByRole('button', { name: /opened by/ })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Give Link 1 an emoji' }))
    await userEvent.click(screen.getByRole('button', { name: 'I love it' }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ emoji: 'heart' }))
  })
  it('a teacher sees the names and reminds the others once a day', async () => {
    let reminded = false
    const sent = serve({ ...base(person('teacher')), 'GET /offerings/7': CLASS, 'GET /offerings/7/resources': page([r(1, { opened: 1, students: 2 })], { can_edit: true }), 'GET /resources/1/opened': () => ({ id: 1, title: 'Link 1', opened: [{ student: asha, first_at: '2026-12-21T05:00:00', last_at: '2026-12-22T05:00:00', emoji: 'thanks' }], not_opened: [{ student: sita, first_at: null, last_at: null, emoji: null }], can_remind: !reminded, reminded_at: reminded ? '2026-12-23T05:00:00' : null }), 'POST /resources/1/remind': () => { reminded = true; return {} } })
    open('/classes/7/resources')
    await userEvent.click(await find('button', 'Link 1: opened by 1 of 2, see who'))
    expect(await screen.findByText('Not opened yet, 1')).toBeInTheDocument()
    expect(screen.getByText('🙏')).toBeInTheDocument()
    await userEvent.click(dialog().getByRole('button', { name: 'Remind these 1', hidden: true }))
    await waitFor(() => expect(sent.some((s) => s.path === '/resources/1/remind')).toBe(true))
    expect(await screen.findByText(/One reminder a day/)).toBeInTheDocument()
    expect(dialog().queryByRole('button', { name: /^Remind/, hidden: true })).toBeNull()
  })
  it('a student asks and answers; the address opens the questions', async () => {
    const sent = serve({ ...base(person('student')), 'GET /offerings/7': CLASS, 'GET /offerings/7/resources': page([r(1, { i_opened: true, questions: 1 })]), 'GET /resources/1/questions': asked, 'POST /resources/1/questions': asked, 'POST /questions/11/answers': asked, 'POST /me/notifications/opened': { unread: 0 } })
    open('/classes/7/resources?questions=1')
    expect(await screen.findByText('What is a key?')).toBeInTheDocument()
    expect(screen.getByText('Right answer')).toBeInTheDocument()
    expect(screen.getByText('Answered')).toBeInTheDocument()
    expect(dialog().queryByRole('button', { name: /^(Mark as right|Not the right answer|Remove|Change)$/, hidden: true })).toBeNull()
    await userEvent.type(dialog().getByLabelText('Your question'), 'And a foreign key?')
    await userEvent.click(dialog().getByRole('button', { name: 'Ask', hidden: true }))
    await waitFor(() => expect(sent.find((s) => s.method === 'POST' && s.path === '/resources/1/questions')?.body).toEqual({ body: 'And a foreign key?' }))
    await userEvent.click(dialog().getByRole('button', { name: 'Answer', hidden: true }))
    await userEvent.type(dialog().getByLabelText('Your answer'), 'Like an ID')
    await userEvent.click(dialog().getByRole('button', { name: 'Answer', hidden: true }))
    await waitFor(() => expect(sent.find((s) => s.path === '/questions/11/answers')?.body).toEqual({ body: 'Like an ID' }))
    expect(sent.some((s) => s.path === '/me/notifications/opened' && JSON.stringify(s.body) === '{"page":"questions","ids":[1]}')).toBe(true)
  })
  it('a teacher marks an answer as right, and the server’s reason stands next to the text', async () => {
    const open_: QuestionsOut = { ...asked, can_ask: false, can_mark: true, questions: [{ question: post(11, 'What is a key?', sita, { can_remove: true }), answered: false, answers: [post(13, 'A name', asha)] }] }
    const sent = serve({ ...base(person('teacher')), 'GET /offerings/7': CLASS, 'GET /offerings/7/resources': page([r(1, { opened: 0, students: 2, questions: 1, open_questions: 1 })]), 'GET /resources/1/questions': open_, 'PUT /questions/13/right': open_, 'POST /questions/11/answers': fail(409, 'This session is over'), 'POST /me/notifications/opened': { unread: 0 } })
    open('/classes/7/resources')
    expect(await screen.findByText('1 without an answer')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Questions about Link 1, 1' }))
    await screen.findByText('A name')
    expect(dialog().queryByLabelText('Your question')).toBeNull()
    await userEvent.click(dialog().getByRole('button', { name: 'Mark as right', hidden: true }))
    await waitFor(() => expect(sent.find((s) => s.method === 'PUT')?.body).toEqual({ right: true }))
    await userEvent.click(dialog().getByRole('button', { name: 'Answer', hidden: true }))
    await userEvent.type(dialog().getByLabelText('Your answer'), 'x')
    await userEvent.click(dialog().getByRole('button', { name: 'Answer', hidden: true }))
    expect(await dialog().findByText('This session is over')).toBeInTheDocument()
    expect(dialog().getByLabelText('Your answer')).toHaveValue('x')
  })
  it('open questions stand on Home of the teacher', async () => {
    serve({ ...base(person('teacher')), 'GET /me/home': { coming_up: [], work: [], classes_today: [], classes_total: 0, classes_taken: 0, questions: [{ id: 11, resource_id: 1, offering_id: 7, title: 'Link 1', body: 'What is a key?', author: 'Sita Lama', subject_code: 'CSE 105', section_name: 'N', created_at: '2026-12-21T05:00:00' }] } })
    open('/')
    expect(await find('link', 'What is a key?')).toHaveAttribute('href', '/classes/7/resources?questions=1')
    expect(screen.getByText('1 open question')).toBeVisible()
  })
})

describe('Reports, study material', () => {
  const numbers = { documents: 1, links: 2, opened_percent: 40, questions: 1, open_questions: 1 }
  const group = { id: 9, name: 'Hari Thapa', ...numbers, classes: [{ offering: CLASS, students: 2, opened: 2, possible: 5, ...numbers }] }
  const rep = { session_id: SESSION.id, session: SESSION.name, teachers: [group], subjects: [{ ...group, id: 2, name: 'Database (CSE 105)' }] }
  it('the admin goes from a teacher to a class to the names', async () => {
    serve({ ...base(person('admin')), 'GET /reports/material': rep, 'GET /reports/material/7': [{ id: 1, title: 'Link 1', is_link: true, created_at: '2026-12-20T05:00:00', opened: 1, students: 2, questions: 0, open_questions: 0 }], 'GET /resources/1/opened': { id: 1, title: 'Link 1', opened: [], not_opened: [{ student: sita, first_at: null, last_at: null, emoji: null }], can_remind: false, reminded_at: null } })
    open('/reports?tab=material')
    await userEvent.click(await find('button', 'Hari Thapa'))
    await userEvent.click(screen.getByRole('button', { name: /^Database Management Systems/ }))
    await userEvent.click(await screen.findByRole('button', { name: 'Link 1: opened by 1 of 2, see who', hidden: true }))
    expect(await screen.findByText('Sita Lama')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: 'By course', hidden: true }))
    expect(screen.getByRole('button', { name: 'Database (CSE 105)', hidden: true })).toBeInTheDocument()
  })
  it('Level 1 has no such tab, also not with its address', async () => {
    const sent = serve({ ...base(person('staff', { levels: ['numbers'] })) })
    open('/reports?tab=material')
    await find('tab', 'Admission')
    expect(screen.queryByRole('tab', { name: 'Study material' })).toBeNull()
    expect(sent.some((s) => s.path.startsWith('/reports/material'))).toBe(false)
  })
})
