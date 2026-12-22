import { useEffect, useState } from 'react'
import { Check, Copy } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { toast } from '../../lib/toast'

export default function CopyLinkButton({ path }) {
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (!copied) return undefined
    const timer = setTimeout(() => setCopied(false), 2000)
    return () => clearTimeout(timer)
  }, [copied])

  async function copy() {
    try {
      await navigator.clipboard.writeText(`${window.location.origin}${path}`)
      setCopied(true)
    } catch {
      toast.error('Could not copy the link. You can copy the page address from your browser.')
    }
  }

  const Icon = copied ? Check : Copy
  return (
    <>
      <Button variant="ghost" onClick={copy}><Icon aria-hidden="true" />{copied ? 'Copied' : 'Copy link'}</Button>
      <span className="sr-only" role="status">{copied ? 'Link copied' : ''}</span>
    </>
  )
}
