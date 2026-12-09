import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { useStore } from '../store'
import { money } from '../format'

export function Wordmark({ className = '' }) {
  return (
    <Link to="/" className={`flex items-center gap-3 leading-none ${className}`}>
      <img src="/favicon.svg" alt="" className="h-8 w-8" />
      <span>
        <span className="block text-xl font-bold leading-none">Stubs</span>
        <span className="block text-sm leading-tight text-ink-soft">Technology Supply</span>
      </span>
    </Link>
  )
}

/** Account tier as plain text. */
export function Tier({ tier, className = '' }) {
  return <span className={`text-sm text-ink-soft ${className}`}>{tier} account</span>
}

function AccountPicker() {
  const { accounts, account, signIn, notify } = useStore()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const ref = useRef(null)

  useEffect(() => {
    const close = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false)
    const esc = (e) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [])

  const choose = async (id) => {
    setOpen(false)
    await signIn(id, pathname)
    const a = accounts.find((x) => x.account_id === id)
    notify(a ? `Signed in as ${a.contact_name} (${a.company_name}).` : 'Signed out. Your cart is saved until you sign back in.')
  }

  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} className="cursor-pointer text-left" aria-expanded={open}>
        <span className="block text-sm text-ink-soft">{account ? `Signed in as ${account.contact_name}` : 'Not signed in'}</span>
        <span className="block max-w-[240px] truncate font-semibold">
          {account ? account.company_name : 'Sign in as…'}
          <span className="ml-1 text-ink-soft">▾</span>
        </span>
      </button>
      {open && (
        <div className="box absolute right-0 z-30 mt-2 w-[340px] bg-paper shadow-[0_4px_12px_rgba(0,0,0,0.12)]">
          <div className="border-b border-rule px-4 py-2 text-sm text-ink-soft">Demo business accounts</div>
          {accounts.map((a) => (
            <button
              key={a.account_id}
              onClick={() => choose(a.account_id)}
              className={`block w-full cursor-pointer border-b border-rule px-4 py-2.5 text-left hover:bg-paper-deep ${account?.account_id === a.account_id ? 'bg-paper-deep' : ''}`}
            >
              <span className="block font-semibold">{a.company_name}</span>
              <span className="block text-sm text-ink-soft">
                {a.contact_name}, {a.account_tier} account
              </span>
            </button>
          ))}
          <button onClick={() => choose(null)} className="w-full cursor-pointer px-4 py-2.5 text-left text-sm text-ink-soft hover:bg-paper-deep hover:text-ink">
            {account ? 'Sign out' : 'Keep browsing without signing in'}
          </button>
        </div>
      )}
    </div>
  )
}

const navClass = (active) => `py-1 ${active ? 'font-semibold text-ink' : 'text-ink-soft hover:text-ink hover:underline'}`

export default function Header() {
  const { cart, account } = useStore()
  const { pathname } = useLocation()
  return (
    <header className="border-b border-rule">
      <div className="bg-paper-deep">
        <div className="page flex h-8 items-center justify-between gap-4 text-sm text-ink-soft">
          <span className="truncate">Net 30 terms for approved accounts. Free freight on orders over $25,000.</span>
          <span className="hidden shrink-0 sm:block">
            {account ? `Your account rep: ${account.assigned_rep}` : 'Sales: 1-800-555-0142'}
          </span>
        </div>
      </div>
      <div className="page flex flex-wrap items-center gap-x-10 gap-y-3 py-4">
        <Wordmark />
        <nav className="flex items-center gap-6">
          <NavLink to="/" end className={() => navClass(pathname === '/' || pathname.startsWith('/products'))}>
            Catalog
          </NavLink>
          <NavLink to="/pricing" className={({ isActive }) => navClass(isActive)}>
            Volume pricing
          </NavLink>
          <NavLink to="/quote" className={({ isActive }) => navClass(isActive)}>
            Request a quote
          </NavLink>
        </nav>
        <div className="ml-auto flex items-center gap-8">
          <AccountPicker />
          <Link to="/cart" className="box px-4 py-1.5 text-right leading-tight hover:border-ink-soft">
            <span className="block text-sm text-ink-soft">Cart ({cart.item_count})</span>
            <span className="figure block font-semibold">{money(cart.total)}</span>
          </Link>
        </div>
      </div>
    </header>
  )
}
