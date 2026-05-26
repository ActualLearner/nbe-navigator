import { useState, useEffect, useCallback, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import BrandLockup from '../components/brand/BrandLockup'
import { api } from '../lib/api'

function IconSearch() {
    return (
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden>
            <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.4" />
            <path d="M10.5 10.5L13.5 13.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
    )
}

function IconFilter() {
    return (
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden>
            <path d="M2 4h12M4 8h8M6 12h4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
    )
}

function IconDoc() {
    return (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden>
            <path d="M3 2h7l3 3v9H3V2z" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
            <path d="M10 2v3h3" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
            <path d="M5 8h6M5 11h4" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
        </svg>
    )
}

function IconLink() {
    return (
        <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden>
            <path d="M6.5 9.5a3.536 3.536 0 0 0 5 0l2-2a3.536 3.536 0 0 0-5-5L7.5 3.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
            <path d="M9.5 6.5a3.536 3.536 0 0 0-5 0l-2 2a3.536 3.536 0 0 0 5 5l1-1" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
    )
}

function IconChevronLeft() {
    return (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden>
            <path d="M10 12L6 8l4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
    )
}

function IconChevronRight() {
    return (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden>
            <path d="M6 4l4 4-4 4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
    )
}

function IconBack() {
    return (
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden>
            <path d="M10 12L6 8l4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
    )
}

function IconX() {
    return (
        <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden>
            <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
        </svg>
    )
}

function fileTypeBadge(type) {
    const map = {
        pdf: { label: 'PDF', bg: 'hsl(39, 25%, 14%)', color: 'hsl(39, 42%, 68%)' },
        html: { label: 'HTML', bg: 'hsl(210, 25%, 12%)', color: 'hsl(210, 40%, 62%)' },
        docx: { label: 'DOCX', bg: 'hsl(220, 20%, 14%)', color: 'hsl(220, 35%, 66%)' },
        other: { label: 'FILE', bg: 'hsl(220, 10%, 14%)', color: 'hsl(220, 8%, 50%)' },
    }
    return map[type] || map.other
}

function formatDate(value) {
    if (!value) return null
    const [year, month] = value.split('-')
    if (!month) return year
    const date = new Date(Number(year), Number(month) - 1)
    return date.toLocaleDateString('en-US', { year: 'numeric', month: 'short' })
}

function useDebounce(value, delay) {
    const [debounced, setDebounced] = useState(value)

    useEffect(() => {
        const timer = setTimeout(() => setDebounced(value), delay)
        return () => clearTimeout(timer)
    }, [value, delay])

    return debounced
}

function SkeletonCard() {
    return (
        <div style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            borderRadius: 'var(--radius-lg)',
            padding: '16px 20px',
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
        }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <div style={{ width: 36, height: 36, borderRadius: 'var(--radius-md)', background: 'var(--bg-elevated)' }} />
                <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <div style={{ height: 13, width: '60%', borderRadius: 4, background: 'var(--bg-elevated)' }} />
                    <div style={{ height: 11, width: '35%', borderRadius: 4, background: 'var(--bg-elevated)' }} />
                </div>
            </div>
            <div style={{ height: 11, width: '90%', borderRadius: 4, background: 'var(--bg-elevated)' }} />
            <div style={{ height: 11, width: '75%', borderRadius: 4, background: 'var(--bg-elevated)' }} />
        </div>
    )
}

