export default function BrandMark({ size = 'md' }) {
  return (
    <span className={`brand-mark brand-mark-${size}`} aria-hidden="true">
      B
    </span>
  )
}
