// What a visitor may read about a failure. Only Birr AI's API decides that:
// every error it sends carries a `user_message` written for people (see
// backend/src/config/exceptions.py). Anything else, such as a provider's
// error text, a proxy's HTML page or a JavaScript exception, is replaced by
// the caller's fallback, so internals never reach the screen.

// fetch() rejects with a TypeError whose text differs per browser
// (Chrome, Firefox, Safari, React Native); never show those raw.
const NETWORK_FAILURE = /failed to fetch|networkerror|load failed|network request failed/i

export const OFFLINE_MESSAGE = 'We couldn’t reach Birr AI. Check your connection and try again.'

export function isNetworkFailure(error) {
  return error?.name === 'TypeError' && NETWORK_FAILURE.test(error.message || '')
}

// An error whose text was written for the person reading it, such as a form's
// own check ("Passwords do not match.").
export function shownError(message, fields = {}) {
  return Object.assign(new Error(message), fields, { userMessage: message })
}

// The error for a failed API response. `data` is the parsed JSON body, or null
// when the response had none or wasn't JSON (a proxy's error page, say).
export function apiError(status, data) {
  const body = data && typeof data === 'object' && !Array.isArray(data) ? data : null
  const text = typeof body?.user_message === 'string' ? body.user_message.trim() : ''
  const error = new Error(text || `Request failed: ${status}`)
  error.status = status
  error.code = body?.code
  error.response = body
  if (text) error.userMessage = text
  return error
}

export function getErrorMessage(error, fallback = 'We could not complete that request. Please try again.') {
  if (isNetworkFailure(error)) return OFFLINE_MESSAGE
  const text = error?.userMessage
  return typeof text === 'string' && text ? text : fallback
}
