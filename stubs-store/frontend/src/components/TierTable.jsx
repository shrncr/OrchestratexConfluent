import { money, pct, range } from '../format'

export default function TierTable({ product, quantity }) {
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="border-b border-ink-soft text-left">
          <th className="label pb-2">Quantity</th>
          <th className="label pb-2">Discount</th>
          <th className="label pb-2 text-right">Price each</th>
        </tr>
      </thead>
      <tbody>
        {product.tiers.map((t) => {
          const active = quantity != null && quantity >= t.min_qty && (t.max_qty == null || quantity <= t.max_qty)
          return (
            <tr key={t.label} className={`border-b border-rule ${active ? 'bg-paper-deep font-semibold' : ''}`}>
              <td className="py-2 pl-2">{range(t.label)}</td>
              <td className="py-2">{t.discount ? `${pct(t.discount)} off` : 'List price'}</td>
              <td className="figure py-2 pr-2 text-right">{money(t.unit_price)}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
