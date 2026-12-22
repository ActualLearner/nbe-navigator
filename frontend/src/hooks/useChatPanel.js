import { useEffect, useRef, useState, useSyncExternalStore } from 'react'

const STORAGE_KEY = 'birr-chat-sidebar'
// Opens at DEFAULT and drags between MIN (just enough to read a chat's name)
// and MAX, always leaving CHAT_MIN for the conversation. Dragging it GRACE
// below MIN closes it.
const DEFAULT = 280
const MIN = 220
const MAX = 400
const GRACE = 36
const CHAT_MIN = 480

function clampWidth(width) {
  return Math.max(MIN, Math.min(width, MAX, window.innerWidth - CHAT_MIN))
}

function loadPanel() {
  try {
    const { width, collapsed } = JSON.parse(window.localStorage.getItem(STORAGE_KEY)) || {}
    return { width: clampWidth(Number(width) || DEFAULT), collapsed: Boolean(collapsed) }
  } catch {
    return { width: DEFAULT, collapsed: false } // prerendering, or storage is blocked
  }
}

function savePanel(panel) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(panel))
  } catch {
    // Private mode: the panel still works for this visit.
  }
}

function onWindowResize(listener) {
  window.addEventListener('resize', listener)
  return () => window.removeEventListener('resize', listener)
}

/** The list of chats: a panel that can be resized, or a drawer on phones. */
export function useChatPanel() {
  // /chat is prerendered as the narrow layout, and hydration starts from it.
  const narrow = useSyncExternalStore(onWindowResize, () => window.innerWidth < 768, () => true)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [panel, setPanel] = useState(loadPanel)
  const [dragging, setDragging] = useState(false)
  const dragStart = useRef(null)

  useEffect(() => onWindowResize(() => setPanel(prev => ({ ...prev, width: clampWidth(prev.width) }))), [])

  useEffect(() => {
    if (!dragging) savePanel(panel)
  }, [panel, dragging])

  function setOpen(open) {
    if (narrow) setDrawerOpen(open)
    // Reopens at the default width, not wherever a drag left it.
    else setPanel(prev => ({ width: open ? clampWidth(DEFAULT) : prev.width, collapsed: !open }))
  }

  function endDrag() {
    dragStart.current = null
    setDragging(false)
  }

  const handle = {
    onPointerDown(event) {
      event.preventDefault()
      event.currentTarget.setPointerCapture(event.pointerId)
      dragStart.current = { x: event.clientX, width: panel.width }
      setDragging(true)
    },
    onPointerMove(event) {
      if (!dragStart.current) return
      const width = dragStart.current.width + event.clientX - dragStart.current.x
      if (width < MIN - GRACE) {
        endDrag()
        setOpen(false)
      } else {
        setPanel({ width: clampWidth(width), collapsed: false })
      }
    },
    onPointerUp: endDrag,
    onPointerCancel: endDrag,
  }

  return { narrow, open: narrow ? drawerOpen : !panel.collapsed, setOpen, width: panel.width, dragging, handle }
}