function DocCard({ doc }) {
    const [hovered, setHovered] = useState(false)
    const badge = fileTypeBadge(doc.file_type)
    const date = formatDate(doc.publication_date)

    return (
        <a
            href={doc.source_url}
            target="_blank"
            rel="noopener noreferrer"
            onMouseEnter={() => setHovered(true)}
            onMouseLeave={() => setHovered(false)}
            style={{
                display: 'flex',
                flexDirection: 'column',
                gap: 10,
                background: hovered ? 'var(--bg-elevated)' : 'var(--bg-surface)',
                border: `1px solid ${hovered ? 'var(--border-default)' : 'var(--border-subtle)'}`,
                borderRadius: 'var(--radius-lg)',
                padding: '16px 20px',
                textDecoration: 'none',
                cursor: 'pointer',
                transition: 'background 0.15s var(--ease-smooth), border-color 0.15s var(--ease-smooth), transform 0.15s var(--ease-smooth)',
                transform: hovered ? 'translateY(-1px)' : 'none',
            }}
        >
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12 }}>
                <div style={{
                    width: 36,
                    height: 36,
                    flexShrink: 0,
                    borderRadius: 'var(--radius-md)',
                    background: badge.bg,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: badge.color,
                }}>
                    <IconDoc />
                </div>

                <div style={{ flex: 1, minWidth: 0 }}>
                    <p style={{
                        fontSize: 13,
                        fontWeight: 500,
                        color: 'var(--text-primary)',
                        lineHeight: 1.4,
                        overflow: 'hidden',
                        display: '-webkit-box',
                        WebkitLineClamp: 2,
                        WebkitBoxOrient: 'vertical',
                    }}>
                        {doc.title || doc.filename}
                    </p>

                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 4, flexWrap: 'wrap' }}>
                        {doc.category && (
                            <span style={{
                                fontSize: 11,
                                fontWeight: 500,
                                color: 'var(--accent-text)',
                                background: 'var(--accent-soft)',
                                borderRadius: 'var(--radius-full)',
                                padding: '2px 8px',
                                border: '1px solid var(--accent-border)',
                            }}>
                                {doc.category}
                            </span>
                        )}
                        {date && <span style={{ fontSize: 11, color: 'var(--text-tertiary)' }}>{date}</span>}
                        <span style={{
                            fontSize: 10,
                            fontWeight: 600,
                            color: badge.color,
                            background: badge.bg,
                            borderRadius: 'var(--radius-sm)',
                            padding: '1px 5px',
                            letterSpacing: '0.04em',
                        }}>
                            {badge.label}
                        </span>
                    </div>
                </div>

                <div style={{
                    color: hovered ? 'var(--text-secondary)' : 'var(--text-tertiary)',
                    flexShrink: 0,
                    marginTop: 2,
                    transition: 'color 0.15s var(--ease-smooth)',
                }}>
                    <IconLink />
                </div>
            </div>

            {doc.summary && (
                <p style={{
                    fontSize: 12,
                    color: 'var(--text-secondary)',
                    lineHeight: 1.55,
                    overflow: 'hidden',
                    display: '-webkit-box',
                    WebkitLineClamp: 2,
                    WebkitBoxOrient: 'vertical',
                }}>
                    {doc.summary}
                </p>
            )}

            {!doc.embedded && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: 'hsl(39, 35%, 48%)' }}>
                    <div style={{ width: 6, height: 6, borderRadius: '50%', background: 'hsl(39, 40%, 48%)' }} />
                    Not yet indexed in AI
                </div>
            )}
        </a>
    )
}

function Chip({ label, active, onClick }) {
    const [hovered, setHovered] = useState(false)

    return (
        <button
            onClick={onClick}
            onMouseEnter={() => setHovered(true)}
            onMouseLeave={() => setHovered(false)}
            style={{
                padding: '5px 12px',
                borderRadius: 'var(--radius-full)',
                fontSize: 12,
                fontWeight: 500,
                border: `1px solid ${active ? 'var(--accent-border)' : hovered ? 'var(--border-default)' : 'var(--border-subtle)'}`,
                background: active ? 'var(--accent-soft)' : hovered ? 'var(--bg-hover)' : 'transparent',
                color: active ? 'var(--accent-text)' : hovered ? 'var(--text-secondary)' : 'var(--text-tertiary)',
                cursor: 'pointer',
                transition: 'all 0.14s var(--ease-smooth)',
                whiteSpace: 'nowrap',
            }}
        >
            {label}
        </button>
    )
}

