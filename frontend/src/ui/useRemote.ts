import { useCallback, useEffect, useRef, useState } from 'react'
import { errorMessage } from '../api/client'

export const REFRESH_MS = 10_000

export function canRefresh(visible: boolean, firstPage: boolean, reviewing: boolean) {
  return visible && firstPage && !reviewing
}

export function useRemote<T>(load: (signal: AbortSignal) => Promise<T>, autoRefresh = false) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState<string>()
  const [loading, setLoading] = useState(true)
  const [updated, setUpdated] = useState<Date>()
  const controller = useRef<AbortController | null>(null)

  const refresh = useCallback(async () => {
    if (controller.current) return
    const request = new AbortController()
    controller.current = request
    setLoading(true)
    setError(undefined)
    try {
      const value = await load(request.signal)
      if (!request.signal.aborted) {
        setData(value)
        setUpdated(new Date())
      }
    } catch (failure) {
      if (!request.signal.aborted) setError(errorMessage(failure))
    } finally {
      if (controller.current === request) {
        controller.current = null
        setLoading(false)
      }
    }
  }, [load])

  useEffect(() => {
    setData(undefined)
    setUpdated(undefined)
    void refresh()
    return () => {
      controller.current?.abort()
      controller.current = null
    }
  }, [refresh])

  useEffect(() => {
    if (!autoRefresh) return
    const timer = window.setInterval(() => {
      if (canRefresh(document.visibilityState === 'visible', true, false)) void refresh()
    }, REFRESH_MS)
    return () => window.clearInterval(timer)
  }, [autoRefresh, refresh])

  return { data, error, loading, updated, refresh }
}
