import { Link } from 'react-router-dom'
import BrandMark from './BrandMark'

const SIZES = {
  sm: { mark: 'sm', title: 14, subtitle: 11 },
  md: { mark: 'md', title: 16, subtitle: 12 },
  lg: { mark: 'lg', title: 22, subtitle: 13 },
}

export default function BrandLockup({ size = 'md', to = '/', showSubtitle = true, style, className }) {
  const tokens = SIZES[size] || SIZES.md
  const content = (
    <>
      <BrandMark size={tokens.mark} />
      <span style={{ display: 'grid', minWidth: 0 }}>
        <span className="brand-name" style={{ fontSize: tokens.title }}>Birr-AI</span>
        {showSubtitle && <span className="brand-subtitle" style={{ fontSize: tokens.subtitle }}>NBE document navigator</span>}
      </span>
    </>
  )

  if (!to) {
    return <span className={className ? `brand-lockup ${className}` : 'brand-lockup'} style={style}>{content}</span>
  }

  return (
    <Link className={className ? `brand-lockup ${className}` : 'brand-lockup'} style={style} to={to} aria-label="Birr-AI home">
      {content}
    </Link>
  )
}
