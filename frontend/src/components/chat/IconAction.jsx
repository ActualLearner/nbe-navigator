import { cn } from '@/lib/utils'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'

/** A quiet icon button (or link) that says what it does on hover and to screen readers. */
export default function IconAction({ label, tooltip = label, href = undefined, active = false, className = '', children, ...props }) {
  const classes = cn(
    'grid h-8 w-8 shrink-0 place-items-center rounded-lg text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring [&_svg]:size-4',
    active && 'bg-accent text-accent-foreground',
    className
  )
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        {href
          ? <a href={href} target="_blank" rel="noopener noreferrer" aria-label={label} className={classes}>{children}</a>
          : <button type="button" aria-label={label} className={classes} {...props}>{children}</button>}
      </TooltipTrigger>
      <TooltipContent>{tooltip}</TooltipContent>
    </Tooltip>
  )
}
