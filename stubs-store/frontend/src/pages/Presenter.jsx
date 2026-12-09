import { useCallback, useEffect, useState } from 'react'
import { api, getSessionId } from '../api'
import { useStore } from '../store'
import { money, timeOf } from '../format'

// Same type system as the store, inverted: paper on ink. The accent marks only the
// buying-signal events that the downstream Flink jobs care about.
const SIGNALS = new Set(['cart_item_added', 'checkout_started', 'quote_requested', 'logistics_order_created', 'shipment_delayed', 'signed_out'])

const STATUS = {
  delivered: { text: 'delivered', cls: 'text-paper' },
  dry_run: { text: 'dry run', cls: 'text-paper/60' },
  pending: { text: 'pending', cls: 'text-paper/40' },
  error: { text: 'error', cls: 'text-signal' },
}

const JOURNEY_NOTES = {
  high_value_abandon: 'Halvorsen Freight (Strategic). Two servers, pricing twice, $45,000 cart, checkout, then signs out without ordering.',
  small_purchase: 'Pellham Tool & Die (Standard). Buys one $3,150 switch.',
  quote_request: 'Meridian Ridge School District (Growth). Quote for 50 laptops.',
  late_shipment: 'Brightwater Regional Health (Strategic). Orders 2 storage arrays; the shipment is delayed 48 hours past the promised date.',
}

function StatusLine({ status, offline }) {
  if (offline) return <p className="text-signal">Backend not reachable on port 8000.</p>
  if (!status) return <p className="text-paper/50">Checking connection…</p>
  if (status.dry_run) {
    return (
      <p>
        <span className="font-semibold text-signal">Dry run:</span> events are checked against the Avro schemas and printed in the backend console, not sent to Kafka.
        {status.missing_config.length > 0 && <span className="text-paper/50"> Missing: {status.missing_config.join(', ')}.</span>}
      </p>
    )
  }
  const c = status.connection
  const ok = c.state === 'connected' && !c.missing_topics.length
  return (
    <p>
      <span className={`font-semibold ${ok ? '' : 'text-signal'}`}>Confluent Cloud ({status.bootstrap_servers}):</span> {c.state}.
      {c.detail && <span className="text-paper/50"> {c.detail}.</span>}
      {c.missing_topics.length > 0 && <span className="text-signal"> Missing topics: {c.missing_topics.join(', ')}. Run scripts/create_topics.py.</span>}
    </p>
  )
}