function Pagination({ page, totalPages, onChange }) {
    if (totalPages <= 1) return null

    function PageButton({ n, children, disabled }) {
        const active = n === page
        const [hovered, setHovered] = useState(false)

        return (
            <button
                onClick={() => !disabled && !active && onChange(n)}
                onMouseEnter={() => setHovered(true)}
                onMouseLeave={() => setHovered(false)}
                disabled={disabled || active}
                style={{
                    width: 32,
                    height: 32,
                    borderRadius: 'var(--radius-md)',
                    border: `1px solid ${active ? 'var(--accent-border)' : hovered ? 'var(--border-default)' : 'transparent'}`,
                    background: active ? 'var(--accent-soft)' : hovered ? 'var(--bg-hover)' : 'transparent',
                    color: active ? 'var(--accent-text)' : hovered ? 'var(--text-secondary)' : 'var(--text-tertiary)',
                    fontSize: 13,
                    fontWeight: active ? 600 : 400,
                    cursor: disabled || active ? 'default' : 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    transition: 'all 0.14s var(--ease-smooth)',
                }}
            >
                {children || n}
            </button>
        )
    }

    const visiblePages = []
    const delta = 1

    for (let index = 1; index <= totalPages; index += 1) {
        if (index === 1 || index === totalPages || (index >= page - delta && index <= page + delta)) {
            visiblePages.push(index)
        }
    }

    const visible = []
    for (let index = 0; index < visiblePages.length; index += 1) {
        if (index > 0 && visiblePages[index] - visiblePages[index - 1] > 1) visible.push('...')
        visible.push(visiblePages[index])
    }

    return (
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, justifyContent: 'center', paddingTop: 8 }}>
            <PageButton n={page - 1} disabled={page === 1}>
                <IconChevronLeft />
            </PageButton>
            {visible.map((value, index) => (
                value === '...'
                    ? <span key={`ellipsis-${index}`} style={{ color: 'var(--text-tertiary)', fontSize: 13, padding: '0 4px' }}>...</span>
                    : <PageButton key={value} n={value} />
            ))}
            <PageButton n={page + 1} disabled={page === totalPages}>
                <IconChevronRight />
            </PageButton>
        </div>
    )
}

const SORT_OPTIONS = [
    { value: '-created_at', label: 'Newest first' },
    { value: 'created_at', label: 'Oldest first' },
    { value: '-upload_year', label: 'Year (newest)' },
    { value: 'upload_year', label: 'Year (oldest)' },
    { value: 'title', label: 'Title A-Z' },
    { value: '-title', label: 'Title Z-A' },
    { value: 'category', label: 'Category A-Z' },
]

