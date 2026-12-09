const usd0 = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })
const usd2 = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2 })

export const money = (n) => (Number.isInteger(n) ? usd0 : usd2).format(n ?? 0)

export const pct = (d) => `${Math.round(d * 100)}%`

export const timeOf = (ms) =>
  new Date(ms).toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' })

export const sku = (id) => id.toUpperCase()

/** '1-4 units' -> '1–4 units' (typographic en dash for ranges) */
export const range = (s) => s.replace(/(\d)-(\d)/g, '$1–$2')