export default function Presenter() {
  const { resetSession, session, notify, toast } = useStore()
  const [status, setStatus] = useState(null)
  const [events, setEvents] = useState([])
  const [runs, setRuns] = useState([])
  const [offline, setOffline] = useState(false)
  const [delay, setDelay] = useState({ hours: 48, reason: 'CARRIER_CAPACITY' })

  const poll = useCallback(async () => {
    try {
      const data = await api('/presenter/events')
      setEvents(data.events)
      setRuns(data.runs)
      setOffline(false)
    } catch {
      setOffline(true)
    }
  }, [])

  useEffect(() => {
    document.title = 'Presenter - Stubs Technology Supply'
    const loadStatus = () => api('/presenter/status').then(setStatus).catch(() => {})
    loadStatus()
    poll()
    const a = setInterval(poll, 1000)
    const b = setInterval(loadStatus, 5000)
    return () => {
      clearInterval(a)
      clearInterval(b)
      document.title = 'Stubs Technology Supply'
    }
  }, [poll])

  const start = async (id) => {
    await api(`/presenter/journeys/${id}`, { method: 'POST' })
    poll()
  }
  const reset = async () => {
    await resetSession()
    notify('Session reset. New session id, empty cart, signed out.')
  }
  const delayLatest = async () => {
    try {
      const r = await api('/presenter/shipments/delay-latest', { method: 'POST', body: { hours: Number(delay.hours), reason: delay.reason } })
      notify(`Shipment ${r.shipment_id} (${r.sku}, ${r.company_name}) marked DELAYED, ${delay.hours}h late.`)
    } catch (e) {
      if (e.status === 404) notify('The backend is running older code without this endpoint. Restart it (uvicorn app.main:app --port 8000).', 'error')
      else if (e.status >= 500) notify('Backend not reachable on port 8000. Start it from stubs-store/backend: uvicorn app.main:app --port 8000', 'error')
      else notify(e.message, 'error')
    }
    poll()
  }

  const clear = async () => {
    await api('/presenter/events/clear', { method: 'POST' })
    poll()
  }

  const running = new Set(runs.filter((r) => r.state === 'running').map((r) => r.journey))
  const counts = events.reduce((acc, e) => ({ ...acc, [e.status]: (acc[e.status] ?? 0) + 1 }), {})
  const countText = ['delivered', 'dry_run', 'pending'].filter((k) => counts[k]).map((k) => `${counts[k]} ${STATUS[k].text}`).join(', ')

  return (
    <div className="min-h-screen bg-ink text-paper [color-scheme:dark]">
      <div className="mx-auto max-w-[1400px] px-5 py-8 sm:px-8">
        <header className="flex flex-wrap items-end justify-between gap-6 border-b border-paper/30 pb-4">
          <div>
            <div className="text-sm text-paper/50">Not linked from the store</div>
            <h1 className="mt-1 text-2xl leading-none">Presenter</h1>
          </div>
          <div className="text-right font-mono text-sm text-paper/60">
            <div>Your session {(session?.session_id ?? getSessionId()).slice(0, 8)}</div>
            <div>{session?.account ? session.account.company_name : 'Not signed in'}, cart {money(session?.cart.total ?? 0)}</div>
          </div>
        </header>

        <div className="border-b border-paper/15 py-3 text-sm">
          <StatusLine status={status} offline={offline} />
        </div>

        <div className="mt-8 grid gap-x-14 gap-y-10 lg:grid-cols-[340px_1fr]">
          <section>
            <h2 className="text-sm font-semibold text-paper/60">Scripted journeys</h2>
            <ol className="mt-3 border-t border-paper/30">
              {(status?.journeys ?? []).map((j, i) => {
                const last = runs.find((r) => r.journey === j.id)
                const isRunning = running.has(j.id)
                return (
                  <li key={j.id} className="border-b border-paper/15">
                    <button onClick={() => start(j.id)} disabled={isRunning} className="group w-full cursor-pointer py-4 text-left disabled:cursor-wait">
                      <div className="flex items-baseline justify-between gap-3">
                        <span className="text-lg font-semibold">
                          <span className="mr-2 font-mono text-sm font-normal text-paper/50">{i + 1}</span>
                          {j.label}
                        </span>
                        <span className="text-sm text-paper/60 group-hover:text-paper group-hover:underline">
                          {isRunning ? `${last.step}/${last.total}` : 'Run'}
                        </span>
                      </div>
                      <p className="mt-1 text-sm leading-snug text-paper/60">{JOURNEY_NOTES[j.id]}</p>
                      {last && (
                        <div className="mt-2 text-sm text-paper/50">
                          {isRunning ? last.current : last.state === 'error' ? <span className="text-signal">failed: {last.error}</span> : `Last run ${last.state} (${last.session_id})`}
                        </div>
                      )}
                      {isRunning && (
                        <div className="mt-2 h-px bg-paper/20">
                          <div className="h-px bg-paper transition-[width] duration-500" style={{ width: `${(last.step / last.total) * 100}%` }} />
                        </div>
                      )}
                    </button>
                  </li>
                )
              })}
            </ol>
            <div className="mt-6 flex gap-3">
              <button onClick={reset} className="flex-1 cursor-pointer bg-paper px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper-deep">
                Reset session
              </button>
              <button onClick={clear} className="cursor-pointer border border-paper/40 px-4 py-2.5 text-sm hover:border-paper">
                Clear log
              </button>
            </div>
            <p className="mt-3 text-sm text-paper/50">Reset gives this browser a new session id, empties its cart and signs it out. Journeys use their own sessions.</p>
            <div className="mt-8 border-t border-paper/30 pt-4">
              <h2 className="text-sm font-semibold text-paper/60">Delay a shipment</h2>
              <p className="mt-1 text-sm text-paper/50">
                Marks the latest store order's shipment as DELAYED. Your Flink statement then writes it to logistics.orders.at-risk.
              </p>
              <div className="mt-3 flex gap-2">
                <input
                  type="number" min="1" value={delay.hours} aria-label="Hours late"
                  onChange={(e) => setDelay((d) => ({ ...d, hours: e.target.value }))}
                  className="!w-20 !border-paper/40 !bg-ink !text-paper"
                />
                <select
                  value={delay.reason} aria-label="Delay reason"
                  onChange={(e) => setDelay((d) => ({ ...d, reason: e.target.value }))}
                  className="!border-paper/40 !bg-ink !text-paper"
                >
                  {(status?.delay_reasons ?? ['CARRIER_CAPACITY']).map((r) => <option key={r}>{r}</option>)}
                </select>
              </div>
              <button onClick={delayLatest} className="mt-2 w-full cursor-pointer border border-paper/40 px-4 py-2.5 text-sm hover:border-paper">
                Delay latest order ({delay.hours}h)
              </button>
            </div>
          </section>

          <section>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-sm font-semibold text-paper/60">Last {events.length} of 50 events</h2>
              <span className="text-sm text-paper/50">
                {countText || 'nothing sent yet'}{counts.error > 0 && <span className="text-signal">, {counts.error} failed</span>}
                <span className="ml-4 text-signal">Buying signals in orange</span>
              </span>
            </div>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[720px] text-sm">
                <thead>
                  <tr className="border-y border-paper/30 text-left text-sm font-semibold text-paper/60">
                    <th className="py-2 pr-4 font-normal">Time</th>
                    <th className="py-2 pr-4 font-normal">Event</th>
                    <th className="py-2 pr-4 font-normal">Account</th>
                    <th className="py-2 pr-4 text-right font-normal">Cart value</th>
                    <th className="py-2 font-normal">Kafka</th>
                  </tr>
                </thead>
                <tbody>
                  {events.length === 0 && (
                    <tr>
                      <td colSpan={5} className="py-10 text-paper/50">No events yet. Click around the store in another tab, or run a journey.</td>
                    </tr>
                  )}
                  {events.map((e) => {
                    const signal = SIGNALS.has(e.event_type)
                    const st = STATUS[e.status] ?? STATUS.pending
                    return (
                      <tr key={e.seq} className="border-b border-paper/10 align-top">
                        <td className="py-2 pr-4 font-mono text-paper/50">{timeOf(e.event_time)}</td>
                        <td className="py-2 pr-4">
                          <div className={`font-mono ${signal ? 'font-semibold text-signal' : 'text-paper'}`}>
                            {e.event_type}
                          </div>
                          <div className="max-w-[300px] truncate text-paper/50">
                            {e.product_name ? `${e.quantity ? `${e.quantity} × ` : ''}${e.product_name}` : e.page}
                          </div>
                        </td>
                        <td className="py-2 pr-4">
                          <div className={e.company_name ? '' : 'text-paper/50'}>{e.company_name ?? 'anonymous'}</div>
                          <div className="font-mono text-sm text-paper/40">{e.session_id.slice(0, 13)}</div>
                        </td>
                        <td className="figure py-2 pr-4 text-right text-sm">{money(e.cart_value)}</td>
                        <td className={`py-2 font-mono text-sm ${st.cls}`}>
                          {st.text}
                          <div className="max-w-[200px] truncate text-sm text-paper/40" title={e.detail}>{e.detail}</div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>
      {toast && (
        <div className="fixed bottom-0 left-0 right-0 bg-paper px-8 py-3 text-sm text-ink" role="status">{toast.message}</div>
      )}
    </div>
  )
}
