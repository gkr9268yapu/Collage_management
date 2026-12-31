import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Area, Input, Select } from '../ui/kit'
import { base, open, person, serve } from './server'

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
