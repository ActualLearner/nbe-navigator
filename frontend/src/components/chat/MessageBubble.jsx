import SourceCitations from './SourceCitations'
import MessageActions from './MessageActions'

function formatDate(iso) {
    const date = new Date(iso)
    const now = new Date()
    const diff = now - date
    if (diff < 86400000) return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    if (diff < 604800000) return date.toLocaleDateString([], { weekday: 'short' })
    return date.toLocaleDateString([], { month: 'short', day: 'numeric' })
}

export default function MessageBubble({ msg, onCopy, onEdit }) {
    const isHuman = msg.role === 'human'
    const sources = Array.isArray(msg.source_urls) ? msg.source_urls : []

    return (
        <div className={`msg ${isHuman ? 'msg-human' : 'msg-ai'}`}>
            {!isHuman && <div className="msg-avatar">H</div>}
            <div className="msg-body">
                <div className="msg-content">{msg.content}</div>
                {!isHuman && <SourceCitations sources={sources} />}
                <div className="msg-time">{formatDate(msg.created_at)}</div>
                {!isHuman && <MessageActions onCopy={onCopy} onEdit={onEdit} />}
            </div>
        </div>
    )
}
