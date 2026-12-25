/**
 * Remembers on <html data-by="mouse|keys"> how the person works right now.
 * Browsers keep the focus ring on a choice box after a choice with the mouse. styles.css hides it
 * then, and keeps it for people who move with the keyboard: they need it to see where they are.
 */
export function watchPointer(root: HTMLElement = document.documentElement) {
  const by = (how: 'mouse' | 'keys') => () => { root.dataset.by = how }
  const mouse = by('mouse')
  const keys = by('keys')
  const key = (e: KeyboardEvent) => { if (!['Shift', 'Control', 'Alt', 'Meta'].includes(e.key)) keys() }
  document.addEventListener('pointerdown', mouse, true)
  document.addEventListener('keydown', key, true)
  return () => { document.removeEventListener('pointerdown', mouse, true); document.removeEventListener('keydown', key, true) }
}
