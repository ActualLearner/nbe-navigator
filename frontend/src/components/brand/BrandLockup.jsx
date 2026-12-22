import { Link } from 'react-router-dom'
import { cn } from '@/lib/utils'
import BrandMark from './BrandMark'

const SIZES = {
  sm: { mark: 'sm', name: 'text-base' },
  md: { mark: 'md', name: 'text-lg' },
  lg: { mark: 'lg', name: 'text-xl' },
}

export default function BrandLockup({ size = 'md', to = '/', className = '' }) {
  const tokens = SIZES[size] || SIZES.md
  const content = (
    <>
      <BrandMark size={tokens.mark} />
      <span className={cn('font-display text-foreground', tokens.name)}>Birr AI</span>
    </>
  )

  const classes = cn('inline-flex min-w-0 items-center gap-2 no-underline', className)

  if (!to) return <span className={classes}>{content}</span>

  return (
    <Link className={classes} to={to} aria-label="Birr AI home">
      {content}
    </Link>
  )
}
