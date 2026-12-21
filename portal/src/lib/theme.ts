/** Light or dark, remembered in this browser. Light until the person chooses, like the app. */
import { useSyncExternalStore } from 'react'

export type Look = 'light' | 'dark' | 'system'
const KEY = 'theme'
const listeners = new Set<() => void>()
const deviceDark = () => window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false

let look: Look = read()
function read(): Look {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'dark' || v === 'system' ? v : 'light'
  } catch {
    return 'light' // storage is blocked
  }
}
const isDark = () => look === 'dark' || (look === 'system' && deviceDark())
function show() {
  if (isDark()) document.documentElement.dataset.theme = 'dark'
  else delete document.documentElement.dataset.theme
  listeners.forEach((f) => f())
}
export function setLook(next: Look) {
  look = next
  try {
    localStorage.setItem(KEY, next)
  } catch { /* works until the page is closed */ }
  show()
}
window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener('change', show)
window.addEventListener('storage', (e) => { // changed in another tab
  if (e.key !== KEY && e.key !== null) return
  look = read()
  show()
})
show()

const subscribe = (f: () => void) => {
  listeners.add(f)
  return () => void listeners.delete(f)
}
export const useLook = () => useSyncExternalStore(subscribe, () => look)
export const useDark = () => useSyncExternalStore(subscribe, isDark)
