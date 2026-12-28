/**
 * After an update of the server, a page that is still open asks for files that are gone, and would stay white.
 * Loading it again gets the new version. Not twice in 10 seconds: then the file is really missing.
 */
const KEY = 'portal-reloaded-at'

export function reloadWhenUpdated(reload: () => void = () => location.reload()) {
  const onMissing = (e: Event) => {
    if (Date.now() - Number(sessionStorage.getItem(KEY)) < 10_000) return
    sessionStorage.setItem(KEY, String(Date.now()))
    e.preventDefault() // no error on the way out
    reload()
  }
  window.addEventListener('vite:preloadError', onMissing)
  return () => window.removeEventListener('vite:preloadError', onMissing)
}
