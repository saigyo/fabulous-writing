import { useCallback, useRef, useState } from 'react'

/** Shared mutation wrapper for CRUD views: formats a thrown error via the
 * given message fn. A success clears the message only if no failure was
 * reported since its action started, so it never hides one the user has not
 * had a chance to read. */
export function useCrudError(format: (message: string) => string) {
  const [error, setError] = useState<string | null>(null)
  const failures = useRef(0)
  /** Sets an already-formatted error message directly, for callers with
   * their own try/catch (e.g. a load path alongside a `run`-based save
   * path, which may use a different message formatter than `format`). */
  const fail = useCallback((message: string): void => {
    failures.current++
    setError(message)
  }, [])
  const run = useCallback(
    async (action: () => Promise<void>, formatFailure = format): Promise<void> => {
      const failuresAtStart = failures.current
      try {
        await action()
        if (failures.current === failuresAtStart) setError(null)
      } catch (e) {
        fail(formatFailure(e instanceof Error ? e.message : String(e)))
      }
    },
    [format, fail],
  )
  const clear = useCallback((): void => {
    setError(null)
  }, [])
  return { error, run, fail, clear }
}
