import { useLayoutEffect } from 'react'
import { useLocation } from 'react-router-dom'

const positions = new Map()

/**
 * Going back returns to where the reader was, and a click on the page's own link
 * to its top. For pages that scroll inside an element.
 */
export function useScrollMemory(scrollerRef) {
  const { key, search } = useLocation()
  useLayoutEffect(() => {
    const scroller = scrollerRef.current
    if (positions.has(key)) scroller.scrollTop = positions.get(key)
    else if (!search) scroller.scrollTop = 0
    return () => { positions.set(key, scroller.scrollTop) }
  }, [key, search, scrollerRef])
}
