import '@fontsource-variable/figtree/wght.css'
import '@fontsource-variable/source-sans-3/wght.css'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { App } from './App'
import { ApiError } from './lib/api'
import { BrandContext, loadBrand } from './lib/brand'
import { watchPointer } from './lib/pointer'
import { AuthProvider } from './lib/session'
import { reloadWhenUpdated } from './lib/version'
import './styles.css'
import './pages.css'
import { FeedbackProvider } from './ui/feedback'

const cache = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000, // going back to a page shows it at once; after 15 seconds it also asks again
      retry: (n, e) => n < 2 && (!(e instanceof ApiError) || e.status === 0 || e.status >= 500),
    },
  },
})

watchPointer()
reloadWhenUpdated()
void loadBrand().then((brand) =>
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <BrandContext.Provider value={brand}>
        <QueryClientProvider client={cache}>
          <BrowserRouter basename="/portal">
            <FeedbackProvider>
              <AuthProvider>
                <App />
              </AuthProvider>
            </FeedbackProvider>
          </BrowserRouter>
        </QueryClientProvider>
      </BrandContext.Provider>
    </StrictMode>,
  ),
)
