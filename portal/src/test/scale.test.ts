import postcss from 'postcss'
import { expect, it } from 'vitest'
import { oneScale } from '../../scale.ts'

const out = (css: string) => postcss([oneScale()]).process(css, { from: undefined }).css

it('turns sizes into parts of the one scale, and keeps thin lines sharp', () => {
  expect(out('a { padding: 8px 16px; margin: -4px; border: 1px solid }')).toBe('a { padding: 0.5rem 1rem; margin: -0.25rem; border: 1px solid }')
  expect(out('a { height: calc(100vh - 40px) }')).toBe('a { height: calc(100vh - 2.5rem) }')
})

it('never makes text smaller than 12 px', () => {
  expect(out('a { font-size: 16px }')).toBe('a { font-size: max(12px, 1rem) }')
  expect(out('a { font-size: 11px }')).toBe('a { font-size: max(11px, 0.6875rem) }') // it was already smaller on purpose
})

it('leaves the scale itself, screen widths, pictures and the paper of an answer as they are', () => {
  for (const css of ['html { font-size: 12px }', '@media (max-width: 760px) { a { color: red } }', '.answer p { margin: 16px }', '.rich .ql-editor { padding: 32px }', "a { background: url('x-20px.png') }"]) expect(out(css)).toBe(css)
})
