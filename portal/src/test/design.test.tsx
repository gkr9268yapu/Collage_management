import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Area, Input, Select } from '../ui/kit'
import type { AssignmentOut, ChatOut, TodayClassOut } from '../lib/types'
import { base, CLASS, fail, open, person, serve } from './server'

beforeEach(() => vi.unstubAllGlobals())

describe('boxes', () => {
  it('a screen reader hears the hint, and the problem instead when something is wrong', () => {
    const { rerender } = render(<Input label="Phone" hint="Ten numbers" />)
    expect(screen.getByLabelText('Phone')).toHaveAccessibleDescription('Ten numbers')
    expect(screen.getByLabelText('Phone')).not.toHaveAttribute('aria-invalid')
    rerender(<><Input label="Phone" hint="Ten numbers" error="Too short" /><Area label="Reason" error="Write a reason" /><Select label="Section" error="Choose one" /></>)
    for (const [label, problem] of [['Phone', 'Too short'], ['Reason', 'Write a reason'], ['Section', 'Choose one']] as const) {
      expect(screen.getByLabelText(label)).toHaveAccessibleDescription(problem)
      expect(screen.getByLabelText(label)).toBeInvalid()
    }
  })
  it('a box without a hint points at nothing', () => {
    render(<Input label="Name" />)
    expect(screen.getByLabelText('Name')).not.toHaveAttribute('aria-describedby')
  })
})

describe('the menu of a phone', () => {
  it('takes the keyboard into the menu, and Escape closes it and goes back to the button', async () => {
    serve(base(person('teacher')))
    open('/profile')
    const button = await screen.findByRole('button', { name: 'Menu' }, { timeout: 5000 })
    await userEvent.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('navigation', { name: 'Main menu' })).toContainElement(document.activeElement as HTMLElement)
    await userEvent.keyboard('{Escape}')
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(button).toHaveFocus()
  })
})

describe('Home of a teacher', () => {
  const me = person('teacher')
  const today = (id: number, subject_name: string, taken: boolean) => ({ offering_id: id, for_day: '2026-12-31', subject_name, subject_code: 'CSE', section_name: 'N', teacher: null, taken, substitute: false, moved: false, start: '10:30:00', end: '11:30:00', room: null }) as unknown as TodayClassOut
  const work = { id: 3, title: 'Essay', kind: 'assignment', week_no: 2, counts: { submitted: 3, graded: 1 } } as unknown as AssignmentOut
  const home = { ...base(me), 'GET /offerings/mine': [CLASS], 'GET /offerings/7/assignments': [work] }
  const find = (name: string) => screen.findByRole('heading', { name }, { timeout: 5000 }).then((h) => within(h.closest('section')!))

  it('never says there is nothing when the server did not answer, and tries again', async () => {
    let down = true
    const or = (good: unknown) => () => (down ? fail(403, 'The server is busy') : good)
    serve({ ...home, 'GET /offerings/7/assignments': or([work]), 'GET /announcements': or([] as ChatOut[]) })
    open('/')
    const marks = await find('Waiting for marks'), news = await find('Announcements')
    expect(await marks.findByText('The server is busy')).toBeVisible()
    expect(await news.findByText('The server is busy')).toBeVisible()
    expect(screen.queryByText('Nothing to mark right now.')).toBeNull()
    expect(screen.queryByText('No messages yet.')).toBeNull()
    down = false
    await userEvent.click(marks.getByRole('button', { name: 'Try again' }))
    expect(await marks.findByText('2 answers')).toBeVisible()
  })
  it('one main button: the next class without attendance', async () => {
    serve({ ...home, 'GET /me/home': { work: [], classes_today: [today(1, 'Statistics', true), today(2, 'Web', false), today(3, 'Law', false)], classes_total: 3, classes_taken: 1 } })
    open('/')
    const card = await find('Today’s classes')
    expect(card.getAllByRole('link', { name: 'Take attendance' }).map((x) => x.classList.contains('main'))).toEqual([true, false])
    expect(card.getByRole('link', { name: 'Open' })).not.toHaveClass('main')
  })
})
