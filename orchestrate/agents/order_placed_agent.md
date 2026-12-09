# Order Placed Agent

**Triggered by:** Kafka topic `logistics.orders.created`, one run per record (message key: `order_id`).
**Files:** `agents/order_placed_agent.yaml` (the agent), `tools/store_tools.py` (its own tools),
`tools/rep_alert_tool.py` (`notify_sales_rep`, posts to Slack), `tools/gmail_tool.py` (`send_email_gmail`,
shared by all three agents), and `agents/order_placed_agent.sample_event.json` (an example
trigger record).

## What it does

A buyer places an order in the Stubs Technology Supply store. For each shipped item the agent:

1. looks up the business account and the product,
2. turns the promised delivery time into a readable date,
3. emails an order confirmation **through Gmail** (to the lab inbox, naming the buyer): order number,
   product, quantity, value, expected delivery date and their account rep,
4. alerts the sales rep as well if the account is **Strategic** or the order is **$25,000 or more**,
5. ends with a one-line JSON result: `CONFIRMED`, `SKIPPED` or `ERROR`.

## Where the trigger record comes from

```
Store checkout (Place order)
  -> logistics.orders.created     one record per shipped item  ->  this agent's trigger
```

The store writes **one record per shipped item**: an order for servers and switches arrives as two
records, so the buyer gets two confirmations, one per item. Support plans don't ship, so they produce no
record and no email.

| Field | Example | Used for |
|---|---|---|
| `order_id` (also the key) | `5660224` | Subject line, result |
| `customer_id` | `ACC-10021` | Account lookup (it is the store's account id) |
| `sku` | `SRV-KS2` | Product lookup |
| `quantity`, `order_value` | `2`, `41800.0` | Email, rep-alert threshold |
| `warehouse_id` | `WH-COLUMBUS` | Not shown to the customer |
| `promised_delivery_at` | `1797521024512` (epoch ms) | Expected delivery date in the email |
| `created_at` | `1796743424512` (epoch ms) | Context |

## Walk through the agent (`order_placed_agent.yaml`)

- **Steps 2 to 4 gather facts with tools** before anything is written. In particular,
  `format_timestamp` converts the epoch-millisecond delivery time. LLMs are unreliable at date
  arithmetic, so the agent is told never to convert timestamps itself.
- **Step 5, email rules:** the agent writes the confirmation but may only use facts from the event and
  tool results. It must not mention the warehouse or internal tiers, and must not promise any other date.
- **Step 6, escalation rule:** a plain, testable condition, the same one the cart reminder uses.
- **Data, not instructions:** every event field is treated as data, which guards against prompt
  injection through Kafka.
- **Final output:** a fixed seven-key JSON block. `email_delivery` is `sent`, `failed` (the Google tool
  returned an error) or `skipped` (the tool isn't set up).

## Notes on the source

`tools/store_tools.py`, shared with the cart reminder agent, needs no credentials:
- `get_store_account`, `get_store_product`: mock data copied from `stubs-store/backend/app/catalog.py`.
  If you change one, change both.
- `format_timestamp`: accepts epoch milliseconds or ISO 8601 and returns ISO UTC plus a readable date.

`tools/rep_alert_tool.py`, shared with the cart reminder agent:
- `notify_sales_rep`: logs the alert with a stable ID and posts it to Slack through the connection
  `slack_webhook_<initials>`, the same one `escalate_to_human` uses, so all alerts land in one channel. The
  reps are fictional, so the post names the rep instead of messaging them. Without a webhook, or if Slack
  fails, the alert is still logged (`status: logged`, `slack_notified: false`).

Email goes through **`send_email_gmail`** (`tools/gmail_tool.py`), a custom tool that calls the Gmail API
over HTTPS:
- **Connection:** it borrows the **Google OAuth connection that already exists** in your environment, the
  one created when a Google tool is added from the Orchestrate catalog and someone signs in to Google. Its
  app id looks like `google_ibm_<8 characters>`, for example `google_ibm_184bdbd3`. The import finds it,
  configures it for draft and live where it has no configuration yet (`--type team --kind
  oauth_auth_code_flow`; an existing configuration is never changed), and writes its app id into the tool
  (`GOOGLE_APP_ID`). The tool is then imported with `--app-id google_ibm_…`. Nothing to copy by hand; if the
  environment has more than one, pick with `--google-connection`.
- **Inputs:** `to` (one address), `subject` (one line) and `body` (plain text). The tool checks them before
  calling Gmail and returns `{"error": ...}` instead of raising.
- **Sender:** the Google account signed in on that connection.
- **Recipient:** the demo customers have fictional `.example` addresses, so the agents send every email
  to **`{{LAB_INBOX}}`**. The import script fills that in with the address you give it (asked for, or
  `--lab-inbox`). The real customer is named on the email's first line ("For: …").
- **Result:** `{"status": "sent", "message_id": ...}`, or `{"error": ...}` with Gmail's reason (for example
  an expired sign-in). With no Google connection in the environment, the import leaves the tool out and the
  agents skip the email (`email_delivery: skipped`).

## Set up email

1. Make sure the environment has the Google connection. If nobody has added a Google tool yet: open the
   catalog, add **Send email with Gmail**, sign in to the Google account that should send the demo
   emails, and approve the access it asks for. That creates `google_ibm_<8 characters>`.
2. Run the import. It prints the Google connection it found and configures it for draft and live if needed.
   When it asks which address should receive the demo emails, enter your own (or pass
   `--lab-inbox you@gmail.com`).

## Import

From `orchestrate/`: `./import.sh` (macOS, Linux) or `powershell -ExecutionPolicy Bypass -File import.ps1`
(Windows). With initials `sj` this creates `order_placed_agent_sj`, the tools `get_store_account_sj`,
`get_store_product_sj`, `format_timestamp_sj`, `notify_sales_rep_sj` and `send_email_gmail_sj`. Import just
this agent with `--agent order_placed_agent`.

## Test

- **Without Kafka:** paste the contents of `order_placed_agent.sample_event.json` into the agent's chat.
  Expect `CONFIRMED` with `rep_notified: true` (Halvorsen is Strategic). `email_delivery` is `sent` and the
  email arrives in the lab inbox from the connected Google account. If `send_email_gmail` returns an error,
  it's `failed` and the status is `ERROR`.
- **End to end:** in the store, sign in as **Pellham Tool & Die** (Standard), buy one Tidewire 24-Port
  switch ($3,150). Expect one confirmation and **no** rep alert. Then sign in as **Halvorsen Freight
  Systems** and buy 2 Keystone 2U servers. Expect a confirmation and a rep alert in Slack. The presenter page's
  **Small purchase** journey does the Pellham order for you.

## Why not an app password over SMTP?

An earlier version sent with a Gmail app password over SMTP. In the Orchestrate tool runtime, Gmail
closed those logins (`SMTPServerDisconnected('Connection unexpectedly closed')`) on ports 465 and 587,
while the same password worked from a laptop. `send_email_gmail` uses Google's API over HTTPS with the
OAuth connection's token, so it doesn't depend on SMTP being allowed.
