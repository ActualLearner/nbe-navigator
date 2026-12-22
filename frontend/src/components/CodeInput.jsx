import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'

// A 6-digit emailed code. Monospace because it is read digit by digit;
// one-time-code lets phones offer the code straight from the email.
export default function CodeInput({ id, value, onChange, autoFocus = false, className = '' }) {
  return (
    <Input
      id={id}
      value={value}
      onChange={(e) => onChange(e.target.value.replace(/\D/g, '').slice(0, 6))}
      inputMode="numeric"
      autoComplete="one-time-code"
      pattern="\d{6}"
      maxLength={6}
      placeholder="123456"
      autoFocus={autoFocus}
      required
      className={cn('font-mono text-lg tracking-[0.4em]', className)}
    />
  )
}
