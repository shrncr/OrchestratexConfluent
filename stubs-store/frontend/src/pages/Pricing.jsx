import { Link } from 'react-router-dom'
import { track } from '../api'
import { useStore, useViewEvent } from '../store'
import { Loading, PageTitle } from '../components/Layout'
import { money, pct, range, sku } from '../format'

const GROUPS = [
  { key: 'hardware', title: 'Hardware', unit: 'units', note: 'Servers, storage, switches and workstations, priced per unit.' },
  { key: 'fleet', title: 'Laptop fleet bundles', unit: 'bundles', note: 'Priced per bundle of 25 or 50 laptops.' },
  { key: 'services', title: 'Support plans', unit: 'plans', note: 'Priced per plan, per year.' },
]

const PROGRAMS = [
  { tier: 'Standard', perks: 'Published volume pricing and Net 30 terms once your credit application is approved.' },
  { tier: 'Growth', perks: 'A named account rep who reviews your pricing every quarter.' },
  { tier: 'Strategic', perks: 'Contract pricing below the published tiers and first allocation when parts are short.' },
]

export default function Pricing() {
  const { catalog, ready } = useStore()
  useViewEvent((page) => track('pricing_viewed', page))
  if (!ready) return <Loading />

  const groupOf = Object.fromEntries(catalog.categories.map((c) => [c.id, c.tier_group]))

  return (
    <div className="page pt-12">
      <PageTitle title="Volume pricing">
        Discounts are set by the quantity on each cart line and apply automatically. There are no codes and no minimum order.
      </PageTitle>

      <dl className="box max-w-3xl px-5">
        {GROUPS.map((g) => (
          <div key={g.key} className="grid gap-x-8 gap-y-1 border-b border-rule py-3 last:border-b-0 sm:grid-cols-[200px_1fr]">
            <dt className="font-bold">{g.title}</dt>
            <dd className="figure">
              {catalog.tiers[g.key]
                .map((t) => `${range(t.label)}: ${t.discount ? `${pct(t.discount)} off` : 'list price'}`)
                .join('; ')}
            </dd>
          </div>
        ))}
      </dl>

      <h2 className="mt-16 text-xl">Price list</h2>
      <p className="mt-1 text-sm text-ink-soft">USD, before tax. Each column is the per-unit price at that quantity.</p>

      <div className="mt-6 space-y-14">
        {GROUPS.map((g) => {
          const tiers = catalog.tiers[g.key]
          const products = catalog.products.filter((p) => groupOf[p.category] === g.key)
          return (
            <section key={g.key}>
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-ink-soft pb-2">
                <h3 className="text-lg">{g.title}</h3>
                <span className="text-sm text-ink-soft">{g.note}</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-sm">
                  <thead>
                    <tr className="border-b border-rule text-left">
                      <th className="label py-2 pr-4">Part no.</th>
                      <th className="label py-2 pr-4">Product</th>
                      {tiers.map((t) => (
                        <th key={t.label} className="label py-2 pl-4 text-right">
                          {range(t.label)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {products.map((p) => (
                      <tr key={p.id} className="border-b border-rule hover:bg-paper-deep">
                        <td className="py-2.5 pr-4 font-mono text-sm text-ink-soft">{sku(p.id)}</td>
                        <td className="py-2.5 pr-4">
                          <Link to={`/products/${p.id}`} className="hover:underline">{p.name}</Link>
                        </td>
                        {p.tiers.map((t, i) => (
                          <td key={t.label} className={`figure py-2.5 pl-4 text-right ${i === 0 ? '' : 'text-ink-soft'}`}>
                            {money(t.unit_price)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )
        })}
      </div>

      <div className="mt-20 grid gap-x-16 gap-y-8 lg:grid-cols-[3fr_2fr]">
        <section>
          <h2 className="text-xl">Account programs</h2>
          <dl className="mt-4 border-t border-ink-soft">
            {PROGRAMS.map((p) => (
              <div key={p.tier} className="grid gap-x-6 gap-y-1 border-b border-rule py-4 sm:grid-cols-[130px_1fr]">
                <dt className="font-bold">{p.tier}</dt>
                <dd>{p.perks}</dd>
              </div>
            ))}
          </dl>
        </section>
        <p className="box self-start bg-paper-deep p-5">
          Buying more than the top tier covers, or shipping to several sites?{' '}
          <Link to="/quote" className="link font-semibold">Request a quote</Link> and your rep will price it.
        </p>
      </div>
    </div>
  )
}
