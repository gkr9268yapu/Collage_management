// Runs before the page is drawn, so a dark portal never flashes white. The rest is in src/lib/theme.ts.
try {
  var t = localStorage.getItem('theme')
  if (t === 'dark' || (t === 'system' && matchMedia('(prefers-color-scheme: dark)').matches)) document.documentElement.dataset.theme = 'dark'
} catch (e) { /* storage is blocked: light */ }
