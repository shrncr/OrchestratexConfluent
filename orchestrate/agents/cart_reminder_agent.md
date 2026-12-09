# Cart Reminder Agent

**Triggered by:** Kafka topic `store.carts.abandoned`, one run per record.
**Files:** `agents/cart_reminder_agent.yaml` (the agent), `tools/store_tools.py`, `tools/rep_alert_tool.py`, `tools/gmail_tool.py`
(its tools, shared with the order placed agent), `agents/cart_reminder_agent.sample_event.json` (an example trigger record).

## What it does

A buyer signs out of the Stubs Technology Supply store with items still in their cart. The agent:

1. looks up the business account,
2. emails the buyer a reminder **through Gmail** that lists the items and the cart total, and names their account rep,
3. alerts the sales rep as well if the account is **Strategic** or the cart is **$25,000 or more**,
4. ends with a one-line JSON result: `REMINDED`, `SKIPPED` or `ERROR`.

Email goes through `send_email_gmail` (`tools/gmail_tool.py`, Gmail API with the Google OAuth connection) to the lab
inbox; see "Set up email" in `order_placed_agent.md`. If that tool returns an error, the run ends with `ERROR`.
Rep alerts are always logged, and posted to Slack if the import was given a webhook.

## Where the trigger record comes from

```
Store (Sign out with items in the cart)
  -> store.clickstream.events      event_type = signed_out, cart_value, cart_items
  -> Flink: flink/store_carts_abandoned.sql   (keeps signed_out with cart_value > 0)
  -> store.carts.abandoned         one record per abandoned cart  ->  this agent's trigger
```

The agent does not listen to `store.clickstream.events` directly: that topic gets a message for every
click, and a trigger there would start an agent run for each page view. The Flink statement filters it
down to the one event that matters.

A record on `store.carts.abandoned` looks like `cart_reminder_agent.sample_event.json`:

| Field | Example | Used for |
|---|---|---|
| `session_id` (also the key) | `demo-1a2b3c4d` | Returned in the result |
| `account_id` | `ACC-10021` | Account lookup |
| `company_name` | `Halvorsen Freight Systems` | Context |
| `cart_value` | `45000.0` | Email total, rep-alert threshold |
| `cart_items` | `2 x Keystone 2U Dual-Socket Server ($20,900 each); ...` | Listed in the email |
| `signed_out_at` | `1796652000000` (epoch ms) | Context |

## Walk through the agent (`cart_reminder_agent.yaml`)

- **`instructions`** are a fixed procedure, not open-ended advice. The agent runs unattended from a
  trigger, so it must never ask a question or wait for confirmation.
- **Step 1, guard:** no `account_id`, or a cart value of 0, means there is nothing to do. The agent stops
  without calling a tool. The Flink filter should already prevent this; the check covers a trigger
  pointed at the wrong topic.
- **Step 3, email rules:** list the items exactly as given, never offer discounts, change prices or
  promise delivery dates. The agent writes the text; the rules keep it safe.
- **Step 4, escalation rule:** a plain, testable condition (Strategic, or $25,000 or more).
- **Data, not instructions:** `cart_items` is free text that came from a website. The instructions tell
  the agent to treat every field as data, which guards against prompt injection through event fields.
- **Final output:** a fixed seven-key JSON block, so whatever reads the run's result can parse it.

## Notes on the source

- `get_store_account` (`store_tools.py`, read-only) returns the contact, tier, rep and rep email. The
  account data is a copy of the store's five demo accounts in `stubs-store/backend/app/catalog.py`. If
  you change one, change both.
- `send_email_gmail` (`gmail_tool.py`) sends from the Google account signed in on the Google connection; the agent always sends to the lab inbox in
  this demo, or logs the email when Gmail isn't set up. Details in `order_placed_agent.md`.
- `notify_sales_rep` (`rep_alert_tool.py`) validates its inputs, **logs** the alert with a stable ID and posts
  it to Slack (`slack_webhook_<initials>`, shared with the late order agent's escalations).
- Every tool returns `{"error": ...}` instead of raising, so the agent can follow its ERROR path.
- The docstrings are what the LLM reads to decide how to call each tool, so they say exactly which
  value goes in each argument.

## Import

From `orchestrate/`: `./import.sh` (macOS, Linux) or
`powershell -ExecutionPolicy Bypass -File import.ps1` (Windows). With initials `sj` this creates
`cart_reminder_agent_sj` and the tools `get_store_account_sj`, `notify_sales_rep_sj` and `send_email_gmail_sj`.
Email is optional: with no Google connection in the environment, the agent is imported
without it and reports `email_delivery: skipped`.

## Test

- **Without Kafka:** after importing, paste the contents of `cart_reminder_agent.sample_event.json` into
  the agent's chat in the Orchestrate UI. Expect `REMINDED`, with the customer emailed (`email_delivery`
  `sent`, the email in the lab inbox) and the rep notified, because Halvorsen is Strategic.
- **End to end:** in the store, sign in as **Halvorsen Freight Systems**, add a couple of servers, then
  choose **Sign out** in the account menu. Or run **High-value abandon** on the presenter page, which ends
  with a sign-out. A record appears on `store.carts.abandoned` and the trigger starts a run.
- **Should not trigger:** place an order and then sign out. The cart is empty, so Flink drops the event.
