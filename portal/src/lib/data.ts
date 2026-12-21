/** Reading and saving data. Each read has a key; after saving, the reads it changes are asked again. */
import { useMutation, useQuery, useQueryClient, type QueryKey } from '@tanstack/react-query'
import { useToast } from '../ui/feedback'
import { ApiError, api } from './api'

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

/** "/offerings/3/grades?x=1" -> ["offerings", "3", "grades", "?x=1"] */
export function keyOf(path: string): QueryKey {
  const [address, search] = path.split('?')
  return [...address!.split('/').filter(Boolean), ...(search ? [`?${search}`] : [])]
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
