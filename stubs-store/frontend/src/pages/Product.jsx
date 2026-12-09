import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { track } from '../api'
import { useStore, useViewEvent } from '../store'
import { Loading } from '../components/Layout'
import ProductArt from '../components/ProductArt'
import TierTable from '../components/TierTable'
import { money, sku } from '../format'
import NotFound from './NotFound'

function unitPriceFor(product, qty) {
  let price = product.price
  for (const t of product.tiers) if (qty >= t.min_qty) price = t.unit_price
  return price
}

const INCLUDED = {
  'Support & Warranty': ['Starts the day the order is placed', 'Renews on the same date as your other StubsCare plans'],
  default: ['Assembled and burn-in tested for 24 hours', 'Asset tags applied before shipping', 'Free freight on orders over $25,000', 'Net 30 for approved accounts'],
}

export default function Product() {
  const { id } = useParams()
  const { catalog, productsById, ready, addToCart, notify } = useStore()
  const product = productsById[id]
  const [qty, setQty] = useState(1)
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  const { pathname } = useLocation()

  useViewEvent((page) => {
    if (product) track('product_viewed', page, product.id)
    else track('page_viewed', page)
  }, ready)

  if (!ready) return <Loading />
  if (!product) return <NotFound trackView={false} />

  const category = catalog.categories.find((c) => c.id === product.category)
  const quantity = Math.max(1, Math.floor(Number(qty)) || 1)
  const unit = unitPriceFor(product, quantity)

  const add = async () => {
    setBusy(true)
    try {
      await addToCart(product.id, quantity, pathname)
      notify(`Added ${quantity} × ${product.name} to the cart.`)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page pt-8">
      <nav className="text-sm text-ink-soft">
        <Link to="/" className="link">Catalog</Link>
        <span className="mx-2">/</span>
        <Link to={`/?category=${category.slug}`} className="link">{category.id}</Link>
        <span className="mx-2">/</span>
        <span>{product.name}</span>
      </nav>

      <h1 className="mt-4 max-w-4xl text-2xl">{product.name}</h1>
      <p className="mt-2 max-w-2xl text-lg text-ink-soft">{product.summary}</p>

      <div className="mt-10 grid gap-x-16 gap-y-12 lg:grid-cols-[1fr_380px]">
        {/* Spec sheet */}
        <div className="order-2 lg:order-1">
          <ProductArt category={product.category} fig={sku(product.id)} className="max-w-md" />

          <h2 className="mt-12 border-b border-ink-soft pb-2 text-lg">Specifications</h2>
          <dl className="text-base">
            {Object.entries(product.specs).map(([k, v]) => (
              <div key={k} className="leader border-b border-rule py-2.5">
                <dt className="text-ink-soft">{k}</dt>
                <span className="dots" aria-hidden="true" />
                <dd className="text-right">{v}</dd>
              </div>
            ))}
            <div className="leader py-2.5">
              <dt className="text-ink-soft">Part number</dt>
              <span className="dots" aria-hidden="true" />
              <dd className="font-mono text-sm">{sku(product.id)}</dd>
            </div>
          </dl>
        </div>

        {/* Buy column */}
        <aside className="order-1 lg:sticky lg:top-6 lg:order-2 lg:self-start">
          <div className="border-t-2 border-ink pt-4">
            <div className="label">{product.per_year ? 'Per plan, per year' : 'Per unit'}{unit < product.price ? ` at ${quantity}` : ''}</div>
            <div className="mt-1 flex items-baseline gap-3">
              <span className="figure text-2xl font-bold leading-none">{money(unit)}</span>
              {unit < product.price && <span className="figure text-base text-ink-soft line-through">{money(product.price)}</span>}
            </div>
            <div className="mt-2 text-sm text-ink-soft">{product.lead_time}</div>
          </div>

          <div className="mt-8 grid grid-cols-[110px_1fr] items-end gap-4">
            <div>
              <label htmlFor="qty">Quantity</label>
              <input id="qty" type="number" min="1" value={qty} onChange={(e) => setQty(e.target.value)} className="figure" />
            </div>
            <div className="pb-2.5 text-right">
              <div className="label">Line total</div>
              <div className="figure text-lg font-semibold">{money(unit * quantity)}</div>
            </div>
          </div>

          <button onClick={add} disabled={busy} className="btn-buy mt-5 w-full">
            {busy ? 'Adding…' : 'Add to cart'}
          </button>
          <button onClick={() => navigate(`/quote?product=${product.id}&qty=${quantity}`)} className="btn-plain mt-2 w-full">
            Request a quote for {quantity}
          </button>

          <div className="mt-10">
            <div className="mb-2 flex items-baseline justify-between">
              <h2 className="text-lg">Volume pricing</h2>
              <Link to="/pricing" className="link text-sm">How volume pricing works</Link>
            </div>
            <TierTable product={product} quantity={quantity} />
          </div>

          <ul className="mt-8 list-disc space-y-1 pl-5 text-sm text-ink-soft">
            {(INCLUDED[product.category] ?? INCLUDED.default).map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </aside>
      </div>
    </div>
  )
}
