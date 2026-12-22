import { useEffect, useRef } from 'react'

/** Scrolls along with an answer as it grows, unless the reader scrolled up. */
export function useFollowAnswer(messages, visit) {
  const scrollerRef = useRef(/** @type {HTMLDivElement | null} */ (null))
  const following = useRef(true)
  const reached = useRef(0)

  useEffect(() => {
    following.current = true
    reached.current = 0
    if (scrollerRef.current) scrollerRef.current.scrollTop = 0
  }, [visit])

  useEffect(() => {
    const scroller = scrollerRef.current
    const question = scroller && [...scroller.querySelectorAll('[data-question]')].at(-1)
    if (!question || !following.current) return
    // Down to the end, but never past the question: a long answer is read from its start.
    const end = scroller.scrollHeight - scroller.clientHeight
    const questionTop = scroller.scrollTop + question.getBoundingClientRect().top - scroller.getBoundingClientRect().top - 16
    const target = Math.min(end, questionTop)
    if (target <= scroller.scrollTop) return
    scroller.scrollTop = target
    reached.current = scroller.scrollTop
  }, [messages])

  return {
    scrollerRef,
    onScroll() { if (scrollerRef.current.scrollTop < reached.current - 8) following.current = false },
    follow() { following.current = true },
  }
}
