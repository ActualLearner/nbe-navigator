const SIZE_STYLES = {
  sm: { box: 28, icon: 16, radius: 8 },
  md: { box: 32, icon: 18, radius: 10 },
  lg: { box: 48, icon: 28, radius: 14 },
}

export default function BrandMark({ size = 'md' }) {
  const { box, icon, radius } = SIZE_STYLES[size] ?? SIZE_STYLES.md

  return (
    <span
      aria-hidden="true"
      style={{
        width: box,
        height: box,
        borderRadius: radius,
        background: 'var(--accent-soft)',
        border: '1px solid var(--accent-border)',
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        flexShrink: 0,
      }}
    >
      <img
        src="/brand/favicon-32x32.png"
        alt=""
        width={icon}
        height={icon}
        style={{ display: 'block' }}
      />
    </span>
  )
}
