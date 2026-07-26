import { useEffect, useRef } from 'react'

/*
  Animated number treatments for corpus stats.

  - useScramble: digits flicker through random values and settle left-to-right
    (position sweep, frame-rate independent). The centerpiece stat.
  - useCountUp: eased 0→target tween for secondary stats.

  Both run once when the element scrolls into view, honour
  prefers-reduced-motion, and expect tabular mono digits (.stat-digits) so the
  width never jitters mid-animation.
*/

const reducedMotion = () =>
  typeof window !== 'undefined' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

function observeOnce(el, cb) {
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          io.unobserve(entry.target)
          cb()
        }
      })
    },
    { threshold: 0.4 }
  )
  io.observe(el)
  return () => io.disconnect()
}

export function useScramble(finalText, { duration = 1100, delay = 0 } = {}) {
  const ref = useRef(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return undefined
    el.textContent = finalText
    if (reducedMotion()) return undefined

    return observeOnce(el, () => {
      const frameMs = 1000 / 30
      let raf
      const start = () => {
        const t0 = performance.now()
        let last = 0
        const tick = (now) => {
          if (now - last >= frameMs) {
            last = now
            const t = Math.min((now - t0) / duration, 1)
            const settled = Math.floor(t * finalText.length)
            el.textContent = [...finalText]
              .map((ch, i) => {
                if (i < settled || !/[0-9]/.test(ch)) return ch
                return String((Math.random() * 10) | 0)
              })
              .join('')
            if (t >= 1) {
              el.textContent = finalText
              return
            }
          }
          raf = requestAnimationFrame(tick)
        }
        raf = requestAnimationFrame(tick)
      }
      const timer = setTimeout(start, delay)
      return () => {
        clearTimeout(timer)
        cancelAnimationFrame(raf)
      }
    })
  }, [finalText, duration, delay])

  return ref
}

export function useCountUp(target, { duration = 1300, delay = 0 } = {}) {
  const ref = useRef(null)

  useEffect(() => {
    const el = ref.current
    if (!el || !Number.isFinite(target)) return undefined
    const finalText = target.toLocaleString('en')
    el.textContent = finalText
    if (reducedMotion()) return undefined

    return observeOnce(el, () => {
      let raf
      const ease = (t) => 1 - Math.pow(2, -10 * t)
      const start = () => {
        const t0 = performance.now()
        const tick = (now) => {
          const t = Math.min((now - t0) / duration, 1)
          el.textContent = Math.round(target * ease(t)).toLocaleString('en')
          if (t < 1) raf = requestAnimationFrame(tick)
        }
        raf = requestAnimationFrame(tick)
      }
      const timer = setTimeout(start, delay)
      return () => {
        clearTimeout(timer)
        cancelAnimationFrame(raf)
      }
    })
  }, [target, duration, delay])

  return ref
}
