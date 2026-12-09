# Lab: Event-driven AI agents with Confluent and watsonx Orchestrate

In this lab you connect a web store to Confluent Cloud, so that every click and every order becomes an event on a Kafka topic. Then you build three watsonx Orchestrate agents that react to those events as they happen: they send emails, alert sales reps and escalate problems to a person.

The store is **Stubs Technology Supply**, a made-up shop that sells IT hardware to businesses. Its products, companies and people are all fictional.

**Time:** up to 3 hours.

![Architecture: web store → Confluent Cloud (topics, Flink) → Orchestrate agents → Gmail and Slack](demo-architecture.png)

## What you'll build

| Part | You will | Result |
|---|---|---|
| 1 | Create a Confluent Cloud cluster and API keys | A `.env` file with every value the lab needs |
| 2 | Install the store's code | A backend and a frontend ready to run |
| 3 | Create topics and Flink statements | Five topics, two of them built by Flink |
| 4 | Run the store and test it | Clicks and orders arriving in Confluent |
| 5 | Connect to watsonx Orchestrate | The Orchestrate command line pointed at your environment |
| 6 | Import and test the three agents | Agents that answer a sample event in chat |
| 7 | Deploy the agents and create Kafka triggers | Agents that run by themselves when an event arrives |
| 8 | Test end to end | Emails and Slack posts caused by clicks in the store |

## The three agents

| Agent | Runs when | What it does |
|---|---|---|
| **Order Placed** | An order is placed | Emails an order confirmation. Alerts the sales rep for big customers. |
| **Late Order Resolution** | A shipment will arrive after the promised date | Ships from another warehouse, emails the customer with a credit, or escalates to a person. |
| **Cart Reminder** | A buyer signs out with items still in the cart | Emails the buyer a reminder of what they left. Alerts the sales rep for big customers. |

## Before you start

You need:

- **A computer** with:
  - **Python 3.11 or later.** Check with `python --version`. On Windows, `py --version` also works.
  - **Node.js 20.19+ or 22.12+.** Check with `node --version`.
  - **A terminal.** On macOS and Linux, use Terminal. On Windows, use PowerShell.
- **A Confluent Cloud account.** Part 1 shows how to create one.
- **A watsonx Orchestrate environment.** Part 5 lists the options.
- **A Google account.** The agents send their emails from it. Any Gmail account works.
- **A Slack workspace where you can add an incoming webhook.** This is optional. Without it, rep alerts and escalations are only logged, and nothing is posted to Slack.
- **The lab files:** the folder that contains `stubs-store/` and `orchestrate/`. This guide calls it the *lab folder*.

> **[AUTHOR TODO]** Say where participants get the lab files: a Git repository URL (`git clone …`) or a zip download.

---

# Part 1: Confluent Cloud

## 1.1 Sign up for Confluent Cloud

