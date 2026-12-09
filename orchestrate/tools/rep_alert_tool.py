"""notify_sales_rep: alert the account's sales rep about an order or an abandoned cart, and post the alert
to Slack. Used by the order placed and cart reminder agents.

It is in its own file because it is bound to the Slack connection (`orchestrate tools import ...
--app-id slack_webhook`; the import scripts add your initials, e.g. slack_webhook_sj). That is the same
connection escalate_to_human uses (escalation_tool.py), so rep alerts and late-order escalations go to
the same Slack channel, and the import asks for the webhook only once.

Slack is optional. The webhook URL comes from the key_value connection named by SLACK_APP_ID (key:
webhook_url). Anything other than an https://hooks.slack.com/ URL, including the default value
"disabled", skips the post. Any Slack failure is swallowed: the alert is still logged and returned with
status "logged", and slack_notified says whether it reached Slack.

The reps are fictional (.example addresses), so the Slack message names the rep instead of messaging them.
"""

import hashlib
import logging

from ibm_watsonx_orchestrate.agent_builder.connections import ConnectionType, ExpectedCredentials
from ibm_watsonx_orchestrate.agent_builder.tools import ToolPermission, tool

logger = logging.getLogger(__name__)

SLACK_APP_ID = "slack_webhook"
SLACK_PREFIX = "https://hooks.slack.com/"


def _notify_slack(text: str) -> tuple[bool, str]:
    """Returns (posted_ok, detail). detail carries Slack's status and body for debugging."""
    try:
        from ibm_watsonx_orchestrate.run import connections

        import requests

        url = (connections.key_value(SLACK_APP_ID).get("webhook_url") or "").strip().strip('"\'')
        if not url.startswith(SLACK_PREFIX):
            return False, f"skipped: webhook_url is not a Slack URL ({url[:30]!r}...)"

        response = requests.post(url, json={"text": text}, timeout=5)
        # Slack puts the error name (invalid_payload, no_service, ...) in the body.
        detail = f"HTTP {response.status_code}: {response.text[:200]}"
        if response.status_code != 200:
            logger.warning("Slack notification failed: %s", detail)
        return response.status_code == 200, detail
    # SystemExit too: the ADK's BadRequest (raised when the connection has no credentials)
    # calls sys.exit(1) in its constructor. Slack must never break the alert.
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        logger.warning("Slack notification skipped: %r", exc)
        return False, f"error: {exc!r}"


@tool(
    permission=ToolPermission.READ_WRITE,
    expected_credentials=[ExpectedCredentials(app_id=SLACK_APP_ID, type=ConnectionType.KEY_VALUE)],
)
def notify_sales_rep(rep_email: str, account_id: str, value_usd: float, message: str) -> dict:
    """Alert the account's sales rep about an order or an abandoned cart. The alert is logged and posted
    to the team's Slack channel.

    Args:
        rep_email: The rep_email from get_store_account.
        account_id: The account id from the event.
        value_usd: The order value or cart value in USD, from the event.
        message: Two or three sentences for the rep: who, what, and one suggested next step.

    Returns:
        status ("logged"), alert_id, rep_email, account_id, slack_notified (bool) and slack_detail
        (Slack's response or the reason it was skipped), or {"error": ...} for invalid input.
    """
    rep_email = (rep_email or "").strip()
    if "@" not in rep_email:
        return {"error": f"invalid rep email: {rep_email!r}"}
    if not (message or "").strip():
        return {"error": "message is required"}
    try:
        value = float(value_usd)
    except (TypeError, ValueError):
        return {"error": f"value_usd must be a number, got {value_usd!r}"}
    alert_id = "ALERT-" + hashlib.sha1(f"{rep_email}|{account_id}|{value:.2f}|{message}".encode("utf-8")).hexdigest()[:8]
    logger.info("rep alert logged %s to=%s account=%s value=%.2f", alert_id, rep_email, account_id, value)
    print(f"[notify_sales_rep] {alert_id} to={rep_email} account={account_id} value=${value:,.2f}\n{message}")

    text = (
        f":bell: Sales rep alert for {rep_email} ({alert_id})\n"
        f"*Account:* {account_id}   *Value:* ${value:,.2f}\n"
        f"{message.strip()}"
    )
    notified, slack_detail = _notify_slack(text)
    return {"status": "logged", "alert_id": alert_id, "rep_email": rep_email, "account_id": account_id,
            "slack_notified": notified, "slack_detail": slack_detail}
