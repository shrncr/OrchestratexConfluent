"""escalate_to_human: kept in its own file so only this tool is bound to the Slack connection
(`orchestrate tools import ... --app-id slack_webhook`; the import scripts add your initials,
e.g. slack_webhook_sj).

Slack is optional. The webhook URL comes from the key_value connection named by SLACK_APP_ID
(key: webhook_url). Anything other than an https://hooks.slack.com/ URL, including the
default value "disabled", skips the post. Any failure is swallowed: the case is still
created and slack_notified is false.
"""

import logging

from ibm_watsonx_orchestrate.agent_builder.connections import ConnectionType, ExpectedCredentials
from ibm_watsonx_orchestrate.agent_builder.tools import tool, ToolPermission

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
    # calls sys.exit(1) in its constructor. Slack must never break the escalation.
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        logger.warning("Slack notification skipped: %r", exc)
        return False, f"error: {exc!r}"


@tool(
    permission=ToolPermission.READ_WRITE,
    expected_credentials=[ExpectedCredentials(app_id=SLACK_APP_ID, type=ConnectionType.KEY_VALUE)],
)
def escalate_to_human(order_id: int, summary: str, recommendation: str) -> dict:
    """Hand the order to a human instead of acting.

    Call when ANY escalation rule applies or a tool returns an error. Do not expedite,
    credit or email when escalating.

    Args:
        order_id: The order's order_id.
        summary: Which escalation rule triggered and the key facts of the order.
        recommendation: The action you would have proposed (warehouse and cost, or credit amount).

    Returns:
        case_id, order_id, slack_notified (bool) and slack_detail (Slack's response or the error).
    """
    try:
        order_id = int(order_id)
    except (TypeError, ValueError):
        return {"error": f"invalid order_id: {order_id!r}"}
    case_id = f"ESC-{order_id}"
    logger.info("escalation %s: %s | recommendation: %s", case_id, summary, recommendation)
    print(f"[escalate_to_human] {case_id}\nSummary: {summary}\nRecommendation: {recommendation}")
    text = (
        f":rotating_light: Late order {order_id} escalated ({case_id})\n"
        f"*Summary:* {summary}\n*Recommendation:* {recommendation}"
    )
    notified, slack_detail = _notify_slack(text)
    return {
        "case_id": case_id,
        "order_id": order_id,
        "slack_notified": notified,
        "slack_detail": slack_detail,
    }
