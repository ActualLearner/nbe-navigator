import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

/** A labelled text field, or another control given as children. `action` sits at the end of the label's line. */
export default function Field({ id, label, hint = '', action = null, children = null, ...input }) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <Label htmlFor={id}>{label}</Label>
        {action}
      </div>
      {children || <Input id={id} {...input} />}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}
