import { useLocation, useNavigate } from 'react-router-dom'

/** Opens the sign-in page, which returns to the page the reader was on. */
export function useSignIn() {
  const navigate = useNavigate()
  const { pathname, search } = useLocation()
  return () => navigate('/auth', { state: { from: pathname + search } })
}
