import { useCallback, useEffect, useRef } from 'react'

/**
 * A callback that keeps its identity between renders and always runs the
 * newest version of `callback`. For handlers of memoised components, never to
 * be called while rendering.
 */
export function useStableCallback(callback) {
  const newest = useRef(callback)
  useEffect(() => { newest.current = callback })
  return useCallback((...args) => newest.current(...args), [])
}
