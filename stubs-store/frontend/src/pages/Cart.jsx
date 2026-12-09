import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useStore, usePageView } from '../store'
import { Loading, PageTitle } from '../components/Layout'
import { money, sku } from '../format'

function QuantityControl({ line, onCommit, disabled }) {
  const [draft, setDraft] = useState(String(line.quantity))
  useEffect(() => setDraft(String(line.quantity)), [line.quantity])

  // Commit on blur / Enter / step, so typing "10" doesn't send two cart events.
  const commit = (value) => {
    const n = Math.max(0, Math.floor(Number(value)))
    if (Number.isNaN(n) || n === line.quantity) return setDraft(String(line.quantity))
    onCommit(n)
  }

  const step = 'w-8 cursor-pointer py-1.5 text-ink-soft hover:bg-ink hover:text-paper disabled:opacity-40'
  return (
    <div className="inline-flex items-stretch border border-ink/40">
      <button disabled={disabled} onClick={() => commit(line.quantity - 1)} className={step} aria-label="Decrease">−</button>
      <input
        value={draft}
        disabled={disabled}
        onChange={(e) => setDraft(e.target.value.replace(/[^0-9]/g, ''))}
        onBlur={() => commit(draft)}
        onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
        className="figure !w-12 !border-0 !border-x !border-ink/20 !px-0 !py-1.5 text-center"
        aria-label="Quantity"
      />
      <button disabled={disabled} onClick={() => commit(line.quantity + 1)} className={step} aria-label="Increase">+</button>
    </div>
  )
}

export default function Cart() {
  const { ready, cart, account, productsById, setQuantity, removeItem, addToCart, notify } = useStore()
  const { pathname } = useLocation()
  const [busy, setBusy] = useState(false)
  usePageView()
  if (!ready) return <Loading />

  const wrap = async (fn) => {
    setBusy(true)
    try {
      await fn()
    } catch {
      /* toast already shown */
    } finally {
      setBusy(false)
    }
  }

  if (cart.lines.length === 0) {
    return (
      <div className="page pt-12">
        <PageTitle title="Your cart is empty">
          Add items from the <Link to="/" className="link text-ink">catalog</Link>, or{' '}
          <Link to="/quote" className="link text-ink">request a quote</Link> if you need contract pricing.
        </PageTitle>
      </div>
    )
  }

  const listTotal = cart.lines.reduce((s, l) => s + l.list_price * l.quantity, 0)
  const savings = listTotal - cart.total
  const hasHardware = cart.lines.some((l) => l.category !== 'Support & Warranty')
  const hasSupport = cart.lines.some((l) => l.category === 'Support & Warranty')
  const support = productsById['svc-care']

  return (
    <div className="page pt-12">
      <PageTitle title={`Shopping cart (${cart.item_count} ${cart.item_count === 1 ? 'item' : 'items'})`} />

      <div className="grid gap-x-16 gap-y-12 lg:grid-cols-[1fr_320px]">
        <div>
          <div className="hidden grid-cols-[1fr_120px_130px_110px] gap-4 border-b border-ink pb-2 sm:grid">
            <span className="label">Item</span>
            <span className="label text-right">Each</span>
            <span className="label text-center">Qty</span>
            <span className="label text-right">Line total</span>
          </div>
          {cart.lines.map((line) => (
            <div key={line.product_id} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-3 border-b border-rule py-5 sm:grid-cols-[1fr_120px_130px_110px]">
              <div>
                <Link to={`/products/${line.product_id}`} className="text-lg font-bold hover:underline">{line.product_name}</Link>
                <div className="mt-0.5 font-mono text-sm text-ink-soft">
                  {sku(line.product_id)}
                  <button
                    disabled={busy}
                    onClick={() => wrap(() => removeItem(line.product_id, pathname))}
                    className="ml-4 cursor-pointer underline decoration-ink/30 hover:text-signal"
                  >
                    Remove
                  </button>
                </div>
              </div>
              <div className="text-right">
                <div className="figure">{money(line.unit_price)}</div>
                {line.unit_price < line.list_price && (
                  <div className="figure text-sm text-ink-soft">list {money(line.list_price)}</div>
                )}
              </div>
              <div className="sm:text-center">
                <QuantityControl line={line} disabled={busy} onCommit={(q) => wrap(() => setQuantity(line.product_id, q, pathname))} />
              </div>
              <div className="figure text-right">{money(line.line_total)}</div>
            </div>
          ))}

          {hasHardware && !hasSupport && support && (
            <div className="mt-8 flex flex-wrap items-baseline justify-between gap-4 border-l-2 border-ink pl-4">
              <p className="max-w-md text-sm text-ink-soft">
                <span className="font-semibold text-ink">No support plan in this order.</span> {support.name} covers one
                system with next-business-day parts for <span className="figure">{money(support.price)}</span> a year.
              </p>
              <button
                disabled={busy}
                onClick={() => wrap(async () => {
                  await addToCart(support.id, 1, pathname)
                  notify(`Added ${support.name}.`)
                })}
                className="cursor-pointer text-sm font-semibold underline decoration-ink/30 hover:decoration-ink"
              >
                Add 1 plan
              </button>
            </div>
          )}
        </div>

        <aside className="lg:pt-0">
          <dl className="box bg-paper-deep px-4 text-sm">
            <div className="flex justify-between border-b border-rule py-2.5"><dt className="text-ink-soft">List price</dt><dd className="figure">{money(listTotal)}</dd></div>
            {savings > 0 && (
              <div className="flex justify-between border-b border-rule py-2.5"><dt className="text-ink-soft">Volume discount</dt><dd className="figure">−{money(savings)}</dd></div>
            )}
            <div className="flex justify-between border-b border-rule py-2.5"><dt className="text-ink-soft">Freight</dt><dd>{cart.total >= 25000 ? 'Free over $25,000' : 'Quoted at checkout'}</dd></div>
            <div className="flex items-baseline justify-between py-4"><dt className="font-bold">Total</dt><dd className="figure text-xl font-bold">{money(cart.total)}</dd></div>
          </dl>
          <Link to="/checkout" className="btn-buy mt-4 w-full">Check out</Link>
          <Link to="/quote" className="mt-3 block text-center text-sm text-ink-soft underline decoration-ink/30 hover:text-ink">
            Request a formal quote instead
          </Link>
          {account && (
            <p className="mt-10 border-t border-rule pt-3 text-sm text-ink-soft">
              Questions about this order? <span className="text-ink">{account.assigned_rep}</span> is the rep for {account.company_name}.
            </p>
          )}
        </aside>
      </div>
    </div>
  )
}
