# Stubs Technology Supply: demo B2B store → Confluent Cloud

A mock B2B IT hardware store. Every meaningful shopper action is produced **from the backend** to Kafka on
Confluent Cloud as Avro. Shopper actions go to the store's own clickstream topic; placed orders go only to the
existing `logistics.orders.created` topic. Downstream Flink and agent processing is out of scope here.

```
Browser (React)  ──HTTP──▶  FastAPI backend  ──Avro──▶  Confluent Cloud
                            (cart, session,             store.clickstream.events            (shopper actions)
                             event producer)            logistics.orders.created            (placed orders)
                                                        logistics.shipments.status-changed  (presenter delays)
```

Two Flink statements in `flink/` derive the topics that the Orchestrate agents' triggers listen on:
`store.carts.abandoned` (sign-outs with items in the cart) and `logistics.orders.at-risk` (delayed shipments).

Everything about the store is fictional: company, brands, products, accounts and people.

## Prerequisites

- Python 3.11+ (tested with 3.13)
- Node.js 20.19+ or 22.12+ (tested with 22.18)
- A Confluent Cloud cluster with Schema Registry enabled, plus two API keys: one for the **cluster** and one for
  **Schema Registry**. Without them the site runs in dry-run mode.

## Setup (once)

```bash
cd stubs-store
cp .env.example .env            # then fill in the six values (plus the three optional ones for the Orchestrate triggers)

# backend
cd backend
python -m venv .venv
.venv/Scripts/activate          # Windows (Git Bash). macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# create the three topics (1 partition each) if they don't exist, and register their schemas
python scripts/create_topics.py

# frontend
cd ../frontend
npm install
```

## Run

Two terminals:

```bash
# 1. backend (from backend/, venv active)  ->  http://localhost:8000
uvicorn app.main:app --port 8000

# 2. frontend (from frontend/)             ->  http://localhost:5173
npm run dev
```

- Store: <http://localhost:5173>
- Presenter console (not linked from the site): <http://localhost:5173/presenter>

The backend log line at startup tells you the mode: either `Connected to Kafka; topics present.` or
`DRY RUN (...)`. The presenter page shows the same thing in a banner.

### Dry run

If any of the six settings is empty, or `DRY_RUN=true`, nothing is sent to Kafka. Each event is still serialized
with the real `AvroSerializer` (against an in-memory mock Schema Registry), so schema errors still show up, and it
is printed to the backend console as `[DRY RUN] <topic> key=<session_id> {...}`.

## Verify against Confluent Cloud

1. **Smoke test** (from `backend/`): produces all 8 event types once and waits for delivery reports.

   ```bash
   python scripts/smoke_test.py
   ```

   Expected last line: `OK: all 8 event types delivered to Confluent Cloud.` Exit code 1 and a `FAIL:` line mean
   something was not delivered; the table shows the error for each event.

2. **Messages view**: in Confluent Cloud, open *Environments → your environment → your cluster → Topics →
   `store.clickstream.events` → Messages*. Set the start position to *Latest* or *Jump to time*. Click around the
   store or run a presenter journey, and messages appear within a second or two. Avro values are decoded
   automatically through Schema Registry. The key is the `session_id` as a plain string, so you can filter on the
   key, e.g. `demo-` for presenter journeys or `smoke-` for the smoke test. Placed orders appear on
   `logistics.orders.created`, keyed by the logistics `order_id`.

3. **Schemas**: *Topics → (topic) → Schema* (or *Schema Registry → Subjects*) shows
   `store.clickstream.events-value`, registered on the first send. The logistics subjects already exist and are
   never changed by the store.

The presenter log also shows the delivery status of each event: `delivered` (with partition and offset),
`dry run`, or `error` with the reason.

## Pages and the events they produce

Every navigation produces exactly **one** view event: the most specific type for that page.

| Page | Route | Event on view | Other events |
|---|---|---|---|
| Home / catalog (category filters) | `/`, `/?category=servers` | `page_viewed` (each filter change counts as a view) | |
| Product detail | `/products/:id` | `product_viewed` | `cart_item_added` (Add to cart) |
| Pricing & volume discounts | `/pricing` | `pricing_viewed` | |
| Cart | `/cart` | `page_viewed` | `cart_item_added` / `cart_item_removed` on quantity change or remove |
| Checkout | `/checkout` | `checkout_started` (or `page_viewed` if the cart is empty) | order → `logistics.orders.created` (one record per shipped line) |
| Request a quote | `/quote` | `page_viewed` | `quote_requested` on submit |
| Order confirmation | `/orders/:id` | `page_viewed` | |
| Account menu, any page | | | `signed_out` when you sign out or switch to another account |

Details:
- **Cart quantity edits** emit `cart_item_added` or `cart_item_removed` with `quantity` = the change (e.g. 5 → 4
  gives `cart_item_removed`, quantity 1). `unit_price` is the volume-tier price at the new line quantity.
- **`cart_value`** is always computed on the server, after the action. The cart lives in backend memory, keyed by
  session.
