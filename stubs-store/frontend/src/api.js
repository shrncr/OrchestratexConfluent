// All calls go to the FastAPI backend (proxied by Vite). The browser never talks to Kafka.

const SESSION_KEY = 'stubs.session_id'

function newSessionId() {
  return crypto.randomUUID()
}

export function getSessionId() {
  let id = null
  try {
    id = localStorage.getItem(SESSION_KEY)
    if (!id) {
      id = newSessionId()
      localStorage.setItem(SESSION_KEY, id)
    }
  } catch {
    id = id || (window.__stubsSession ||= newSessionId())
  }
  return id
}

export function rotateSessionId() {
  const id = newSessionId()
  try {
    localStorage.setItem(SESSION_KEY, id)
  } catch {
    window.__stubsSession = id
  }
  return id
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: {
      'Content-Type': 'application/json',
      'X-Session-Id': getSessionId(),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  let data = null
  try {
    data = await res.json()
  } catch {
    /* empty body */
  }
  if (!res.ok) {
    const detail = data?.detail
    const msg = typeof detail === 'string' ? detail : Array.isArray(detail) ? detail.map((d) => d.msg).join(', ') : res.statusText
    throw new ApiError(msg || 'Request failed', res.status)
  }
  return data
}

export const track = (event_type, page, product_id) =>
  api('/track', { method: 'POST', body: { event_type, page, product_id } }).catch((e) =>
    console.warn('track failed', e),
  )
