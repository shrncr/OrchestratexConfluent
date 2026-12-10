# Event-driven AI agents with Confluent and watsonx Orchestrate

A hands-on lab. A demo web store sends every click and every order to Kafka on **Confluent Cloud**. **Flink SQL**
turns those raw events into the ones the business cares about (abandoned carts, late orders). Three
**watsonx Orchestrate** agents, started by Kafka triggers, react to them: they send emails, alert sales reps and
escalate problems to a person.

The store is **Stubs Technology Supply**, a made-up shop that sells IT hardware to businesses. Its company, brands,
products, accounts and people are all fictional.

![Architecture: web store → Confluent Cloud (topics, Flink) → Orchestrate agents → Gmail and Slack](demo-architecture.png)

## Start here

| If you want to | Read |
|---|---|
| Do the full lab, step by step (up to 3 hours) | [lab-guide.md](lab-guide.md) |
| Run and understand the store, its events and schemas | [stubs-store/README.md](stubs-store/README.md) |
| Import, configure and test the agents | [orchestrate/README.md](orchestrate/README.md) |
| Record a demo video (obviously you need all the assets up and running) (about 9 minutes) | [demo-script.md](demo-script.md) |

## What's in the repo

```
.
├── lab-guide.md               # the lab, Parts 1–8, cleanup and troubleshooting
├── demo-script.md             # scene-by-scene script for a demo recording
├── demo-architecture.drawio   # architecture diagram (source)
├── demo-architecture.png      # architecture diagram (export)
├── stubs-store/               # the demo store
│   ├── .env.example           # Confluent settings template; copy to .env
│   ├── backend/               # FastAPI + Avro producer (confluent-kafka), scripts/create_topics.py, scripts/smoke_test.py
│   ├── frontend/              # React + Vite + Tailwind; /api is proxied to :8000
│   └── flink/                 # store_carts_abandoned.sql, logistics_orders_at_risk.sql
└── orchestrate/               # watsonx Orchestrate assets
    ├── agents/                # three agents: .yaml, .md walkthrough, .sample_event.json
    ├── tools/                 # Python tools: store lookups, late-order rules, Gmail, Slack
    ├── tests/                 # pytest tests and late-order agent cases TC1–TC8
    ├── import.sh / import.ps1 # import everything (macOS+Linux / Windows)
    ├── set_credentials.sh / set_credentials.ps1   # change Slack credentials without re-importing
    └── import_assets.py       # shared logic the four scripts call
```

## How it fits together

The store's backend writes three topics. Two Flink statements build two more. Each agent has a Kafka trigger on
one of the derived or order topics.

| Topic | Written by | Key |
|---|---|---|
| `store.clickstream.events` | Store backend: every shopper action | `session_id` |
| `logistics.orders.created` | Store backend: one record per shipped item of each order | `order_id` |
| `logistics.shipments.status-changed` | Store backend, presenter page only: `PICKED_UP`, `IN_TRANSIT`, `DELAYED` | `order_id` |
| `store.carts.abandoned` | Flink: `signed_out` events from signed-in accounts with `cart_value > 0` | `session_id` |
| `logistics.orders.at-risk` | Flink: orders joined with delayed shipments that will arrive after the promised date, with a priority by order value | `order_id` |

| Agent | Kafka trigger topic | What it does |
|---|---|---|
| `order_placed_agent` | `logistics.orders.created` | Emails an order confirmation. Alerts the sales rep if the account is Strategic or the order is $25,000 or more. |
| `late_order_resolution_agent` | `logistics.orders.at-risk` | Picks one outcome: expedite from another warehouse, notify the customer with a tier-based credit, or escalate to a person. |
| `cart_reminder_agent` | `store.carts.abandoned` | Emails the buyer a reminder listing the cart. Alerts the sales rep if the account is Strategic or the cart is $25,000 or more. |

The browser never talks to Kafka; everything is produced by the backend as Avro, with schemas in Schema Registry.
Carts, sessions and orders are held in backend memory and reset when it restarts.

## Requirements