- **Placing an order requires a signed-in account** (the checkout page asks you to pick one), so every logistics
  order has a `customer_id`.
- **Quotes from anonymous visitors** carry the company typed in the form as `company_name`, with
  `account_id = null`.
- **Identity**: the browser stores a random `session_id` (UUID) in localStorage and sends it as the `X-Session-Id`
  header. "Sign in as" attaches one of 5 demo accounts to that session. Nothing goes from the browser to Kafka.
- **Sign-out**: leaving an account (Sign out, or switching to another account) sends `signed_out` for the account
  being left, with `cart_value` and `cart_items` describing the cart still in the session. A completed order empties
  the cart, so `signed_out` with `cart_value > 0` means the buyer left items behind.
- React StrictMode is deliberately off, because it double-fires effects in dev and would duplicate view events.

### Demo accounts

| account_id | Company | Contact | Industry | Tier | Rep |
|---|---|---|---|---|---|
| ACC-10021 | Halvorsen Freight Systems | Priya Raman | Logistics & Transportation | Strategic | Dana Whitlock |
| ACC-10034 | Brightwater Regional Health | Marcus Oyelaran | Healthcare | Strategic | Dana Whitlock |
| ACC-10058 | Copperline Credit Union | Elena Sokolova | Financial Services | Growth | Theo Barrington |
| ACC-10077 | Meridian Ridge School District | Jamal Whitaker | Education | Growth | Theo Barrington |
| ACC-10093 | Pellham Tool & Die | Rosa Delgado | Manufacturing | Standard | Imani Castellanos |

The full records (with contact emails on the reserved `.example` domain) are in `backend/app/catalog.py`.

## Event schemas