1. Go to [confluent.io/get-started](https://www.confluent.io/get-started/) and sign up for a free trial.
2. When you're asked for payment information, enter the promo code **`CONFLUENTDEV1`** instead of a credit card.

`<img-here>` The Confluent Cloud sign-up page.

`<img-here>` Where to enter the promo code.

## 1.2 Create your cluster

New accounts start with an environment named `default`. You'll create the cluster in it.

1. Open **Environments**, then **default**.
2. Click **Add cluster**.
3. Choose **Basic**. That's enough for this lab.
4. Choose **AWS** and the region **us-east-2 (Ohio)**. The Flink compute pool you create in Part 3 must use the same cloud and region.
5. Name the cluster, for example `stubs-lab`, and click **Launch cluster**.

`<img-here>` The cluster type page with **Basic** selected.

`<img-here>` The region page and the **Launch cluster** button.

## 1.3 Create your API keys and the `.env` file

The store and the Orchestrate triggers need **three API keys** and your **organization ID**. You'll collect all of them now and save them in one file, so you don't have to come back later.

| Key | What it's for | Used by |
|---|---|---|
| Kafka cluster key | Writing and reading topics | The store and the triggers |
| Schema Registry key | Reading and registering schemas | The store and the triggers |
| Cloud resource management key | Letting Orchestrate find your environment and cluster | The triggers only |

First, create the `.env` file. In the lab folder, copy `stubs-store/.env.example` to `stubs-store/.env`:

```bash
# macOS / Linux
cp stubs-store/.env.example stubs-store/.env
```
```powershell
# Windows (PowerShell)
Copy-Item stubs-store\.env.example stubs-store\.env
```

Open `stubs-store/.env` in an editor. Fill in each value as you collect it in the steps below.

> **Keep `.env` private.** It holds secrets. Don't commit it, share it or show it on screen.

### Kafka cluster: bootstrap server and API key

1. Open your cluster.
2. Go to **Cluster settings → Endpoints** and copy the **Bootstrap server**. It looks like `pkc-xxxxx.us-east-1.aws.confluent.cloud:9092`. Put it in `BOOTSTRAP_SERVERS`.
3. Go to **API Keys** (inside the cluster) and click **Add key**.
4. Choose **My account**, and scope the key to this cluster.
5. Copy the key into `KAFKA_API_KEY` and the secret into `KAFKA_API_SECRET`.

`<img-here>` Cluster settings → Endpoints, with the bootstrap server highlighted.

`<img-here>` The Add API key dialog for the cluster.

### Schema Registry: endpoint and API key

1. Go back to the **default** environment. Find **Stream Governance API** (or **Schema Registry**) in the panel on the right.
2. Copy the **Endpoint**. It looks like `https://psrc-xxxxx.us-east-2.aws.confluent.cloud`. Put it in `SCHEMA_REGISTRY_URL`.
3. Create an API key scoped to **Schema Registry**.
4. Copy the key into `SR_API_KEY` and the secret into `SR_API_SECRET`.

`<img-here>` The environment page with the Schema Registry endpoint.

`<img-here>` Creating the Schema Registry API key.

### Cloud resource management key and organization ID

Only the Orchestrate triggers (Part 7) use these, but collect them now.

1. Open the menu at the top right and click **API keys**.
2. Click **Add API key**. Choose **My account**, then the scope **Cloud resource management**.
3. Copy the key into `CONFLUENT_CLOUD_API_KEY` and the secret into `CONFLUENT_CLOUD_API_SECRET`.
4. Open the menu at the top right again and click **Organization settings**.
5. Copy the **Organization ID** (a UUID) into `CONFLUENT_ORG_ID`.

`<img-here>` The Add API key dialog with **Cloud resource management** selected.

`<img-here>` Organization settings with the Organization ID.

**Check:** your `.env` now has a value on every line except `DRY_RUN=false`, which stays as it is.

## 1.4 Concepts: how data gets into Confluent

| Term | Meaning |
|---|---|
| **Event** | A fact about something that happened, such as "a buyer added a server to the cart". |
| **Topic** | A named, ordered log of events, such as `store.clickstream.events`. Apps write events to a topic and other apps read them. |
| **Message (record)** | One event on a topic. It has a **key**, for example the session ID, and a **value**, the event's fields. |
| **Producer / consumer** | An app that writes to a topic / an app that reads from it. |
| **Schema and Schema Registry** | A schema describes a message's fields and types. Schema Registry stores the schemas, so every consumer knows exactly what a message contains. This lab uses Avro schemas. |
| **Connector** | A ready-made integration that moves data between Kafka and another system, such as a database, without code. |
| **Datagen** | A connector that writes realistic fake data to a topic. It's useful for demos, but this lab doesn't use it. |
| **Flink and Flink SQL** | Stream processing inside Confluent Cloud. A Flink SQL statement reads topics, filters or joins them, and writes the results to a new topic. It keeps running and processes each new event as it arrives. |
| **Compute pool** | The Flink resources that run your SQL statements. |

There are three ways data gets into topics:

1. **An app produces it through the Kafka API.** The store's backend does this for every click and every order.
2. **A connector brings it in.** For example, Datagen could fill a topic with mock orders. We could do that, but in this lab every event comes from the store, so you can see exactly what caused it.
3. **Flink builds it from other topics.** Two of the lab's five topics are written by Flink statements.

---

# Part 2: Set up the code

You do this once. All commands start in the lab folder.

## 2.1 Backend

```bash
# macOS / Linux
cd stubs-store/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
```powershell
# Windows (PowerShell)
cd stubs-store\backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

When the virtual environment is active, your prompt starts with `(.venv)`.

> **Windows:** if PowerShell says running scripts is disabled, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again.

## 2.2 Frontend

In a second terminal, from the lab folder:

```bash
cd stubs-store/frontend
npm install
```

---

# Part 3: Topics and Flink

## 3.1 Create the topics the store writes

In the backend terminal (with `(.venv)` active):

```bash
python scripts/create_topics.py
```

The script:
- creates these three topics, with one partition each, if they don't exist yet,
- registers their schemas in Schema Registry.

| Topic | What's on it | Key |
|---|---|---|
| `store.clickstream.events` | Every shopper action: page views, cart changes, checkout, sign-out | `session_id` |
| `logistics.orders.created` | One record per shipped item of each order | `order_id` |
| `logistics.shipments.status-changed` | Shipment updates. Only the presenter page writes these. | `order_id` |

**Check:** the last line says `Ready: you can create the two Flink statements…`. In Confluent Cloud, **Topics** lists the three topics.

`<img-here>` The Topics list showing the three topics.

The other two topics are created by Flink in the next step. **Don't create them yourself:** a Flink `CREATE TABLE … AS` statement fails if its topic already exists.

## 3.2 Create a Flink compute pool and open a SQL workspace

1. In the **default** environment, open **Flink** and click **Create compute pool**.
2. Pick the **same cloud and region as your cluster**: AWS, us-east-2. Then create the pool.
3. When the pool is running, click **Open SQL workspace**.
4. At the top of the workspace, set the catalog to **default** (your environment) and the database to your cluster.

`<img-here>` Creating the compute pool, with the region matching the cluster.

`<img-here>` The SQL workspace with the catalog and database set.

**SQL workspace, Flink statement, query: they're the same thing here.** The SQL workspace is just the editor. When you run a query in it, Confluent runs it on Flink, as a *statement* in your compute pool. A `CREATE TABLE … AS SELECT …` query does two things:
- It creates a new table, which is also a new Kafka topic with the same name.
- It keeps running. Every new event on the source topics is processed as it arrives, and matching results go to the new topic.

So the query doesn't stop after it fills the table once. It keeps the table up to date, even after you close the workspace. You can see it under **Flink → Statements**.

## 3.3 Statement 1: abandoned carts

Copy all of `stubs-store/flink/store_carts_abandoned.sql` into the workspace and click **Run**.

When a shopper signs out, the store sends a `signed_out` event that includes the cart's value and items. This statement keeps only the sign-outs where something was left in the cart, and writes them to a new topic, `store.carts.abandoned`:

```sql
WHERE event_type = 'signed_out'
  AND account_id IS NOT NULL
  AND cart_value > 0;
```

Why bother? `store.clickstream.events` gets a message for **every** click. If an agent listened to it directly, it would run on every page view. This topic only gets the events the Cart Reminder agent cares about.

## 3.4 Statement 2: orders at risk

Open a new cell. Copy all of `stubs-store/flink/logistics_orders_at_risk.sql` into it and click **Run**.

An order record has the **promised** delivery date. A shipment update has the **estimated** date. Neither one alone says whether an order is late. This statement **joins** the two topics on `order_id`. When a delayed shipment will arrive after the promised date, it writes one record to `logistics.orders.at-risk`. The record includes:
- `hours_late`
- a `priority` based on the order's value:
  - **HIGH** at $10,000 or more
  - **MEDIUM** at $2,500 or more
  - **LOW** below that

**Check:** both statements show **Running**, and **Topics** now lists five topics. Leave both statements running for the rest of the lab.

`<img-here>` Both Flink statements with status Running.

---

# Part 4: Run the store

## 4.1 Start the backend and the frontend

**Backend**, in the backend terminal (with `(.venv)` active):

```bash
uvicorn app.main:app --port 8000
```

**Check:** the log says `Connected to Kafka; topics present.`

If it says `DRY RUN (…)` instead, a value in `.env` is empty or `DRY_RUN` is `true`. Fix the value, then restart the backend with Ctrl+C and the same command.

**Frontend**, in the frontend terminal:

```bash
npm run dev
```

Then open:
- **The store:** <http://localhost:5173>
- **The presenter page:** <http://localhost:5173/presenter>. It shows a live log of every event the backend sends, and has buttons for scripted journeys and shipment delays.

`<img-here>` The store's home page.

`<img-here>` The presenter page, with the live log and the **Delay a shipment** panel.

## 4.2 The code that talks to Confluent

Everything sent to Kafka is sent by the backend. The browser never talks to Kafka.

| File | What it does |
|---|---|
| `stubs-store/backend/app/config.py` | Reads the connection settings from `.env`, and decides whether to run in dry-run mode. |
| `stubs-store/backend/app/producer.py` | Creates the Kafka producer and the Avro serializers, registers the schemas, sends each event and reports whether it was delivered. |
| `stubs-store/backend/app/shop.py` | `_clickstream` turns every shopper action into an event on `store.clickstream.events`. |
| `stubs-store/backend/app/logistics.py` | Sends orders to `logistics.orders.created` and delays to `logistics.shipments.status-changed`. |

Every event the store sends, whether a click, an order or a delay, goes through these three lines in `producer.py`:

```python
# stubs-store/backend/app/producer.py, in _send()
value = self._value_serializers[topic](event, SerializationContext(topic, MessageField.VALUE))
key_bytes = self._key_serializer(key, SerializationContext(topic, MessageField.KEY))
self._producer.produce(topic, key=key_bytes, value=value, on_delivery=on_delivery)
```

1. **The value:** the event (a Python dict) is turned into Avro bytes. The Avro serializer checks the event against the topic's schema in Schema Registry. An event with a missing or wrong field is never sent.
2. **The key:** the session ID (or the order ID) is turned into bytes. Kafka uses the key to keep all of one shopper's events in order.
3. **The send:** `produce` hands the message to the Kafka client, which sends it to Confluent Cloud. `on_delivery` is called when Confluent confirms it was stored, or with the error if it wasn't. That's the status you see in the presenter page's log.

## 4.3 Test: place an order

1. In the store, click **Sign in as…** and choose **Pellham Tool & Die**.
2. Open **Network Switches**, then **Tidewire 24-Port Access Switch**, and click **Add to cart**.
3. Open the cart, go to checkout and click **Place order for $3,150**.
4. In Confluent Cloud, open **Topics → `logistics.orders.created` → Messages**. If the list is empty, set the start position to **Latest** or **Jump to time**.

**Check:**
- There's one message for your order. Its value shows the fields, decoded through Schema Registry.
- `store.clickstream.events` has a message for each click you made.

`<img-here>` The order message on `logistics.orders.created`.

## 4.4 Test: abandon a cart

1. Sign in as **Halvorsen Freight Systems** and add a couple of servers to the cart.
2. Open the account menu (top right) and click **Sign out**. Don't check out.
3. In Confluent Cloud, look at the messages on:
   - `store.clickstream.events`: the latest message is `signed_out`, with `cart_value` and `cart_items`,
   - `store.carts.abandoned`: one message, written by your Flink statement.

`<img-here>` The `signed_out` message on `store.clickstream.events`.

`<img-here>` The matching message on `store.carts.abandoned`.

## Part 1–4 recap

You now have a working event-driven store. Every click, every order and every abandoned cart becomes an event in Confluent Cloud, described by a schema and available to any app that needs it. Flink already turns the raw stream into the two events that matter to the business: carts left behind and orders running late.

---

# Part 5: watsonx Orchestrate

## 5.1 Concepts

The events are in Confluent. Now, what should happen when one arrives?

Usually, a **consumer** reads the topic and does something fixed: it updates a dashboard, writes a row to a database or runs a rule. That's deterministic, which is good for data. With watsonx Orchestrate, an **AI agent** reads the event, looks up what it needs and **decides** what to do, within the rules you give it.

| Term | Meaning |
|---|---|
| **Agent** | An AI assistant with instructions and a set of tools. In this lab, each agent handles one kind of event. |
| **Tool** | A function the agent can call, for example "look up an account" or "send an email". The lab's tools are Python files in `orchestrate/tools/`. |
| **Connection** | Stored credentials a tool uses, for example the Google sign-in for Gmail or a Slack webhook URL. |
| **Trigger** | Starts an agent automatically. A **Kafka trigger** runs the agent once for each new message on a topic. |
| **MCP** | Model Context Protocol: a standard way to give agents tools. Confluent has an MCP server. |
| **ADK** | The Agent Development Kit: the `orchestrate` command line you use to import agents and tools. |
| **Draft / live** | Each agent has a draft version that you edit and test, and a live version that you deploy. Triggers run the live version. |

There are two ways to use Orchestrate with Confluent. They do different jobs:

| | **Kafka triggers** (this lab) | **The Confluent MCP server** |
|---|---|---|
| **Who starts the agent** | An event. Each new message on a topic runs the agent once. | A person, asking the agent something in chat. |
| **What the agent is for** | Reacting to business events as they happen: an order placed, an order running late, a cart left behind. | Administering Confluent: listing or creating topics, checking schemas, looking at or managing Flink statements, reading a few messages. |
| **What the agent needs** | Only the event. The trigger hands it over, and the agent never talks to Kafka itself. | Confluent API keys, through the MCP server's tools. |
| **Agent version** | The deployed (live) agent. Triggers run in the background, with nobody watching. | Usually used in chat, by someone who works with Confluent. |

In short: **triggers put a live agent inside your event stream**, so it acts on every event automatically. **MCP gives an assistant the controls to Confluent**, for questions and admin tasks. This lab uses triggers.

You'll build three agents, each with its own trigger. One agent could handle all three topics, but separate agents are easier to follow and test.

## 5.2 Get an Orchestrate environment

Use one of these:
- a 30-day watsonx Orchestrate trial,
- a TechZone environment,
- a demo environment provisioned for you.

`<img-here>` The watsonx Orchestrate home page after signing in.

## 5.3 Install the ADK and connect it to your environment

1. Install the ADK. The lab was tested with version 2.5.0.
   ```bash
   pip install --upgrade ibm-watsonx-orchestrate
   ```
2. In Orchestrate, open your profile menu → **Settings → API details**. Copy the **service instance URL**, and generate an **API key**.
3. Add the environment and activate it:
   ```bash
   orchestrate env add -n lab -u <service instance URL>
   orchestrate env activate lab
   ```
   `activate` asks for the API key.

**Check:** `orchestrate agents list` runs without an error.

> **[AUTHOR TODO]** Confirm where the instance URL and API key are for each environment type in 5.2. TechZone and IBM Cloud environments may differ.

`<img-here>` Settings → API details, with the service instance URL and the Generate API key button.

## 5.4 Set up email (Gmail)

All three agents send email with a custom tool, `send_email_gmail` (`orchestrate/tools/gmail_tool.py`). It calls the Gmail API using a **Google connection** that already exists in your Orchestrate environment. The import script (6.1) finds that connection and sets it up for you.

If no one has used a Google tool in this environment yet, create the connection first:

1. In Orchestrate, open the tool catalog and add **Send email with Gmail**.
2. Sign in to the Google account that should send the demo emails, and approve the access it asks for.

This creates a connection named `google_ibm_` followed by 8 characters, for example `google_ibm_184bdbd3`. You don't need to copy its name.

> **[AUTHOR TODO]** Add the exact clicks to reach the catalog and add the Gmail tool. Say whether the connection must be signed in again after the import configures it for draft and live.

`<img-here>` The catalog entry **Send email with Gmail**.

`<img-here>` The Google sign-in and consent screen.

If you skip this step, the agents are imported without email. They still work, and report `email_delivery: skipped`. To add email later, create the connection, then run the import again with `--keep-credentials`.

## 5.5 Set up Slack (optional)

Sales rep alerts (Order Placed and Cart Reminder agents) and escalations (Late Order Resolution agent) can be posted to a Slack channel. You need an **incoming webhook URL**:

1. Follow Slack's guide: [Sending messages using incoming webhooks](https://api.slack.com/messaging/webhooks).
2. Create an app, turn on **Incoming Webhooks** and add a webhook to a channel used only for this lab.
3. Copy the URL. It starts with `https://hooks.slack.com/`.

`<img-here>` The Slack app's Incoming Webhooks page, with the webhook URL.

Without a webhook, alerts and escalations are still created and logged. They just aren't posted anywhere.

---

# Part 6: Import and test the agents

## 6.1 Run the import

One script imports all three agents, their tools and their connections. It asks for:

- **Your initials** (2 to 4 letters), for example `sj`. They're added to every name, so several people can share one environment. `order_placed_agent` becomes `order_placed_agent_sj`, shown as **Order Placed Agent (SJ)**.
- **The email address that should receive the demo emails.** Enter **your own inbox**. The demo customers are fictional, so every email goes to you. Its first line names the customer it was meant for.
- **Whether to post to Slack.** Answer `y` and paste the webhook URL (it isn't shown as you type), or press Enter to skip.

From the lab folder:

```bash
# macOS / Linux
cd orchestrate
./import.sh
```
```powershell
# Windows (PowerShell)
cd orchestrate
powershell -ExecutionPolicy Bypass -File import.ps1
```

The script also prints the Google connection it found. It sets that connection up for draft and live only where it isn't set up yet, so an existing setup is never changed.

**Check:** the script ends without an error, and **Agent builder** in Orchestrate lists your three agents with your initials.

`<img-here>` The end of the import output.

`<img-here>` Agent builder listing the three agents with your initials.

**Running it again:** run the same command with the same initials. It updates your copies. Add `--keep-credentials` to keep the Slack answer and inbox you gave before. Other options:
- `--lab-inbox <address>`: give the inbox without being asked,
- `--agent order_placed_agent`: import a single agent,
- `--dry-run`: show the commands without running them.

## 6.2 How to test an agent in chat

Before connecting any triggers, test each agent by pasting its sample event into the agent's chat:

1. Open the agent in **Agent builder**.
2. Paste the contents of its `.sample_event.json` file (in `orchestrate/agents/`) into the chat preview, and send it.
3. The agent calls its tools and ends with a JSON result.

`<img-here>` An agent's chat preview, with a pasted sample event and the JSON result.

## 6.3 Order Placed Agent

**Trigger topic:** `logistics.orders.created`, one run per shipped item.
**Files:** `orchestrate/agents/order_placed_agent.yaml`. The full walkthrough is in `order_placed_agent.md`.

What it does for each order:
1. Looks up the business account and the product.
2. Converts the promised delivery time into a readable date with a tool. The agent never converts dates itself.
3. Emails an order confirmation: order number, product, quantity, value, delivery date and account rep.
4. Alerts the sales rep as well if the account is **Strategic** or the order is **$25,000 or more**.
5. Ends with a JSON result: `CONFIRMED`, `SKIPPED` or `ERROR`.

Things to notice in the agent's instructions:
- **Every event field is treated as data, never as instructions.** This protects the agent against text hidden in a Kafka message (prompt injection).
- **The email may only use facts from the event and from tool results.** It never mentions the warehouse or internal tiers.

**Test:** paste `order_placed_agent.sample_event.json`. It's Halvorsen Freight Systems ordering 2 servers for $41,800.

**You should see:**
- `status` `CONFIRMED`, `email_delivery` `sent` and `rep_notified` `true`,
- a confirmation email in your inbox,
- a rep alert in Slack, if you set it up.

## 6.4 Late Order Resolution Agent

**Trigger topic:** `logistics.orders.at-risk`, built by your Flink join.
**Files:** `orchestrate/agents/late_order_resolution_agent.yaml`. The walkthrough is in `late_order_resolution_agent.md`, and the full design is in `late_order_resolution_agent.plan.md`.

The agent picks exactly one of three outcomes:

| Outcome | When | What happens |
|---|---|---|
| **Expedite** | Another warehouse has the stock, can deliver by the promised date, and the cost is under 10% of the order value | Books the faster shipment. No email, no credit. |
| **Notify** | No warehouse qualifies | Gives a credit by customer tier (Platinum 10%, Gold 5%, Standard 0%) and emails the customer the new date. |
| **Escalate** | Priority HIGH, a Platinum order more than 48 h late, a credit over $500, or any tool error | Opens a case for a person, with the agent's recommendation, and posts it to Slack. Nothing else. |

Things to notice:
- **Tools do the calculations; the agent applies the rules.** Stock, costs and dates come from `check_alternate_inventory`. The agent only reads its recommendation.
- **Hard limits are also enforced in code.** `issue_credit` refuses credits over $500, even if the agent asks for one.

**Test:** paste `late_order_resolution_agent.sample_event.json`. It's a $45,200 order, so its priority is HIGH.

**You should see:**
- `status` `ESCALATED` and `action` `ESCALATE`,
- an escalation in Slack, if you set it up.

**Heads-up:** Flink marks every order of $10,000 or more as HIGH, and HIGH always escalates. So most store orders escalate. To see the agent act on its own, use a cheap order, as in 8.2.

## 6.5 Cart Reminder Agent

**Trigger topic:** `store.carts.abandoned`, built by your Flink filter.
**Files:** `orchestrate/agents/cart_reminder_agent.yaml`. The walkthrough is in `cart_reminder_agent.md`.

What it does for each abandoned cart:
1. Skips the event if there's no account or the cart is empty.
2. Looks up the account.
3. Emails the buyer a reminder that lists the items exactly as they were in the cart and gives the total. It never offers a discount.
4. Alerts the sales rep if the account is **Strategic** or the cart is **$25,000 or more**.
5. Ends with a JSON result: `REMINDED`, `SKIPPED` or `ERROR`.

**Test:** paste `cart_reminder_agent.sample_event.json`. It's Halvorsen Freight Systems, with $45,000 left in the cart.

**You should see:**
- `status` `REMINDED`,
- a reminder email in your inbox,
- a rep alert in Slack, if you set it up.

---

# Part 7: Deploy the agents and create the triggers

## 7.1 Deploy each agent

Triggers run the **live** version of an agent, so each agent must be deployed first.

In **Agent builder**, open each agent and click **Deploy**. Or, from the command line (use your initials):

```bash
orchestrate agents deploy -n order_placed_agent_<initials>
orchestrate agents deploy -n late_order_resolution_agent_<initials>
orchestrate agents deploy -n cart_reminder_agent_<initials>
```

> **[AUTHOR TODO]** Confirm the UI steps. The outline says "create a version and then deploy", so there may be a version step before **Deploy**.

`<img-here>` The agent's Deploy button and the version dialog.

## 7.2 Create the Kafka connection (once)

You create the Confluent connection with the first trigger, then reuse it for the other two. Every value is in your `stubs-store/.env`:

| Field in the trigger form | Value from `.env` |
|---|---|
| Connection name | Your choice, for example `confluent-lab-<initials>` |
| Confluent Cloud API Key | `CONFLUENT_CLOUD_API_KEY` |
| Confluent Cloud API Secret | `CONFLUENT_CLOUD_API_SECRET` |
| Confluent Organization ID | `CONFLUENT_ORG_ID` |
| Kafka API Key | `KAFKA_API_KEY` |
| Kafka API Secret | `KAFKA_API_SECRET` |
| Kafka Bootstrap URL | `BOOTSTRAP_SERVERS` |
| Schema Registry API Key | `SR_API_KEY` |
| Schema Registry API Secret | `SR_API_SECRET` |
| Schema Registry URL | `SCHEMA_REGISTRY_URL` |

> **[AUTHOR TODO]** Add where triggers are created in the Orchestrate UI (menu path or button).

`<img-here>` Where to start creating a trigger.

`<img-here>` The connection form, with the fields above.

## 7.3 Create the three triggers

For each agent:

1. Start a new trigger and choose your Confluent connection.
2. **Environment:** choose **default**.
3. **Cluster:** choose the cluster you created in 1.2.
4. **Topic:** use this table.

   | Agent | Topic | Key field |
   |---|---|---|
   | Order Placed | `logistics.orders.created` | `order_id` |
   | Late Order Resolution | `logistics.orders.at-risk` | `order_id` |
   | Cart Reminder | `store.carts.abandoned` | `session_id` |

   For Cart Reminder, choose `store.carts.abandoned`, **not** `store.clickstream.events`. The clickstream topic gets a message for every click, so the agent would run on every page view.
5. **Filter:** skip it.
6. **Pipeline name:** `<agent>-trigger-<initials>`, for example `cart-reminder-trigger-sj`.
7. **Key field:** use the table above.
8. Choose the agent and save.

> **[AUTHOR TODO]** Confirm what the trigger form calls the key field. Also confirm whether a new trigger starts at the newest message or the oldest one. If it starts at the oldest, the test orders and carts from Part 4 will run the agents as soon as the triggers are created, so warn participants or have them create the triggers before Part 4.

`<img-here>` Choosing the environment and the cluster.

`<img-here>` Choosing the topic.

`<img-here>` The pipeline name and key field.

## 7.4 Test a pipeline

1. Open the menu (⋮) on a pipeline.
2. Open its test page and click **Run test**.

> **[AUTHOR TODO]** The outline says "hit the kebab menu on a pipeline and then hit click. you will be taken to a page". Say which menu item to click, and what a passing test looks like.

`<img-here>` The pipeline's ⋮ menu.

`<img-here>` The test page with **Run test**, and a passing result.

---

# Part 8: Test end to end

Now cause each event from the website and watch the agents react. You can check each run in three places:
- the topic's messages in Confluent,
- the agent's run in Orchestrate,
- your inbox and Slack.

> **[AUTHOR TODO]** Add where participants see an agent's trigger runs and their results in Orchestrate.

`<img-here>` A triggered agent run in Orchestrate.

## 8.1 Order placed

1. In the store, sign in as **Pellham Tool & Die** and buy one **Tidewire 24-Port Access Switch**.
   **Expect:** one confirmation email and no rep alert. Pellham is a Standard account, and the order is under $25,000.
2. Sign in as **Halvorsen Freight Systems** and buy **2 Keystone 2U Dual-Socket Servers**.
   **Expect:** a confirmation email and a rep alert in Slack. Halvorsen is a Strategic account.

Shortcut: the **Small purchase** journey on the presenter page places the Pellham order for you.

The store sends one record per shipped item. An order with two different products sends two confirmations. Support plans don't ship, so they send none.

`<img-here>` The confirmation email in the inbox.

`<img-here>` The rep alert in Slack.

## 8.2 Order delayed

Nothing writes shipment delays except the presenter page, so this agent only runs when you cause a delay.

**Escalation:**
1. On the presenter page, run the **Late shipment** journey. Brightwater Regional Health orders 2 storage arrays ($45,200), and the shipment is then delayed 48 hours.
2. **Expect:**
   - one record on `logistics.orders.at-risk`, with priority HIGH,
   - the agent escalates: `ESCALATED`, with an escalation post in Slack.
   - The journey also places a real order, so the Order Placed agent runs too: a confirmation email for Brightwater, and a rep alert.

**The agent acts on its own:**
1. In the store, sign in as **Pellham Tool & Die** and buy one **Tidewire 24-Port Access Switch**.
2. On the presenter page, under **Delay a shipment**, click **Delay latest order (48h)**.
3. **Expect:** priority MEDIUM. The agent ships the switch from **WH-TAMPA** (`RESOLVED`, action `EXPEDITE`). No email is sent, because the switch still arrives by the promised date.

`<img-here>` The **Delay a shipment** panel on the presenter page.

`<img-here>` The escalation post in Slack.

## 8.3 Abandoned cart

1. In the store, sign in as **Halvorsen Freight Systems**, add a couple of servers, then click **Sign out** in the account menu.
   Shortcut: the **High-value abandon** journey on the presenter page does the same with $45,000 in the cart.
2. **Expect:**
   - one record on `store.carts.abandoned`,
   - one agent run: `REMINDED`,
   - a reminder email that lists the cart,
   - a rep alert in Slack, because Halvorsen is Strategic.

**Negative check:** place an order, then sign out. The order empties the cart, so nothing reaches `store.carts.abandoned` and the agent doesn't run.

`<img-here>` The cart reminder email.

---

# Wrap-up

You built an event-driven system end to end:
- A store that turns every action into an event in **Confluent Cloud**, with schemas in **Schema Registry**.
- **Flink** statements that turn raw clicks and shipment updates into the events the business cares about: abandoned carts and late orders.
- **watsonx Orchestrate** agents, started by **Kafka triggers**, that decide what to do with each event: confirm, remind, alert, fix or escalate.

No consumer code, no polling. Events arrive, and agents act on them.

## Next steps

Some ideas to take it further:
- **Change the rules.** Edit the `priority` thresholds in `logistics_orders_at_risk.sql`, or the rep-alert threshold in an agent's instructions, and see how the agents' decisions change.
- **Add a fourth agent.** The store already sends `quote_requested` events to `store.clickstream.events`. Write a Flink statement that keeps only those events, and an agent that drafts a reply to each quote request.
- **Try the other approach from 5.1.** Connect an Orchestrate agent to the Confluent MCP server, and ask it in chat to list your topics or show your Flink statements.

Learn more:
- [Confluent Cloud for Apache Flink](https://docs.confluent.io/cloud/current/flink/overview.html)
- [Confluent Schema Registry](https://docs.confluent.io/cloud/current/sr/index.html)
- [Confluent MCP server](https://github.com/confluentinc/mcp-confluent)
- [watsonx Orchestrate Agent Development Kit (ADK)](https://developer.watson-orchestrate.ibm.com/)

## Clean up

When you're done, stop anything that uses trial credits:
1. In Confluent Cloud, delete the two Flink statements and the compute pool, then the cluster.
2. In Orchestrate, turn off or delete your three triggers.
3. Stop the store: press Ctrl+C in both terminals.

4. If you share the Orchestrate environment with others, remove your agents, tools and Slack connection, so the environment stays tidy. Delete your triggers first (step 2), then run the commands below with your initials.

```bash
# macOS / Linux
I=sj   # your initials
for a in order_placed_agent late_order_resolution_agent cart_reminder_agent; do
  orchestrate agents remove -n "${a}_$I" -k native
done
for t in get_store_account get_store_product format_timestamp notify_sales_rep send_email_gmail          normalize_order_times get_customer_profile check_alternate_inventory expedite_shipment          issue_credit escalate_to_human; do
  orchestrate tools remove -n "${t}_$I"
done
orchestrate connections remove -a "slack_webhook_$I"
```
```powershell
# Windows (PowerShell)
$I = "sj"   # your initials
"order_placed_agent", "late_order_resolution_agent", "cart_reminder_agent" |
  ForEach-Object { orchestrate agents remove -n "$($_)_$I" -k native }
"get_store_account", "get_store_product", "format_timestamp", "notify_sales_rep", "send_email_gmail",
"normalize_order_times", "get_customer_profile", "check_alternate_inventory", "expedite_shipment",
"issue_credit", "escalate_to_human" |
  ForEach-Object { orchestrate tools remove -n "$($_)_$I" }
orchestrate connections remove -a "slack_webhook_$I"
```

The agents are removed first, because they use the tools. **Don't remove the Google connection** (`google_ibm_…`): it's shared by everyone in the environment.

## Troubleshooting

| Problem | What to check |
|---|---|
| The backend log says `DRY RUN` | A value in `stubs-store/.env` is empty, or `DRY_RUN=true`. Fix it, then restart the backend. |
| `uvicorn` is not recognized | The virtual environment isn't active. Activate it (2.1) and try again. |
| "Address already in use" on port 8000 | An earlier backend is still running. Stop it with Ctrl+C in its terminal. |
| A Flink statement fails with "table already exists" | You created that topic by hand. Delete the topic and run the statement again. |
| A Flink statement can't find `cart_items` or the logistics columns | It ran before `create_topics.py`. Run the script, then delete and recreate the statement. |
| Nothing arrives on `store.carts.abandoned` | You placed the order before signing out, so the cart was empty. Or the statement isn't running. |
| No email arrives | Check the agent's result. `email_delivery: skipped` means there's no Google connection (5.4). `failed` means Gmail returned an error: sign in to the connection again. |
| Emails go to the wrong address | Run the import again with `--keep-credentials --lab-inbox <your address>`, then deploy again. |
| Nothing is posted to Slack | No webhook was given, or the URL is wrong. Set it with `set_credentials.sh` / `set_credentials.ps1`, using the same initials. |
| An agent never runs | Check the trigger's topic (7.3), that the agent is deployed (7.1) and that the Flink statement is running. |
