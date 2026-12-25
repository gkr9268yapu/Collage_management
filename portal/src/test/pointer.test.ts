import { fireEvent } from '@testing-library/react'
import { expect, it } from 'vitest'
import { watchPointer } from '../lib/pointer'

it('knows whether the person uses the mouse or the keyboard', () => {
  const stop = watchPointer()
  const by = () => document.documentElement.dataset.by
  fireEvent.pointerDown(document.body)
  expect(by()).toBe('mouse')
  fireEvent.keyDown(document.body, { key: 'Shift' })
  expect(by()).toBe('mouse')
  fireEvent.keyDown(document.body, { key: 'Tab' })
  expect(by()).toBe('keys')
  stop()
  fireEvent.pointerDown(document.body)
  expect(by()).toBe('keys')
})
