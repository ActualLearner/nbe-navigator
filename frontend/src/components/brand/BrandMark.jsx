import { cn } from '@/lib/utils'

const SIZES = {
  sm: 'h-8 w-8',
  md: 'h-9 w-9',
  lg: 'h-11 w-11',
}

export default function BrandMark({ size = 'md', className }) {
  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center justify-center overflow-hidden rounded-md border bg-card',
        SIZES[size] || SIZES.md,
        className
      )}
      aria-hidden="true"
    >
      <img src="/brand/N_logo_1.png" alt="" className="h-[64%] w-[64%] object-contain" />
    </span>
  )
}
