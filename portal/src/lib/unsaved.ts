import { useEffect, useRef } from 'react'

/** Asks before a page with unsaved changes is left: by a link, the back button's reload, or closing the tab. */
export function useUnsaved(dirty: boolean | (() => boolean)) {
  const now = useRef(dirty)
  now.current = dirty
  useEffect(() => {
    const unsaved = () => (typeof now.current === 'function' ? now.current() : now.current)
    const close = (e: BeforeUnloadEvent) => unsaved() && e.preventDefault()
    const click = (e: MouseEvent) => {
      const a = (e.target as Element).closest?.('a[href]')
      if (!a || a.getAttribute('target') === '_blank' || e.ctrlKey || e.metaKey || !unsaved()) return
      if (!confirm('You have changes that are not saved. Leave this page?')) {
        e.preventDefault()
        e.stopPropagation()
      }
    }
    window.addEventListener('beforeunload', close)
    document.addEventListener('click', click, true)
    return () => {
      window.removeEventListener('beforeunload', close)
      document.removeEventListener('click', click, true)
    }
  }, [])
}
