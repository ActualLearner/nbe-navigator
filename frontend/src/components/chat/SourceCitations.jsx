function sourceLabel(url) {
    try {
        const parsed = new URL(url)
        return parsed.hostname.replace(/^www\./, '')
    } catch {
        return 'Source'
    }
}

export default function SourceCitations({ sources = [] }) {
    if (!sources.length) return null

    return (
        <section className="msg-sources" aria-label="Source citations">
            <div className="msg-sources-header">
                <span className="msg-sources-label">Sources</span>
                <span className="msg-sources-count">{sources.length}</span>
            </div>
            <div className="msg-sources-list">
                {sources.map((url, index) => (
                    <a
                        key={`${url}-${index}`}
                        className="msg-source-card"
                        href={url}
                        target="_blank"
                        rel="noreferrer"
                    >
                        <span className="msg-source-index">{index + 1}</span>
                        <span className="msg-source-meta">
                            <span className="msg-source-host">{sourceLabel(url)}</span>
                            <span className="msg-source-url">{url}</span>
                        </span>
                    </a>
                ))}
            </div>
        </section>
    )
}
