const SIZE_STYLES = {
  sm: { box: 28, icon: 18, radius: 8, inset: 3 },
  md: { box: 32, icon: 21, radius: 8, inset: 4 },
  lg: { box: 48, icon: 32, radius: 10, inset: 6 },
}

export default function BrandMark({ size = 'md' }) {
  const { box, icon, radius, inset } = SIZE_STYLES[size] ?? SIZE_STYLES.md

  return (
    <span
      aria-hidden="true"
      style={{
        width: box,
        height: box,
        borderRadius: radius,
        padding: inset,
        background: 'linear-gradient(180deg, hsl(42, 40%, 84%), hsl(38, 36%, 70%))',
        border: '1px solid hsl(38, 28%, 52%)',
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        flexShrink: 0,
        overflow: 'hidden',
      }}
    >
      <img
        src="/brand/android-chrome-192x192.png"
        alt=""
        width={icon}
        height={icon}
        style={{
          display: 'block',
          width: icon,
          height: icon,
          objectFit: 'contain',
          filter: 'contrast(1.35) saturate(0.85)',
        }}
      />
    </span>
  )
}
