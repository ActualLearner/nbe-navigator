import { cn } from '@/lib/utils'

/*
  Guilloché rosette — the engine-turned engraving pattern of banknotes and
  security documents, rendered as 24 rotated ellipses. Tinted via currentColor
  so it follows the copper primary in light mode and the lightened copper in
  dark mode. Purely decorative.
*/
const ROTATIONS = Array.from({ length: 24 }, (_, i) => i * 7.5)

export default function Guilloche({ className = '', style = undefined }) {
  return (
    <svg
      viewBox="0 0 600 600"
      aria-hidden="true"
      className={cn('pointer-events-none absolute text-primary', className)}
      style={style}
    >
      <g fill="none" stroke="currentColor" strokeWidth="0.6">
        {ROTATIONS.map((deg) => (
          <ellipse key={deg} cx="300" cy="300" rx="280" ry="105" transform={`rotate(${deg} 300 300)`} />
        ))}
      </g>
    </svg>
  )
}
