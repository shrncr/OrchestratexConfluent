import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { usePageView } from '../store'
import { Loading, PageTitle } from '../components/Layout'
import { money, sku } from '../format'

// Styled as a printed order acknowledgement: a document, not a celebration screen.
export default function OrderConfirmation() {
  const { orderId } = useParams()
  const [order, setOrder] = useState(null)
  const [error, setError] = useState(null)
  usePageView()

  useEffect(() => {
    api(`/orders/${orderId}`).then(setOrder).catch((e) => setError(e.message))
  }, [orderId])

  if (error) {
    return (
      <div className="page pt-12">
        <PageTitle title="Order not found">
          Orders are kept in memory and cleared when the backend restarts. <Link to="/" className="link text-ink">Back to the catalog</Link>.
        </PageTitle>
      </div>
    )
  }
  if (!order) return <Loading />

  const d = order.details ?? {}
  const placed = new Date(order.event_time)
  const facts = [
    ['Account', `${order.company_name} (${order.account_id})`],
    ['Placed', placed.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })],
    ['PO number', d.po_number || 'none'],
    ['Terms', d.payment_terms || 'Net 30 on account'],
    ['Ship to', d.ship_to_address ? `${d.ship_to_name}, ${d.ship_to_address}` : null],
    ['Method', d.shipping_method],
    ['Account rep', order.account.assigned_rep],
  ].filter(([, v]) => v)

  return (
    <div className="page pt-12">
      <div className="max-w-4xl">
        <h1 className="text-2xl">Thank you. Your order has been placed.</h1>
        <p className="mt-2 border-b border-ink-soft pb-4 text-lg">
          Order number <span className="font-mono">{order.order_id}</span>. A confirmation was sent to {order.account.contact_email}.
        </p>

        <dl className="mt-2 grid gap-x-12 sm:grid-cols-2">
          {facts.map(([k, v]) => (
            <div key={k} className="grid grid-cols-[110px_1fr] gap-3 border-b border-rule py-2.5 text-sm">
              <dt className="text-ink-soft">{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>

        <table className="mt-12 w-full text-sm">
          <thead>
            <tr className="border-b border-ink text-left">
              <th className="label pb-2">Part no.</th>
              <th className="label pb-2">Item</th>
              <th className="label pb-2 text-right">Qty</th>
              <th className="label hidden pb-2 text-right font-normal sm:table-cell">Each</th>
              <th className="label pb-2 text-right">Amount</th>
            </tr>
          </thead>
          <tbody>
            {order.lines.map((l) => (
              <tr key={l.product_id} className="border-b border-rule">
                <td className="py-3 pr-4 font-mono text-sm text-ink-soft">{sku(l.product_id)}</td>
                <td className="py-3 pr-4">{l.product_name}</td>
                <td className="figure py-3 text-right">{l.quantity}</td>
                <td className="figure hidden py-3 text-right sm:table-cell">{money(l.unit_price)}</td>
                <td className="figure py-3 text-right">{money(l.line_total)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <td colSpan={5} className="pt-4 text-right">
                <span className="mr-6 font-bold">Order total</span>
                <span className="figure text-xl font-bold">{money(order.order_total)}</span>
              </td>
            </tr>
          </tfoot>
        </table>

        <div className="mt-12 flex gap-6 text-base">
          <Link to="/" className="link font-semibold">Back to the catalog</Link>
          <Link to="/quote" className="link">Request a quote</Link>
        </div>
      </div>
    </div>
  )
}