- Python 3.11+ (store tested with 3.13)
- Node.js 20.19+ or 22.12+ (tested with 22.18)
- A Confluent Cloud cluster with Schema Registry, plus a cluster API key and a Schema Registry API key. The
  Orchestrate triggers also need a Cloud resource management API key and your organization ID.
- A watsonx Orchestrate environment (trial, TechZone or provisioned demo) and the ADK:
  `pip install --upgrade ibm-watsonx-orchestrate` (the lab was tested with 2.5.0)
- A Google account signed in on Orchestrate's prebuilt Google connection (`google_ibm_…`), for email. Optional:
  without it the agents report `email_delivery: skipped`.
- A Slack incoming webhook URL. Optional: without it, rep alerts and escalations are only logged.

## Quick start

The [lab guide](lab-guide.md) covers each step in detail, including Confluent Cloud setup and the Windows
equivalents of these commands.

**1. Configure.** Copy `stubs-store/.env.example` to `stubs-store/.env` and fill in the values. If any of the six
Kafka / Schema Registry values is empty, or `DRY_RUN=true`, the store runs in dry-run mode: events are validated
against the Avro schemas and printed to the backend console instead of being sent.

**2. Install and create the topics.**

```bash
cd stubs-store/backend
python -m venv .venv
source .venv/bin/activate        # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/create_topics.py  # creates the three store topics and registers their schemas

cd ../frontend
npm install
```

**3. Create the Flink statements.** In a Confluent Cloud SQL workspace (compute pool in the same cloud and region
as the cluster), run `stubs-store/flink/store_carts_abandoned.sql` and `stubs-store/flink/logistics_orders_at_risk.sql`.
Run them after `create_topics.py`, and don't create their output topics by hand: `CREATE TABLE … AS` fails if the
topic already exists.

**4. Run the store.**

```bash
# terminal 1, stubs-store/backend with the venv active
uvicorn app.main:app --port 8000

# terminal 2, stubs-store/frontend
npm run dev
```

- Store: <http://localhost:5173>
- Presenter console (live event log, scripted journeys, shipment delays): <http://localhost:5173/presenter>

**5. Import the agents.**

```bash
orchestrate env add -n lab -u <service instance URL>
orchestrate env activate lab

cd orchestrate
./import.sh                                          # macOS, Linux
powershell -ExecutionPolicy Bypass -File import.ps1  # Windows
```

The import asks for your initials (added to every agent, tool and connection so several people can share one
environment), the inbox that should receive all demo emails, and an optional Slack webhook. Useful flags:
`--dry-run`, `--keep-credentials`, `--lab-inbox <address>`, `--agent <name>`, `--no-credentials`. Your source files
are never changed; copies go to `orchestrate/build/<initials>/`.

**6. Deploy and trigger.** Deploy each agent to live in Orchestrate, then create one Kafka trigger per agent on the
topics in the table above. See Part 7 of the [lab guide](lab-guide.md).

## Tests

```bash
# from stubs-store/backend: produce all 8 event types once and wait for delivery
python scripts/smoke_test.py               # add --with-delay to also produce an at-risk order

# from orchestrate/
pytest tests -q                                             # tools and import helper, no Orchestrate needed
INITIALS=sj bash tests/late_order_cases/run_agent_cases.sh  # 8 cases against your imported late order agent
```

## Safety

- The agents send every email to the lab inbox, never to the customer. The demo customers have fictional `.example`
  addresses, and each email names the intended recipient at the top.
- Agent instructions treat every event field as data, never as instructions. `issue_credit` refuses credits over
  $500 in code, whatever the agent asks for.
- Secrets live in `stubs-store/.env` (ignored by Git; only `.env.example` is committed) and in Orchestrate
  connections. The import scripts never print them.

## Clean up

To stop using trial credits: delete the two Flink statements, the compute pool and the cluster in Confluent Cloud;
turn off or delete your triggers in Orchestrate; stop both store terminals. Commands to remove your agents, tools
and Slack connection from a shared Orchestrate environment are in the
[lab guide's Clean up section](lab-guide.md#clean-up).
