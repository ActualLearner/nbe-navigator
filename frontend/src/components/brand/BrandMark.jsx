const SIZES = {
  sm: 32,
  md: 36,
  lg: 48,
}

export default function BrandMark({ size = 'md' }) {
  const box = SIZES[size] || SIZES.md
  const img = Math.round(box * 0.68)

  return (
    <span className="brand-mark" style={{ width: box, height: box }} aria-hidden="true">
      <img src="/brand/N_logo_1.png" alt="" width={img} height={img} />
    </span>
  )
}
