import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { api, rotateSessionId, track } from './api'

const StoreContext = createContext(null)

const EMPTY_CART = { lines: [], item_count: 0, total: 0 }

export function StoreProvider({ children }) {
  const [catalog, setCatalog] = useState(null)
  const [accounts, setAccounts] = useState([])
  const [session, setSession] = useState(null)
  const [toast, setToast] = useState(null)
  const toastTimer = useRef(null)

  const notify = useCallback((message, tone = 'success') => {
    clearTimeout(toastTimer.current)
    setToast({ message, tone, id: Date.now() })
    toastTimer.current = setTimeout(() => setToast(null), 3200)
  }, [])

  const refreshSession = useCallback(async () => {
    const s = await api('/session')
    setSession(s)
    return s
  }, [])

  useEffect(() => {
    Promise.all([api('/catalog'), api('/accounts'), api('/session')])
      .then(([c, a, s]) => {
        setCatalog(c)
        setAccounts(a)
        setSession(s)
      })
      .catch((e) => notify(`Could not reach the store API: ${e.message}`, 'error'))
  }, [notify])

  // Each mutation returns the updated session from the backend (cart total is computed server-side).
  const run = useCallback(
    async (fn) => {
      try {
        const s = await fn()
        if (s?.session_id) setSession(s)
        return s
      } catch (e) {
        notify(e.message, 'error')
        throw e
      }
    },
    [notify],
  )

  const value = useMemo(() => {
    const productsById = Object.fromEntries((catalog?.products ?? []).map((p) => [p.id, p]))
    return {
      ready: Boolean(catalog && session),
      catalog,
      productsById,
      accounts,
      session,
      account: session?.account ?? null,
      cart: session?.cart ?? EMPTY_CART,
      toast,
      notify,
      refreshSession,
      // Leaving an account (sign out or switch) makes the backend send signed_out with the cart still in the session.
      signIn: (account_id, page) => run(() => api('/session/account', { method: 'POST', body: { account_id, page } })),
      addToCart: (product_id, quantity, page) =>
        run(() => api('/cart/items', { method: 'POST', body: { product_id, quantity, page } })),
      setQuantity: (product_id, quantity, page) =>
        run(() => api(`/cart/items/${product_id}`, { method: 'PATCH', body: { quantity, page } })),
      removeItem: (product_id, page) =>
        run(() => api(`/cart/items/${product_id}?page=${encodeURIComponent(page ?? '')}`, { method: 'DELETE' })),
      resetSession: async () => {
        await api('/session/reset', { method: 'POST' }).catch(() => {})
        rotateSessionId()
        return refreshSession()
      },
    }
  }, [catalog, accounts, session, toast, notify, refreshSession, run])

  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>
}

export const useStore = () => useContext(StoreContext)

/**
 * Sends one view event per navigation (keyed on location.key), once `ready` is true.
 * `send` receives the page path and does the tracking call.
 */
export function useViewEvent(send, ready = true) {
  const location = useLocation()
  const sentFor = useRef(null)
  const page = location.pathname + location.search
  useEffect(() => {
    if (!ready || sentFor.current === location.key) return
    sentFor.current = location.key
    send(page)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, location.key])
}

export const usePageView = () => useViewEvent((page) => track('page_viewed', page))
