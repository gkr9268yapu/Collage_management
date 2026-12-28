import { expect, it, vi } from 'vitest'
import { reloadWhenUpdated } from '../lib/version'

it('loads the page again when a file of the old version is gone, but not for ever', () => {
  vi.useFakeTimers({ now: new Date('2027-01-20T10:00:00') })
  sessionStorage.clear()
  const reload = vi.fn()
  const stop = reloadWhenUpdated(reload)
  const missing = () => window.dispatchEvent(new Event('vite:preloadError', { cancelable: true }))
  missing()
  expect(reload).toHaveBeenCalledTimes(1)
  missing()
  expect(reload).toHaveBeenCalledTimes(1)
  vi.advanceTimersByTime(60_000)
  missing()
  expect(reload).toHaveBeenCalledTimes(2)
  stop()
  vi.useRealTimers()
})
