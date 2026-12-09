import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { useStore, usePageView } from '../store'
import { Loading, PageTitle } from '../components/Layout'
import { money, sku } from '../format'

const TIMELINES = ['Within 30 days', '1–3 months', '3–6 months', 'Next fiscal year', 'Just researching']

export default function Quote() {
  const { ready, catalog, productsById, account, notify } = useStore()
  const [params] = useSearchParams()
  const [form, setForm] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState(null)
  usePageView()

  useEffect(() => {
    if (!ready) return
    setForm((f) => ({
      product_id: f?.product_id ?? (productsById[params.get('product')] ? params.get('product') : catalog.products[0].id),
      quantity: f?.quantity ?? (Number(params.get('qty')) || 1),
      company_name: account?.company_name ?? f?.company_name ?? '',
      contact_name: account?.contact_name ?? f?.contact_name ?? '',
      contact_email: account?.contact_email ?? f?.contact_email ?? '',
      timeline: f?.timeline ?? TIMELINES[1],
      notes: f?.notes ?? '',
    }))
  }, [ready, account]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!ready || !form) return <Loading />

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))
  const product = productsById[form.product_id]
  const qty = Math.max(1, Number(form.quantity) || 1)

  const submit = async (e) => {
    e.preventDefault()
    setSubmitting(true)
    try {
      const res = await api('/quotes', { method: 'POST', body: { ...form, quantity: qty } })
      setResult({ ...res, product, quantity: qty })
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setSubmitting(false)
    }
  }

  if (result) {
    return (
      <div className="page pt-12">
        <h1 className="text-2xl">Quote request received</h1>
        <p className="mt-2 text-lg">Reference number <span className="font-mono">{result.quote_ref}</span></p>
        <p className="mt-6 max-w-xl text-lg">
          {result.quantity} × {result.product.name}.{' '}
          {account ? `${account.assigned_rep}, the rep for ${account.company_name},` : 'Someone on the sales desk'} will send a
          priced quote within one business day.
        </p>
        <div className="mt-8 flex gap-6 text-base">
          <Link to="/" className="link font-semibold">Back to the catalog</Link>
          <button onClick={() => setResult(null)} className="link cursor-pointer">Request another quote</button>
        </div>
      </div>
    )
  }

  return (
    <div className="page pt-12">
      <PageTitle title="Request a quote">
        For contract pricing, quantities above the top volume tier, or delivery to several sites. A rep replies within one
        business day with a priced quote you can turn into a PO.
      </PageTitle>

      <div className="grid gap-x-16 gap-y-12 lg:grid-cols-[1fr_300px]">
        <form onSubmit={submit} className="grid gap-x-6 gap-y-5 border-t border-ink pt-6 sm:grid-cols-6">
          <div className="sm:col-span-4">
            <label htmlFor="product">Product</label>
            <select id="product" value={form.product_id} onChange={set('product_id')}>
              {catalog.categories.map((c) => (
                <optgroup key={c.id} label={c.id}>
                  {catalog.products.filter((p) => p.category === c.id).map((p) => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="q">Quantity{product?.category === 'Laptop Fleet Bundles' ? ' (bundles)' : ''}</label>
            <input id="q" type="number" min="1" required className="figure" value={form.quantity} onChange={set('quantity')} />
          </div>
          <div className="sm:col-span-4">
            <label htmlFor="co">Company</label>
            <input id="co" required value={form.company_name} onChange={set('company_name')} />
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="tl">Buying timeline</label>
            <select id="tl" value={form.timeline} onChange={set('timeline')}>
              {TIMELINES.map((t) => <option key={t}>{t}</option>)}
            </select>
          </div>
          <div className="sm:col-span-3">
            <label htmlFor="cn">Your name</label>
            <input id="cn" required value={form.contact_name} onChange={set('contact_name')} />
          </div>
          <div className="sm:col-span-3">
            <label htmlFor="ce">Work email</label>
            <input id="ce" type="email" required value={form.contact_email} onChange={set('contact_email')} />
          </div>
          <div className="sm:col-span-6">
            <label htmlFor="nt">Notes</label>
            <textarea id="nt" rows={4} placeholder="Configuration changes, delivery sites, budget dates" value={form.notes} onChange={set('notes')} />
          </div>
          <div className="sm:col-span-6">
            <button type="submit" disabled={submitting} className="btn-plain w-full sm:w-auto sm:min-w-[240px]">
              {submitting ? 'Sending…' : 'Send quote request'}
            </button>
          </div>
        </form>

        {product && (
          <aside className="box bg-paper-deep p-4 text-sm lg:self-start">
            <div className="font-mono text-sm text-ink-soft">{sku(product.id)}</div>
            <div className="mt-1 font-bold">{product.name}</div>
            <dl className="mt-4">
              <div className="flex justify-between border-b border-rule py-2"><dt className="text-ink-soft">List, each</dt><dd className="figure">{money(product.price)}</dd></div>
              <div className="flex justify-between border-b border-rule py-2"><dt className="text-ink-soft">Top published tier</dt><dd className="figure">{money(product.tiers[product.tiers.length - 1].unit_price)}</dd></div>
              <div className="flex justify-between py-2"><dt className="text-ink-soft">{qty} at list</dt><dd className="figure">{money(product.price * qty)}</dd></div>
            </dl>
            <p className="mt-3 text-sm text-ink-soft">Strategic accounts and large orders are usually quoted below the top tier.</p>
          </aside>
        )}
      </div>
    </div>
  )
}
