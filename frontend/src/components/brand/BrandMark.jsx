import { cn } from '@/lib/utils'

const SIZES = {
  sm: 'h-8 w-8',
  md: 'h-9 w-9',
  lg: 'h-11 w-11',
}

export default function BrandMark({ size = 'md', className = '' }) {
  return (
    <span
      className={cn('inline-flex shrink-0 items-center justify-center', SIZES[size] || SIZES.md, className)}
      aria-hidden="true"
    >
      <img src="/brand/birr-ai-mark.svg" alt="" className="h-full w-full object-contain" />
    </span>
  )
}