Avro schema files are in `backend/app/schemas/`. The clickstream topic is keyed by `session_id` (a plain UTF-8 string).
Subjects use the default TopicNameStrategy (`<topic>-value`). The logistics topics are described in
[Logistics topics and at-risk orders](#logistics-topics-and-at-risk-orders).

**`store.clickstream.events`** (`com.stubstech.store.ClickstreamEvent`), completely flat:

| Field | Avro type | Flink SQL type |
|---|---|---|
| event_id | string (UUID) | STRING |
| event_type | enum: page_viewed, product_viewed, pricing_viewed, cart_item_added, cart_item_removed, checkout_started, quote_requested, signed_out | STRING |
| session_id | string | STRING |
| account_id, company_name, page, product_id, product_name, category | `["null","string"]` | STRING (nullable) |
| quantity | `["null","int"]` | INT (nullable) |
| unit_price | `["null","double"]` | DOUBLE (nullable) |
| cart_value | double | DOUBLE |
| cart_items | `["null","string"]`, set on `signed_out` only, e.g. `2 x Keystone 2U Dual-Socket Server ($20,900 each); …` | STRING (nullable) |
| event_time | long, timestamp-millis | TIMESTAMP_LTZ(3) |

Flink SQL starting point:

```sql
-- carts above $25k, per session
SELECT session_id, company_name, MAX(cart_value) AS peak_cart
FROM `store.clickstream.events`
WHERE event_type = 'cart_item_added'
GROUP BY session_id, company_name
HAVING MAX(cart_value) > 25000;
```

Use `event_time` as the event-time attribute, e.g. `ALTER TABLE ... MODIFY WATERMARK FOR event_time AS event_time - INTERVAL '5' SECOND`.
Without that, Confluent Cloud Flink uses the Kafka record timestamp (`$rowtime`) by default.

## Presenter console (`/presenter`)

- **Live log** of the last 50 events the backend sent: type, account, session, cart value, Kafka delivery status.
  It refreshes every second.
- **Scripted journeys** run on the backend with about 1.5 s between steps. Each run uses its own `demo-xxxxxxxx`
  session, so it never touches your browser's cart:
  - **High-value abandon**: Halvorsen Freight Systems (Strategic) → catalog, views Keystone 2U and Keystone 4U
    servers, pricing twice, adds 2× Keystone 2U ($41,800) + StubsCare Business Support ($3,200) = **$45,000**,
    `checkout_started`, then signs out without ordering (`signed_out`, $45,000 left in the cart). This is the
    test event for the cart reminder agent.
  - **Small purchase**: Pellham Tool & Die (Standard) → views and buys one Tidewire 24-Port switch ($3,150), which writes
    one record to `logistics.orders.created`.
  - **Quote request**: Meridian Ridge School District (Growth) → views the Roambook 16 Pro Fleet Bundle (50 units),
    pricing, then `quote_requested` (quantity 1 bundle = 50 laptops).
  - **Late shipment**: Brightwater Regional Health (Strategic) → orders 2× Vaultline Hybrid ($45,200), which writes
    `logistics.orders.created`. The shipment then goes `PICKED_UP` → `IN_TRANSIT` → `DELAYED` (48h, `WAREHOUSE_BACKLOG`), which creates an at-risk order.
- **Delay latest order** sends `DELAYED` for the most valuable shipment of the most recent store order, with your
  choice of hours late and reason.
- **Reset session** gives your browser a new `session_id`, empties its cart and signs it out.
- **Clear log** empties the on-screen log only.

## Abandoned carts

`flink/store_carts_abandoned.sql` keeps only `signed_out` events from signed-in accounts with `cart_value > 0` and
writes them to `store.carts.abandoned`, keyed by `session_id`. The cart reminder agent's Kafka trigger listens there
(see `../orchestrate/agents/cart_reminder_agent.md`), not on `store.clickstream.events`, which gets a message for every
click.

Create that statement **after** `python scripts/create_topics.py` has run. Besides the topics, it registers the
clickstream schema that has `signed_out` and `cart_items` (the backend registers it again at startup; an unchanged
schema is a no-op). A statement created before the schema exists wouldn't see the `cart_items` column.

## Logistics topics and at-risk orders

Placed orders are written **only** to the existing `logistics.orders.created` topic. Shipment statuses go to the
existing `logistics.shipments.status-changed` topic, and **only the presenter page writes them**: there is no Datagen
connector on that topic, so `logistics.orders.at-risk` fills only when you delay a shipment on the presenter page. This lets the Flink statement in
`flink/logistics_orders_at_risk.sql` build `logistics.orders.at-risk` from real store orders.
The store writes these two topics with the **latest registered schema version** (`use.latest.version`) and
auto-registration off, so it never adds a version to an existing schema. `app/schemas/logistics_*.avsc` are copies of
the original registered versions. On a **fresh cluster**, where those subjects don't exist yet,
`scripts/create_topics.py` creates the topics and registers these copies (the backend repeats that check at startup),
so `flink/logistics_orders_at_risk.sql` can be created right after it. On a cluster that already has them, both steps
leave the existing topics and schemas untouched.

| When | Topic | Record |
|---|---|---|
| Order placed | `logistics.orders.created` | One record per shipped line: `order_id` (int), `customer_id` = account id, `sku` = product id in capitals, `quantity`, `order_value` = line total, `warehouse_id`, `promised_delivery_at` = now + lead time + 2 days transit, `created_at` |
| Late shipment journey | `logistics.shipments.status-changed` | `PICKED_UP`, `IN_TRANSIT`, then `DELAYED` |
| Presenter "Delay latest order", or the end of the Late shipment journey | `logistics.shipments.status-changed` | `DELAYED` with `delay_reason` and an estimate N hours past the promise. This is the row the Flink join turns into an at-risk order |

- Support plans don't ship, so they produce no logistics records.
- Store logistics IDs start at 5,000,000 (orders) and 6,000,000 (shipments), with
  `shipment_id = order_id + 1,000,000`. They are unique across backend restarts (based on the clock).
- Keys are the logistics `order_id` as a string.
- Warehouses: servers and storage ship from WH-COLUMBUS by XPO, switches from WH-RENO by UPS,
  laptops from WH-TAMPA by FedEx, and workstations from WH-DALLAS by UPS.
- `status` and `delay_reason` use the enum labels in the registered schema
  (`DELAYED`, `WEATHER`, `CARRIER_CAPACITY`, `ADDRESS_ISSUE`, `WAREHOUSE_BACKLOG`, …).

`python scripts/smoke_test.py` writes one logistics order and no shipment status. That isn't enough to create an
at-risk row. Add `--with-delay` to also send `DELAYED`, which produces an at-risk row and starts whatever
consumes that topic.

## Project structure

```
stubs-store/
├── .env.example
├── flink/
│   ├── logistics_orders_at_risk.sql    # delayed shipments -> logistics.orders.at-risk
│   └── store_carts_abandoned.sql       # signed_out with cart_value > 0 -> store.carts.abandoned
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py          # FastAPI routes
│   │   ├── config.py        # .env loading, dry-run decision
│   │   ├── catalog.py       # products, volume tiers, demo accounts
│   │   ├── sessions.py      # in-memory sessions + carts
│   │   ├── shop.py          # store actions; each emits one event
│   │   ├── producer.py      # Avro producer, delivery tracking, presenter log
│   │   ├── journeys.py      # scripted presenter journeys
│   │   ├── logistics.py     # store order -> logistics.orders.created / shipments.status-changed
│   │   └── schemas/         # *.avsc
│   └── scripts/
│       ├── create_topics.py
│       └── smoke_test.py
└── frontend/                # React + Vite + Tailwind; /api is proxied to :8000
    └── src/{api.js, store.jsx, components/, pages/}
```

## Troubleshooting

- **Banner says "missing topics"**: run `python scripts/create_topics.py`. The service account behind the cluster
  API key needs permission to create topics, or create them in the UI with 1 partition.
- **Events show `error: serialization: ... 401`**: the Schema Registry key/secret is wrong, or is a cluster key.
  Schema Registry needs its own key.
- **Events stay `pending`**, or the delivery error mentions SASL authentication: check `BOOTSTRAP_SERVERS` and the
  cluster API key.
- **State resets on backend restart**: carts, sessions and orders are in memory by design. Use *Reset session* or
  reload the page.
