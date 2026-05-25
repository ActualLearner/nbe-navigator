import { Link } from 'react-router-dom'
import BrandMark from './BrandMark'

const SIZE_STYLES = {
    sm: { gap: 8, textSize: 14, mark: 'sm' },
    md: { gap: 10, textSize: 15, mark: 'md' },
    lg: { gap: 12, textSize: 19, mark: 'lg' },
}

export default function BrandLockup({
    size = 'md',
    to = '/',
    align = 'left',
    showText = true,
    className,
    style,
}) {
    const tokens = SIZE_STYLES[size] ?? SIZE_STYLES.md
    const content = (
        <>
            <BrandMark size={tokens.mark} />
            {showText && (
                <span style={{
                    fontWeight: 600,
                    fontSize: tokens.textSize,
                    letterSpacing: '-0.01em',
                    color: 'var(--text-primary)',
                    lineHeight: 1.1,
                    textAlign: align,
                    whiteSpace: 'nowrap',
                }}>
                    NBE Navigator
                </span>
            )}
        </>
    )

    const sharedStyle = {
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: align === 'center' ? 'center' : 'flex-start',
        gap: tokens.gap,
        minWidth: 0,
        textDecoration: 'none',
        color: 'inherit',
        ...style,
    }

    if (to) {
        return (
            <Link to={to} className={className} style={sharedStyle} aria-label="NBE Navigator">
                {content}
            </Link>
        )
    }

    return (
        <div className={className} style={sharedStyle}>
            {content}
        </div>
    )
}
