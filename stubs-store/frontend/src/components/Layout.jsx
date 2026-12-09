import { Link, Outlet } from 'react-router-dom'
import Header from './Header'
import { useStore } from '../store'

function Toast() {
  const { toast } = useStore()
  if (!toast) return null
  return (
    <div className={`fixed bottom-0 left-0 right-0 z-50 ${toast.tone === 'error' ? 'bg-signal' : 'bg-ink'} text-white`} role="status">
      <div key={toast.id} className="page py-3 text-sm">{toast.message}</div>
    </div>
  )
}

function Footer() {
  return (
    <footer className="mt-24 border-t border-rule bg-paper-deep">
      <div className="page grid gap-x-10 gap-y-6 py-8 text-sm text-ink-soft sm:grid-cols-[2fr_1fr_1fr]">
        <p className="max-w-md">
          Every server and storage array is burn-in tested for 24 hours at our integration center before it ships.
          <span className="mt-2 block">Stubs Technology Supply is a fictional company. This store is a demo and takes no payment.</span>
        </p>
        <ul className="space-y-1">
          <li><Link to="/" className="link">Catalog</Link></li>
          <li><Link to="/pricing" className="link">Volume pricing</Link></li>
          <li><Link to="/quote" className="link">Request a quote</Link></li>
        </ul>
        <p>
          Sales: <span className="text-ink">1-800-555-0142</span>
          <br />
          Monday to Friday, 7am to 7pm Central
        </p>
      </div>
    </footer>
  )
}

export default function Layout() {
  return (
    <div className="flex min-h-screen flex-col">
      <Header />
      <main className="flex-1">
        <Outlet />
      </main>
      <Footer />
      <Toast />
    </div>
  )
}

export function Loading() {
  return <div className="page py-24 text-ink-soft">Loading…</div>
}

/** Page heading with an optional intro paragraph. */
export function PageTitle({ title, children }) {
  return (
    <div className="mb-10 max-w-3xl">
      <h1 className="text-2xl">{title}</h1>
      {children && <p className="mt-3 max-w-xl text-ink-soft">{children}</p>}
    </div>
  )
}
