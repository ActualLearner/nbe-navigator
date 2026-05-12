export default function MessageActions({ onCopy, onEdit }) {
    return (
        <div className="msg-actions" aria-label="Message actions">
            <button type="button" className="msg-action-btn" onClick={onCopy}>
                Copy
            </button>
            <button type="button" className="msg-action-btn" onClick={onEdit}>
                Edit prompt
            </button>
        </div>
    )
}
