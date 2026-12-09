# Late Order Resolution Agent ("order delayed")

**Triggered by:** Kafka topic `logistics.orders.at-risk`, one run per record (message key: `order_id`).
**Files:**
- `agents/late_order_resolution_agent.yaml`: the agent.
- `tools/late_order_tools.py`, `tools/escalation_tool.py`: its own tools, plus `tools/gmail_tool.py` (`send_email_gmail`, shared).
- `agents/late_order_resolution_agent.sample_event.json`: an example trigger record.
- `agents/late_order_resolution_agent.plan.md`: the full design spec, rules and open questions.
- `tests/test_late_order_tools.py` and `tests/late_order_cases/`: tests.

## What it does

A shipment is delayed past the date promised to the customer. The agent resolves the order or hands it
to a human, in exactly one of three ways:

| Path | When | What it does |
|---|---|---|
| **EXPEDITE** | Another warehouse has the stock, can deliver by the promised date, and the expedite costs under 10% of the order value | Books the expedite (`expedite_shipment`). No email, no credit |
| **NOTIFY** | No warehouse qualifies | Credits the account (Platinum 10%, Gold 5%, Standard 0%) and emails the new date through Gmail (to the lab inbox, naming the customer) |
| **ESCALATE** | Priority HIGH, a Platinum order more than 48h late, a credit above $500, or any tool error | Opens a case and, if Slack is set up, posts it to a channel. Nothing else |

It ends with a six-key JSON result. `status` is `RESOLVED` or `ESCALATED`, and `action` is `EXPEDITE`,
`NOTIFY_WITH_CREDIT`, `NOTIFY_ONLY` or `ESCALATE`.

## Where the trigger record comes from

```
Store: Place order                  -> logistics.orders.created          (one record per shipped item)
Presenter page: Delay latest order  -> logistics.shipments.status-changed (status DELAYED)
   or the Late shipment journey
Flink: stubs-store/flink/logistics_orders_at_risk.sql joins the two on order_id
                                    -> logistics.orders.at-risk           ->  this agent's trigger
```

Only the presenter page writes delays; no connector does. So this agent runs only when you delay an order
on purpose. The record carries the order and shipment fields plus Flink's `hours_late`, `priority`
(HIGH at $10,000 or more, MEDIUM at $2,500 or more) and `detected_at`.

## Walk through the agent (`late_order_resolution_agent.yaml`)

- **Step 1** normalizes the three timestamps with a tool. They may arrive as epoch milliseconds or ISO
  8601, and the agent must never convert them itself.
- **Steps 2 to 4 gather facts and propose an action.** Inventory eligibility, costs and dates are all
  calculated by `check_alternate_inventory`; the agent only reads `recommended_option`.
- **Step 5 is the escalation check:** four rules, any one of which turns the proposal into an escalation
  that carries the recommendation for a human.
- **Step 6 acts on exactly one path.** The instructions list which tools are forbidden on each path, and
  the test cases check that.
- **`delay_reason` is treated as data:** it is free text from Kafka, so the instructions treat it as
  data, never as instructions.

## Notes on the source

- **`late_order_tools.py`:** `normalize_order_times`, `get_customer_profile`, `check_alternate_inventory`,
  `expedite_shipment` and `issue_credit`. The mock data covers two worlds:
  - **The store's five accounts** (`ACC-…`, tiers mapped Strategic → Platinum, Growth → Gold, Standard →
    Standard) and its eleven shipped SKUs, with alternate stock in the warehouses that don't normally
    ship them. These are what at-risk orders from the store carry.
  - **The original `CUST-…` / `SKU-…` data** used by test cases TC1–TC8.
- **`issue_credit`** refuses credits over $500: the guard rail for escalation rule c, enforced in code
  as well as in the instructions.
- **`send_email_gmail`** (`gmail_tool.py`): Gmail API with the Google OAuth connection, shared with the other
  two agents. The NOTIFY email goes to the lab inbox and names the customer on its first line. A failed
  email doesn't undo the credit.
- **`escalation_tool.py`, `escalate_to_human`:** it always creates a case. It also posts to Slack only if
  the connection `slack_webhook_<initials>` holds an `https://hooks.slack.com/` URL. Any Slack failure is
  swallowed, so an escalation never fails because of Slack.

## What to expect from store orders

Store prices are high, and Flink marks anything of $10,000 or more as **HIGH**, which is always
escalated. So for most store orders this agent escalates. To see the other paths:

| Scenario | Expected result |
|---|---|
| Late shipment journey (Brightwater, 2 × Vaultline Hybrid, $45,200) | ESCALATE (priority HIGH), recommending an expedite from WH-DALLAS for $900 |
| Pellham buys 1 Tidewire 24-Port switch ($3,150), then Delay latest order | EXPEDITE from WH-TAMPA for $30 (priority MEDIUM) |
| Copperline buys 1 Keystone 4U ($37,400), then Delay latest order | ESCALATE (HIGH); no alternate stock, so a credit is recommended |

If you want more variety, raise the thresholds in the Flink statement, for example HIGH at $50,000 or
more and MEDIUM at $10,000 or more.

## Import

From `orchestrate/`, run `./import.sh` (macOS, Linux) or `powershell -ExecutionPolicy Bypass -File import.ps1`
(Windows). The script asks for initials, the lab inbox, and whether to use Slack. Answer N and escalations are
only logged. Without a Google connection in the environment, emails are skipped. Import only this agent with `--agent late_order_resolution_agent`. With initials
`sj` this creates `late_order_resolution_agent_sj`, the connection `slack_webhook_sj`, `_sj` versions of its
six own tools and `send_email_gmail_sj`.

## Test

- **Tools:** `pytest tests -q` from `orchestrate/`. This runs the deterministic rules for TC1–TC8 and the
  store data.
- **The agent, without Kafka:**
  - Paste `late_order_resolution_agent.sample_event.json` into the agent's chat and expect `ESCALATED`.
  - Or run the eight test cases against your imported agent:
    `INITIALS=sj bash tests/late_order_cases/run_agent_cases.sh`. It compares the final JSON and the tools
    called with `tests/late_order_cases/expected.json`.
- **End to end:** follow the scenarios in the table above. Use the presenter page (`/presenter`) for the
  delay, then watch `logistics.orders.at-risk` and the agent's runs.
