import { Link } from 'react-router-dom'
import { cn } from '@/lib/utils'
import BrandMark from './BrandMark'

const SIZES = {
  sm: { mark: 'sm', name: 'text-base' },
  md: { mark: 'md', name: 'text-lg' },
  lg: { mark: 'lg', name: 'text-xl' },
}

export default function BrandLockup({ size = 'md', to = '/', showSubtitle = true, className }) {
  const tokens = SIZES[size] || SIZES.md
  const content = (
    <>
      <BrandMark size={tokens.mark} />
      <span className="grid min-w-0 leading-none">
        <span className={cn('font-serif tracking-tight text-foreground', tokens.name)}>Birr AI</span>
        {showSubtitle && (
          <span className="mt-1 truncate font-mono text-[11px] text-muted-foreground">
            NBE document navigator
          </span>
        )}
      </span>
    </>
  )

  const classes = cn('inline-flex min-w-0 items-center gap-2.5 no-underline', className)

  if (!to) return <span className={classes}>{content}</span>

  return (
    <Link className={classes} to={to} aria-label="Birr AI home">
      {content}
    </Link>
  )
}
