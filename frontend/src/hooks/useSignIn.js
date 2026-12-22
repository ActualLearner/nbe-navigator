import { useLocation, useNavigate } from 'react-router-dom'

/** Props of a link to the sign-in page, which returns to the page the reader is on. */
export function useSignInLink() {
  const { pathname, search } = useLocation()
  // Nothing to return to on the home page: the chat is what comes next.
  return { to: '/auth', state: pathname === '/' ? null : { from: pathname + search } }
}

/** The same as an action, for a button that needs an account. */
export function useSignIn() {
  const navigate = useNavigate()
  const { to, state } = useSignInLink()
  return () => navigate(to, { state })
}
