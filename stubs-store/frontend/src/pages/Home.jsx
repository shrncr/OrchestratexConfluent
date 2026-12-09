import { Link, useSearchParams } from 'react-router-dom'
import { useStore, usePageView } from '../store'
import { Loading } from '../components/Layout'
import ProductArt from '../components/ProductArt'
import { money, sku } from '../format'

function ProductRow({ product }) {
  const top = product.tiers[product.tiers.length - 1]
  return (
    <Link
      to={`/products/${product.id}`}
      className="group grid grid-cols-[1fr_auto] gap-x-6 gap-y-1 border-b border-rule py-5 hover:bg-paper-deep sm:grid-cols-[96px_1fr_150px_130px] sm:px-2"
    >
      <span className="hidden pt-0.5 font-mono text-sm text-ink-soft sm:block">{sku(product.id)}</span>
      <span>
        <span className="block text-lg font-bold group-hover:underline">
          {product.name}
        </span>
        <span className="mt-1 block max-w-xl text-sm text-ink-soft">{product.summary}</span>
      </span>
      <span className="hidden pt-1 text-sm text-ink-soft sm:block">{product.lead_time}</span>
      <span className="row-span-2 text-right sm:row-span-1">
        <span className="figure block text-lg">
          {money(product.price)}
          {product.per_year && <span className="text-ink-soft">/yr</span>}
        </span>
        {top.discount > 0 && (
          <span className="figure block text-sm text-ink-soft">
            {money(top.unit_price)} each at {top.min_qty}+
          </span>
        )}
      </span>
    </Link>
  )
}

export default function Home() {
  const { catalog, ready } = useStore()
  const [params, setParams] = useSearchParams()
  usePageView()
  if (!ready) return <Loading />

  const slug = params.get('category')
  const active = catalog.categories.find((c) => c.slug === slug)
  const shown = active ? [active] : catalog.categories
  const countOf = (c) => catalog.products.filter((p) => p.category === c.id).length

  return (
    <div className="page">
      <section className="grid gap-x-16 gap-y-6 pb-10 pt-12 lg:grid-cols-[1fr_360px]">
        <div>
          <h1 className="text-3xl">Hardware catalog</h1>
          <p className="mt-3 max-w-xl text-lg text-ink-soft">
            {catalog.products.length} products in {catalog.categories.length} categories. Prices are per unit in US dollars;
            volume discounts are applied in the cart.
          </p>
        </div>
        <div className="box self-end bg-paper-deep p-4 text-sm">
          <p>
            Servers and storage arrays are burn-in tested for 24 hours before they ship. Laptop bundles arrive with your
            image and asset tags applied.
          </p>
          <p className="mt-2">
            Buying above the top tier? <Link to="/quote" className="link font-semibold">Request a quote</Link>.
          </p>
        </div>
      </section>

      <div className="grid gap-x-12 border-t border-rule lg:grid-cols-[210px_1fr]">
        {/* Category filter. Each change is a navigation, so it sends page_viewed. */}
        <nav className="border-b border-rule py-5 lg:sticky lg:top-0 lg:self-start lg:border-b-0 lg:py-8" aria-label="Categories">
          <h2 className="label mb-2">Categories</h2>
          <ul className="flex flex-wrap gap-x-5 gap-y-1.5 lg:block lg:space-y-1.5">
            <li>
              <button onClick={() => setParams({})} className={`cursor-pointer text-left ${!active ? 'font-semibold' : 'text-ink-soft hover:text-ink hover:underline'}`}>
                All products ({catalog.products.length})
              </button>
            </li>
            {catalog.categories.map((c) => (
              <li key={c.slug}>
                <button
                  onClick={() => setParams({ category: c.slug })}
                  className={`cursor-pointer text-left ${active?.slug === c.slug ? 'font-semibold' : 'text-ink-soft hover:text-ink hover:underline'}`}
                >
                  {c.id} ({countOf(c)})
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <div className="pb-4">
          {shown.map((c) => {
            const products = catalog.products.filter((p) => p.category === c.id)
            return (
              <section key={c.slug} className="pt-10 first:pt-8">
                <header className="grid grid-cols-[1fr_auto] items-end gap-6 border-b border-ink-soft pb-3">
                  <div>
                    <h2 className="text-xl">{c.id}</h2>
                    <p className="mt-1 max-w-lg text-sm text-ink-soft">{c.blurb}</p>
                  </div>
                  <ProductArt category={c.id} className="hidden w-32 sm:block" />
                </header>
                {products.map((p) => (
                  <ProductRow key={p.id} product={p} />
                ))}
              </section>
            )
          })}
        </div>
      </div>
    </div>
  )
}
