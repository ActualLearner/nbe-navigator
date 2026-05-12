import { useEffect, useState } from 'react'

export default function MessageActions({ content, onEdit }) {
    const [copied, setCopied] = useState(false)

    useEffect(() => {
        if (!copied) return undefined
        const timer = window.setTimeout(() => setCopied(false), 1800)
        return () => window.clearTimeout(timer)
    }, [copied])

    function handleCopy() {
        navigator.clipboard.writeText(content)
        setCopied(true)
    }

    const buttonStyle = {
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 4,
        padding: '4px 8px',
        borderRadius: 'var(--radius-sm)',
        border: '1px solid var(--border-default)',
        background: 'var(--bg-surface)',
        color: 'var(--text-tertiary)',
        fontSize: 12,
        fontFamily: 'inherit',
        cursor: 'pointer',
        transition: 'all 0.15s var(--ease-smooth)',
    }

    return (
        <div aria-label="Message actions" style={{ display: 'flex', gap: 8, marginTop: 6 }}>
            <button
                type="button"
                onClick={handleCopy}
                style={buttonStyle}
                onMouseEnter={e => {
                    e.currentTarget.style.background = 'var(--bg-hover)'
                    e.currentTarget.style.color = 'var(--text-primary)'
                    e.currentTarget.style.borderColor = 'var(--border-strong)'
                }}
                onMouseLeave={e => {
                    e.currentTarget.style.background = 'var(--bg-surface)'
                    e.currentTarget.style.color = 'var(--text-tertiary)'
                    e.currentTarget.style.borderColor = 'var(--border-default)'
                }}
            >
                {copied ? 'Copied' : 'Copy'}
            </button>
            <button
                type="button"
                onClick={onEdit}
                style={buttonStyle}
                onMouseEnter={e => {
                    e.currentTarget.style.background = 'var(--bg-hover)'
                    e.currentTarget.style.color = 'var(--text-primary)'
                    e.currentTarget.style.borderColor = 'var(--border-strong)'
                }}
                onMouseLeave={e => {
                    e.currentTarget.style.background = 'var(--bg-surface)'
                    e.currentTarget.style.color = 'var(--text-tertiary)'
                    e.currentTarget.style.borderColor = 'var(--border-default)'
                }}
            >
                Edit prompt
            </button>
        </div>
    )
}