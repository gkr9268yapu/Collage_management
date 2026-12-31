/** Reading and saving data. Each read has a key; after saving, the reads it changes are asked again. */
import { useMutation, useQuery, useQueryClient, type QueryClient, type QueryKey } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useToast } from '../ui/feedback'
import { ApiError, api } from './api'
import type { OpenedIn, UnreadOut } from './types'

/** Reads one address of the API. `path: null` = not needed yet. The key is the path, so refreshing
 * "/offerings/3" also refreshes everything below it. */
export function useGet<T>(path: string | null, options: { every?: number; keep?: boolean } = {}) {
  return useQuery<T, ApiError>({
    queryKey: keyOf(path ?? ''),
    queryFn: ({ signal }) => api<T>(path!, { signal }),
    enabled: path !== null,
    refetchInterval: options.every,
    placeholderData: options.keep ? (old) => old : undefined,
  })
}

/** Asks the server something that needs a body, like "what happens when I choose this". Kept like a normal read. */
export function useAsk<T>(path: string, body: object | null) {
  return useQuery<T, ApiError>({ queryKey: [...keyOf(path), JSON.stringify(body)], queryFn: ({ signal }) => api<T>(path, { json: body, signal }), enabled: body !== null, retry: false })
}

/** "/offerings/3/grades?x=1" -> ["offerings", "3", "grades", "?x=1"] */
export function keyOf(path: string): QueryKey {
  const [address, search] = path.split('?')
  return [...address!.split('/').filter(Boolean), ...(search ? [`?${search}`] : [])]
}

/** The red number on the bell changed. A question that is still on its way would bring the old number: stop it first. */
export async function newOnBell(cache: QueryClient, now?: UnreadOut) {
  const key = keyOf('/me/notifications/unread')
  await cache.cancelQueries({ queryKey: key })
  if (now) cache.setQueryData(key, now)
  else await cache.invalidateQueries({ queryKey: key })
}

/** I opened a page myself, not from the bell: the notifications that lead to it are read (`page: null` = none do). */
export function useOpened(page: OpenedIn['page'] | null, ids?: number[]) {
  const cache = useQueryClient()
  const which = ids?.join()
  useEffect(() => {
    if (!page || which === '') return
    void api<UnreadOut>('/me/notifications/opened', { json: { page, ids: which?.split(',').map(Number) ?? null } })
      .then((r) => newOnBell(cache, r))
      .catch(() => {}) // the page itself says when something is wrong
  }, [page, which, cache])
}

/** Runs a change; shows the server's reason if it fails, then asks again for what may have changed. */
export function useSave<V = void, R = unknown>(
  run: (v: V) => Promise<R>,
  options: { again?: string[]; done?: string | ((r: R, v: V) => string | undefined); quiet?: boolean; then?: (r: R, v: V) => void } = {},
) {
  const cache = useQueryClient()
  const toast = useToast()
  return useMutation<R, ApiError, V>({
    mutationFn: run,
    onSuccess: async (r, v) => {
      const text = typeof options.done === 'function' ? options.done(r, v) : options.done
      if (text) toast(text)
      options.then?.(r, v)
      await Promise.all((options.again ?? []).map((p) => cache.invalidateQueries({ queryKey: keyOf(p) })))
    },
    onError: (e) => {
      if (!options.quiet && e.status !== 401) toast(e.message, 'bad')
    },
  })
}
