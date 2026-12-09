# watsonx Orchestrate assets for the lab

```
orchestrate/
├── import.sh / import.ps1                 # import everything (macOS+Linux / Windows): initials, lab inbox, Slack?
├── set_credentials.sh / set_credentials.ps1  # set or change the Slack credentials later, no re-import
├── import_assets.py                       # the shared logic all four scripts call
├── agents/
│   ├── order_placed_agent.yaml | .md | .sample_event.json
│   ├── late_order_resolution_agent.yaml | .md | .sample_event.json | .plan.md (design spec)
│   └── cart_reminder_agent.yaml | .md | .sample_event.json
├── tools/
│   ├── store_tools.py        # get_store_account, get_store_product, format_timestamp
│   ├── rep_alert_tool.py     # notify_sales_rep    (Slack, same connection as escalate_to_human, optional)
│   ├── late_order_tools.py   # normalize_order_times, get_customer_profile, check_alternate_inventory,
│   │                         #   expedite_shipment, issue_credit
│   ├── escalation_tool.py    # escalate_to_human   (connection slack_webhook_<initials>, optional)
│   ├── gmail_tool.py         # send_email_gmail    (Gmail API, existing Google connection google_ibm_...)
│   └── requirements.txt
└── tests/
    ├── test_orchestrate_tools.py      # shared tools, Gmail tool, import helper
    ├── test_late_order_tools.py       # late order rules, TC1-TC8 reference policy
    └── late_order_cases/              # payloads, expected.json, run_agent_cases.py (+ .sh / .ps1 wrappers; runs the imported agent)
```

Each agent has a `.md` with what it does, a walkthrough of the agent, notes on the source and how to test it.

| Lab agent | Agent | Kafka trigger topic | Message key | Tools |
|---|---|---|---|---|
| Order placed | `order_placed_agent` | `logistics.orders.created` | `order_id` | store_tools, rep_alert_tool, gmail_tool |
| Order delayed | `late_order_resolution_agent` | `logistics.orders.at-risk` | `order_id` | late_order_tools, gmail_tool, escalate_to_human |
| Cart reminder | `cart_reminder_agent` | `store.carts.abandoned` | `session_id` | store_tools, rep_alert_tool, gmail_tool |

## Before you import

1. Install the ADK: `pip install ibm-watsonx-orchestrate`.
2. Point the CLI at your environment (trial, TechZone or provisioned demo):
   `orchestrate env add -n lab -u <your instance URL>` then `orchestrate env activate lab`
   (it asks for your API key).
3. Optional:
   - **Google connection (email):** the Gmail tool uses the environment's existing Google OAuth connection
     (`google_ibm_<8 characters>`). If there isn't one yet, add **Send email with Gmail** from the
     Orchestrate catalog and sign in to Google, which creates it. The import finds it by itself. See "Set up
     email" in `agents/order_placed_agent.md`. Without it, the agents are imported without email (they report
     `email_delivery: skipped`); run the import again with `--keep-credentials` once it exists.
   - A **Slack incoming webhook URL**, so sales rep alerts and late-order escalations are posted to a channel.

   You can skip both now and add them later.

## Import

```bash
cd orchestrate
./import.sh                                          # macOS, Linux
powershell -ExecutionPolicy Bypass -File import.ps1  # Windows
```

1. **Initials** (2 to 4 letters) are added to every asset so several people can share one environment:
   `order_placed_agent` becomes `order_placed_agent_sj`, shown as "Order Placed Agent (SJ)". Every tool and
   connection gets the same `_sj` suffix (the shared Google connection keeps its name), and the agents'
   tool lists and instructions are updated to match.
2. **"Email address that should receive the agents' demo emails"**: your own inbox. The agents send every
   email there with `send_email_gmail`, because the demo customers' addresses are fictional. You can
   also pass `--lab-inbox you@gmail.com`.
3. **"Post sales rep alerts and late-order escalations to Slack?"**: answer **y** to enter a webhook URL (input hidden).

   Answering N, or pressing Enter, never overwrites an existing connection. A connection created now is
   set to `disabled`, and escalations are then only logged. Every agent works either way. To change an answer later, run
   `set_credentials.sh` / `set_credentials.ps1` with the same initials.
4. **Google connection:** the import prints the `google_ibm_…` connection it found and configures it for
   draft and live **only where it has no configuration yet** (`--type team --kind oauth_auth_code_flow`).
   An existing configuration is left alone, because reconfiguring would delete its credentials. Use
   `--google-connection <app id>` if there are several, and `--google-connection-type member` if each user
   should sign in with their own Google account.
5. The Slack connection is configured for both draft and live. Then the tools are imported, each
   credentialed tool with its own `--app-id` (the Gmail tool with the Google connection's), and then the agents.

Your source files are never changed. The copies go to `build/<initials>/`, which is rebuilt on every run.


Options:
- `--dry-run` shows the commands without running anything, and never asks for or prints secrets.
- `--no-credentials` skips both questions.
- `--agent order_placed_agent` imports one agent and only the tool files and connections it uses.

Running the import again with the same initials updates your existing copies. When you re-import only to pick
up code changes, add `--keep-credentials`. Without it, the import asks the Slack question again, and
answering N replaces saved credentials with `disabled`.

## Tests

```bash
cd orchestrate
pytest tests -q                                               # tools and import helper, no Orchestrate needed
INITIALS=sj bash tests/late_order_cases/run_agent_cases.sh    # 8 cases against your imported late order agent
powershell -ExecutionPolicy Bypass -File tests/late_order_cases/run_agent_cases.ps1 sj   # the same, on Windows
```

## Safety

- The agents send every email to the lab inbox, never to the customer address (`send_email_gmail` itself
  sends wherever it's told). The demo customers have fictional `.example` addresses, and each email names the intended
  recipient at the top.
- Secrets are stored only in the Orchestrate connections. The scripts never print them; they show as `****`.
