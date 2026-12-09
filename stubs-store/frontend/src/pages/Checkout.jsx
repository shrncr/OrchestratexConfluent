import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, track } from '../api'
import { useStore, useViewEvent } from '../store'
import { Loading, PageTitle } from '../components/Layout'
import { Tier } from '../components/Header'
import { money } from '../format'

const ADDRESSES = {
  'ACC-10021': '2200 Harbor Logistics Pkwy, Dock 4, Tacoma, WA 98421',
  'ACC-10034': '150 Brightwater Medical Dr, IT Receiving, Lexington, KY 40503',
  'ACC-10058': '88 Copperline Plaza, Suite 300, Boise, ID 83702',
  'ACC-10077': '4100 Meridian Ridge Rd, Technology Dept, Fort Collins, CO 80525',
  'ACC-10093': '615 Industrial Way, Building B, Rockford, IL 61109',
}

function Step({ n, title, children }) {
  return (
    <section className="grid gap-x-8 gap-y-4 border-t border-ink pb-10 pt-4 sm:grid-cols-[150px_1fr]">
      <h2 className="flex items-baseline gap-3">
        <span className="text-lg font-bold">{n}. {title}</span>
      </h2>
      <div>{children}</div>
    </section>
  )
}

export default function Checkout() {
  const { ready, cart, account, accounts, signIn, refreshSession, notify } = useStore()
  const navigate = useNavigate()
  const [form, setForm] = useState({})
  const [placing, setPlacing] = useState(false)

  // One event per visit: checkout_started when there is something to check out, otherwise a plain page view.
  useViewEvent((page) => {
    if (cart.lines.length > 0) api('/checkout/start', { method: 'POST', body: { page } }).catch(() => {})
    else track('page_viewed', page)
  }, ready)

  useEffect(() => {
    if (!account) return
    setForm((f) => ({
      ...f,
      ship_to_name: account.contact_name,
      contact_email: account.contact_email,
      ship_to_address: ADDRESSES[account.account_id] ?? '',
      po_number: f.po_number ?? '',
      shipping_method: f.shipping_method ?? 'Ground, 5–7 business days',
      payment_terms: f.payment_terms ?? 'Net 30 on account',
    }))
  }, [account])

  if (!ready) return <Loading />

  if (cart.lines.length === 0) {
    return (
      <div className="page pt-12">
        <PageTitle title="Checkout">
          Your cart is empty. <Link to="/" className="link text-ink">Back to the catalog</Link>.
        </PageTitle>
      </div>
    )
  }

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const place = async (e) => {
    e.preventDefault()
    setPlacing(true)
    try {
      const { order_id } = await api('/orders', { method: 'POST', body: form })
      await refreshSession()
      navigate(`/orders/${order_id}`)
    } catch (err) {
      notify(err.message, 'error')
      setPlacing(false)
    }
  }

  return (
    <div className="page pt-12">
      <PageTitle title="Checkout" />
      <div className="grid gap-x-16 gap-y-12 lg:grid-cols-[1fr_320px]">
        <div>
          <Step n="1" title="Account">
            {!account ? (
              <>
                <p className="mb-4 text-sm text-ink-soft">Orders go on a business account so your terms and pricing apply. Choose one of the demo accounts.</p>
                <ul className="border-t border-rule">
                  {accounts.map((a) => (
                    <li key={a.account_id}>
                      <button
                        onClick={() => signIn(a.account_id)}
                        className="grid w-full cursor-pointer grid-cols-[1fr_auto] gap-x-4 border-b border-rule py-3 text-left hover:bg-paper-deep sm:px-2"
                      >
                        <span className="font-semibold">{a.company_name}</span>
                        <Tier tier={a.account_tier} />
                        <span className="text-sm text-ink-soft">{a.contact_name}</span>
                        <span className="font-mono text-sm text-ink-soft">{a.account_id}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <div className="grid grid-cols-[1fr_auto] gap-x-4">
                <span className="font-semibold">{account.company_name}</span>
                <Tier tier={account.account_tier} />
                <span className="text-sm text-ink-soft">{account.industry}</span>
                <span className="font-mono text-sm text-ink-soft">{account.account_id}</span>
              </div>
            )}
          </Step>

          {account && (
            <form onSubmit={place}>
              <Step n="2" title="Ship to">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div><label htmlFor="att">Attention</label><input id="att" required value={form.ship_to_name ?? ''} onChange={set('ship_to_name')} /></div>
                  <div><label htmlFor="em">Contact email</label><input id="em" type="email" value={form.contact_email ?? ''} onChange={set('contact_email')} /></div>
                  <div className="sm:col-span-2"><label htmlFor="addr">Address</label><input id="addr" required value={form.ship_to_address ?? ''} onChange={set('ship_to_address')} /></div>
                  <div className="sm:col-span-2">
                    <label htmlFor="ship">Method</label>
                    <select id="ship" value={form.shipping_method ?? ''} onChange={set('shipping_method')}>
                      <option>Ground, 5–7 business days</option>
                      <option>Expedited, 2–3 business days</option>
                      <option>White-glove delivery, racked on site</option>
                    </select>
                  </div>
                </div>
              </Step>

              <Step n="3" title="Billing">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div><label htmlFor="po">PO number (optional)</label><input id="po" className="figure" value={form.po_number ?? ''} onChange={set('po_number')} /></div>
                  <div>
                    <label htmlFor="terms">Terms</label>
                    <select id="terms" value={form.payment_terms ?? ''} onChange={set('payment_terms')}>
                      <option>Net 30 on account</option>
                      <option>Corporate card on file</option>
                    </select>
                  </div>
                  <div className="sm:col-span-2"><label htmlFor="notes">Notes for the warehouse</label><textarea id="notes" rows={3} value={form.notes ?? ''} onChange={set('notes')} /></div>
                </div>
              </Step>

              <div className="border-t border-ink pt-6 sm:pl-[182px]">
                <button type="submit" disabled={placing} className="btn-buy w-full sm:w-auto sm:min-w-[280px]">
                  {placing ? 'Placing order…' : `Place order for ${money(cart.total)}`}
                </button>
                <p className="mt-3 text-sm text-ink-soft">This is a demo store. No payment is taken and nothing ships.</p>
              </div>
            </form>
          )}
        </div>

        <aside className="lg:sticky lg:top-6 lg:self-start">
          <div className="box bg-paper-deep px-4 pb-1 pt-3"><div className="flex items-baseline justify-between">
            <h2 className="text-lg">Order summary</h2>
            <Link to="/cart" className="text-sm underline decoration-ink/30 hover:decoration-ink">Edit</Link>
          </div>
          <ul className="mt-2 text-sm">
            {cart.lines.map((l) => (
              <li key={l.product_id} className="border-b border-rule py-3">
                <div>{l.product_name}</div>
                <div className="figure mt-0.5 flex justify-between text-sm text-ink-soft">
                  <span>{l.quantity} × {money(l.unit_price)}</span>
                  <span className="text-ink">{money(l.line_total)}</span>
                </div>
              </li>
            ))}
          </ul>
          <div className="flex items-baseline justify-between py-4">
            <span className="font-bold">Total</span>
            <span className="figure text-xl font-bold">{money(cart.total)}</span>
          </div>
          </div>
        </aside>
      </div>
    </div>
  )
}
