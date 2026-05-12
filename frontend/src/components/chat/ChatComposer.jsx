export default function ChatComposer({
    input,
    setInput,
    inputRef,
    sending,
    draftHint,
    onSubmit,
    onKeyDown,
}) {
    return (
        <form className="chat-input-area" onSubmit={onSubmit}>
            <div className="chat-input-shell">
                <div className="chat-input-meta">
                    <span className="chat-input-kicker">Ask Higg AI</span>
                    <span className="chat-input-hint">{draftHint || 'Use Enter to send, Shift+Enter for a new line'}</span>
                </div>
                <textarea
                    ref={inputRef}
                    className="chat-input"
                    rows={1}
                    placeholder="Ask about NBE regulations…"
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={onKeyDown}
                    disabled={sending}
                />
            </div>
            <button
                type="submit"
                className="chat-send-btn"
                disabled={sending || !input.trim()}
                title="Send (Enter)"
            >
                {sending
                    ? <span className="loader" />
                    : <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M2 8h12M8 3l7 5-7 5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
                }
            </button>
        </form>
    )
}
