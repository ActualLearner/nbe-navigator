import { useEffect, useState } from 'react'

const STORAGE_KEY = 'birr-ai-theme'

function currentTheme() {
  if (typeof document === 'undefined') return 'light'
  return document.documentElement.classList.contains('dark') ? 'dark' : 'light'
}

function applyTheme(theme) {
  document.documentElement.classList.toggle('dark', theme === 'dark')
  document.documentElement.style.colorScheme = theme
  window.localStorage.setItem(STORAGE_KEY, theme)
}

/**
 * The theme and its setter. The first value comes from the no-flash script in
 * index.html.
 * @returns {[string, (theme: string) => void]}
 */
export function useTheme() {
  const [theme, setTheme] = useState(currentTheme)

  useEffect(() => {
    applyTheme(theme)
  }, [theme])

  return [theme, setTheme]
}