export default function DocumentsPage() {
    const navigate = useNavigate()

    const [query, setQuery] = useState('')
    const [category, setCategory] = useState('')
    const [sort, setSort] = useState('-created_at')
    const [embedded, setEmbedded] = useState('')
    const [hasSummary, setHasSummary] = useState('')
    const [yearFrom, setYearFrom] = useState('')
    const [yearTo, setYearTo] = useState('')
    const [page, setPage] = useState(1)
    const [data, setData] = useState(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState(null)
    const [showAdvanced, setShowAdvanced] = useState(false)

    const debouncedQuery = useDebounce(query, 300)
    const abortRef = useRef(null)

    const fetchDocuments = useCallback(() => {
        if (abortRef.current) abortRef.current.current = false

        const alive = { current: true }
        abortRef.current = alive

        setLoading(true)
        setError(null)

        api.documents.list({
            q: debouncedQuery,
            category,
            sort,
            embedded,
            has_summary: hasSummary,
            year_from: yearFrom,
            year_to: yearTo,
            page,
            page_size: 24,
        })
            .then(result => {
                if (alive.current) {
                    setData(result)
                    setLoading(false)
                }
            })
            .catch(err => {
                if (alive.current) {
                    setError(err.message)
                    setLoading(false)
                }
            })

        return () => {
            alive.current = false
        }
    }, [debouncedQuery, category, sort, embedded, hasSummary, yearFrom, yearTo, page])

    useEffect(() => {
        const cleanup = fetchDocuments()
        return cleanup
    }, [fetchDocuments])

    useEffect(() => {
        setPage(1)
    }, [debouncedQuery, category, sort, embedded, hasSummary, yearFrom, yearTo])

    const activeFilters = (debouncedQuery ? 1 : 0) + (category ? 1 : 0) + (embedded ? 1 : 0) + (hasSummary ? 1 : 0) + (yearFrom ? 1 : 0) + (yearTo ? 1 : 0)

    function clearAll() {
        setQuery('')
        setCategory('')
        setSort('-created_at')
        setEmbedded('')
        setHasSummary('')
        setYearFrom('')
        setYearTo('')
        setPage(1)
    }

    return (
        <div style={{
            minHeight: '100dvh',
            background: 'var(--bg-base)',
            color: 'var(--text-primary)',
        }}>
            <header style={{
                borderBottom: '1px solid var(--border-subtle)',
                background: 'var(--bg-surface)',
                position: 'sticky',
                top: 0,
                zIndex: 20,
            }}>
                <div style={{
                    maxWidth: 1100,
                    margin: '0 auto',
                    padding: '0 24px',
                    minHeight: 56,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 16,
                }}>
                    <BrandLockup size="sm" to="/" style={{ padding: '10px 0' }} />

                    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end' }}>
                            <p style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-primary)', letterSpacing: '-0.01em', textAlign: 'right' }}>
                                Document Index
                            </p>
                            {data && (
                                <p style={{ fontSize: 11, color: 'var(--text-tertiary)', marginTop: 1 }}>
                                    {data.count.toLocaleString()} document{data.count !== 1 ? 's' : ''}
                                </p>
                            )}
                        </div>
                        <button
                            onClick={() => navigate('/chat')}
                            style={{
                                display: 'flex',
                                alignItems: 'center',
                                gap: 6,
                                padding: '8px 12px',
                                borderRadius: 'var(--radius-md)',
                                border: '1px solid var(--border-default)',
                                background: 'transparent',
                                color: 'var(--text-secondary)',
                                fontSize: 13,
                                fontWeight: 500,
                                cursor: 'pointer',
                                fontFamily: 'inherit',
                                transition: 'all 0.16s var(--ease-smooth)',
                            }}
                            onMouseEnter={e => { e.currentTarget.style.background = 'var(--bg-hover)'; e.currentTarget.style.color = 'var(--text-primary)' }}
                            onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--text-secondary)' }}
                        >
                            <IconBack />
                            Back to chat
                        </button>
                    </div>
                </div>
            </header>

            <div style={{
                maxWidth: 1100,
                margin: '0 auto',
                padding: '20px 24px 0',
            }}>
                <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end' }}>
                    <div style={{
                        flex: 1,
                        minWidth: 220,
                        position: 'relative',
                        display: 'flex',
                        alignItems: 'center',
                    }}>
                        <span style={{
                            position: 'absolute',
                            left: 12,
                            color: 'var(--text-tertiary)',
                            display: 'flex',
                            alignItems: 'center',
                            pointerEvents: 'none',
                        }}>
                            <IconSearch />
                        </span>
                        <input
                            value={query}
                            onChange={e => setQuery(e.target.value)}
                            placeholder="Search by title, category, or summary..."
                            style={{
                                width: '100%',
                                padding: '9px 36px 9px 36px',
                                background: 'var(--bg-surface)',
                                border: '1px solid var(--border-default)',
                                borderRadius: 'var(--radius-md)',
                                color: 'var(--text-primary)',
                                fontSize: 13,
                                outline: 'none',
                                transition: 'border-color 0.15s var(--ease-smooth)',
                            }}
                            onFocus={e => { e.target.style.borderColor = 'var(--accent-border)' }}
                            onBlur={e => { e.target.style.borderColor = 'var(--border-default)' }}
                        />
                        {query && (
                            <button
                                onClick={() => setQuery('')}
                                style={{
                                    position: 'absolute',
                                    right: 10,
                                    color: 'var(--text-tertiary)',
                                    background: 'none',
                                    border: 'none',
                                    cursor: 'pointer',
                                    display: 'flex',
                                    alignItems: 'center',
                                    padding: 4,
                                    borderRadius: 4,
                                }}
                                onMouseEnter={e => { e.currentTarget.style.color = 'var(--text-secondary)' }}
                                onMouseLeave={e => { e.currentTarget.style.color = 'var(--text-tertiary)' }}
                            >
                                <IconX />
                            </button>
                        )}
                    </div>

                    <div style={{ position: 'relative', display: 'flex', alignItems: 'center', gap: 6 }}>
                        <span style={{ color: 'var(--text-tertiary)', display: 'flex', alignItems: 'center' }}>
                            <IconFilter />
                        </span>
                        <select
                            value={sort}
                            onChange={e => setSort(e.target.value)}
                            style={{
                                padding: '9px 12px',
                                background: 'var(--bg-surface)',
                                border: '1px solid var(--border-default)',
                                borderRadius: 'var(--radius-md)',
                                color: 'var(--text-secondary)',
                                fontSize: 13,
                                cursor: 'pointer',
                                outline: 'none',
                                appearance: 'none',
                                paddingRight: 28,
                            }}
                        >
                            {SORT_OPTIONS.map(option => (
                                <option key={option.value} value={option.value}>{option.label}</option>
                            ))}
                        </select>
                        <span style={{
                            position: 'absolute',
                            right: 10,
                            top: '50%',
                            transform: 'translateY(-50%)',
                            pointerEvents: 'none',
                            color: 'var(--text-tertiary)',
                        }}>
                            <svg width="10" height="10" viewBox="0 0 10 10" fill="none"><path d="M2 3.5l3 3 3-3" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" /></svg>
                        </span>
                    </div>

                    <button
                        onClick={() => setShowAdvanced(!showAdvanced)}
                        style={{
                            padding: '8px 12px',
                            borderRadius: 'var(--radius-md)',
                            border: `1px solid ${showAdvanced ? 'var(--accent-border)' : 'var(--border-default)'}`,
                            background: showAdvanced ? 'var(--accent-soft)' : 'var(--bg-surface)',
                            color: showAdvanced ? 'var(--accent-text)' : 'var(--text-secondary)',
                            fontSize: 12,
                            fontWeight: 500,
                            cursor: 'pointer',
                            transition: 'all 0.14s var(--ease-smooth)',
                        }}
                    >
                        {showAdvanced ? 'Hide filters' : 'More filters'}
                    </button>
                </div>

                {data?.categories?.length > 0 && (
                    <div style={{
                        display: 'flex',
                        gap: 8,
                        flexWrap: 'wrap',
                        marginTop: 12,
                        paddingBottom: 4,
                    }}>
                        <Chip label="All" active={!category} onClick={() => setCategory('')} />
                        {data.categories.map(item => (
                            <Chip
                                key={item}
                                label={item}
                                active={category === item}
                                onClick={() => setCategory(category === item ? '' : item)}
                            />
                        ))}
                    </div>
                )}

                {showAdvanced && (
                    <div style={{
                        marginTop: 12,
                        padding: '16px',
                        background: 'var(--bg-elevated)',
                        border: '1px solid var(--border-subtle)',
                        borderRadius: 'var(--radius-md)',
                        display: 'grid',
                        gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                        gap: 12,
                    }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                            <label style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.02em' }}>
                                Indexing Status
                            </label>
                            <select
                                value={embedded}
                                onChange={e => setEmbedded(e.target.value)}
                                style={{
                                    padding: '8px 10px',
                                    background: 'var(--bg-surface)',
                                    border: '1px solid var(--border-default)',
                                    borderRadius: 'var(--radius-md)',
                                    color: 'var(--text-secondary)',
                                    fontSize: 12,
                                    cursor: 'pointer',
                                    outline: 'none',
                                }}
                            >
                                <option value="">All documents</option>
                                <option value="true">Indexed in AI</option>
                                <option value="false">Pending indexing</option>
                            </select>
                        </div>

                        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                            <label style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.02em' }}>
                                Summary Status
                            </label>
                            <select
                                value={hasSummary}
                                onChange={e => setHasSummary(e.target.value)}
                                style={{
                                    padding: '8px 10px',
                                    background: 'var(--bg-surface)',
                                    border: '1px solid var(--border-default)',
                                    borderRadius: 'var(--radius-md)',
                                    color: 'var(--text-secondary)',
                                    fontSize: 12,
                                    cursor: 'pointer',
                                    outline: 'none',
                                }}
                            >
                                <option value="">All documents</option>
                                <option value="true">With summary</option>
                                <option value="false">Without summary</option>
                            </select>
                        </div>

                        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                            <label style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.02em' }}>
                                Year From
                            </label>
                            <input
                                type="number"
                                value={yearFrom}
                                onChange={e => setYearFrom(e.target.value)}
                                placeholder={data?.year_range?.min ? String(data.year_range.min) : "YYYY"}
                                style={{
                                    padding: '8px 10px',
                                    background: 'var(--bg-surface)',
                                    border: '1px solid var(--border-default)',
                                    borderRadius: 'var(--radius-md)',
                                    color: 'var(--text-secondary)',
                                    fontSize: 12,
                                    outline: 'none',
                                }}
                            />
                        </div>

                        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                            <label style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.02em' }}>
                                Year To
                            </label>
                            <input
                                type="number"
                                value={yearTo}
                                onChange={e => setYearTo(e.target.value)}
                                placeholder={data?.year_range?.max ? String(data.year_range.max) : "YYYY"}
                                style={{
                                    padding: '8px 10px',
                                    background: 'var(--bg-surface)',
                                    border: '1px solid var(--border-default)',
                                    borderRadius: 'var(--radius-md)',
                                    color: 'var(--text-secondary)',
                                    fontSize: 12,
                                    outline: 'none',
                                }}
                            />
                        </div>

                        {data?.embedded_stats && (
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                                <label style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.02em' }}>
                                    Stats
                                </label>
                                <div style={{ fontSize: 12, color: 'var(--text-tertiary)', lineHeight: 1.5 }}>
                                    <div>✓ {data.embedded_stats.indexed} indexed</div>
                                    <div>⏳ {data.embedded_stats.pending} pending</div>
                                </div>
                            </div>
                        )}
                    </div>
                )}

                {activeFilters > 0 && (
                    <div style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 8,
                        marginTop: 12,
                        fontSize: 12,
                        color: 'var(--text-tertiary)',
                    }}>
                        <span>{activeFilters} filter{activeFilters > 1 ? 's' : ''} active</span>
                        <button
                            onClick={clearAll}
                            style={{
                                fontSize: 12,
                                color: 'var(--accent-text)',
                                background: 'none',
                                border: 'none',
                                cursor: 'pointer',
                                padding: 0,
                                textDecoration: 'underline',
                                textDecorationColor: 'var(--accent-border)',
                            }}
                        >
                            Clear all
                        </button>
                    </div>
                )}
            </div>

            <div style={{
                maxWidth: 1100,
                margin: '0 auto',
                padding: '16px 24px 48px',
            }}>
                {error && (
                    <div style={{
                        padding: '16px 20px',
                        background: 'var(--red-soft)',
                        border: '1px solid hsl(0, 30%, 22%)',
                        borderRadius: 'var(--radius-lg)',
                        color: 'hsl(0, 40%, 68%)',
                        fontSize: 13,
                        marginBottom: 16,
                    }}>
                        {error}
                    </div>
                )}

                {loading && (
                    <div style={{
                        display: 'grid',
                        gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))',
                        gap: 12,
                    }}>
                        {Array.from({ length: 12 }).map((_, index) => <SkeletonCard key={index} />)}
                    </div>
                )}

                {!loading && !error && data && (
                    <>
                        {data.results.length === 0 ? (
                            <div style={{
                                textAlign: 'center',
                                padding: '80px 20px',
                                color: 'var(--text-tertiary)',
                            }}>
                                <div style={{ fontSize: 32, marginBottom: 12, opacity: 0.4 }}>[]</div>
                                <p style={{ fontSize: 14, fontWeight: 500, color: 'var(--text-secondary)' }}>No documents found</p>
                                <p style={{ fontSize: 13, marginTop: 6 }}>
                                    Try different search terms or clear the filters.
                                </p>
                                {activeFilters > 0 && (
                                    <button
                                        onClick={clearAll}
                                        style={{
                                            marginTop: 16,
                                            padding: '8px 16px',
                                            borderRadius: 'var(--radius-md)',
                                            border: '1px solid var(--border-default)',
                                            background: 'var(--bg-surface)',
                                            color: 'var(--text-secondary)',
                                            fontSize: 13,
                                            cursor: 'pointer',
                                        }}
                                    >
                                        Clear filters
                                    </button>
                                )}
                            </div>
                        ) : (
                            <>
                                <div style={{
                                    display: 'grid',
                                    gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))',
                                    gap: 12,
                                }}>
                                    {data.results.map(doc => <DocCard key={doc.id} doc={doc} />)}
                                </div>

                                {data.total_pages > 1 && (
                                    <div style={{ marginTop: 28 }}>
                                        <Pagination page={page} totalPages={data.total_pages} onChange={setPage} />
                                        <p style={{
                                            textAlign: 'center',
                                            fontSize: 12,
                                            color: 'var(--text-tertiary)',
                                            marginTop: 8,
                                        }}>
                                            Page {page} of {data.total_pages} - {data.count.toLocaleString()} total
                                        </p>
                                    </div>
                                )}
                            </>
                        )}
                    </>
                )}
            </div>
        </div>
    )
}