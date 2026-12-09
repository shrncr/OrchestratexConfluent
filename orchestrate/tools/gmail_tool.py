"""send_email_gmail: send one plain-text email through the Gmail API, signed in with the Google OAuth
connection that already exists in your Orchestrate environment.

That connection (app id google_ibm_<8 characters>, e.g. google_ibm_184bdbd3) is created when someone adds
a Google tool from the Orchestrate catalog and signs in to Google. The import scripts find it, configure it
for draft and live where it has no configuration yet, and replace GOOGLE_APP_ID below with its app id, so
this file never needs editing (pass --google-connection to pick one yourself).

It sends over HTTPS (gmail.googleapis.com), not SMTP: the Orchestrate tool runtime closes SMTP logins to
Gmail. The sender is the Google account signed in on the connection.

Errors are returned as {"error": "<message>"} and never raised, so the agents can follow their ERROR path.
"""

import base64
import logging
from email.message import EmailMessage

from ibm_watsonx_orchestrate.agent_builder.connections import ConnectionType, ExpectedCredentials
from ibm_watsonx_orchestrate.agent_builder.tools import ToolPermission, tool

logger = logging.getLogger(__name__)

GOOGLE_APP_ID = "google"  # replaced at import with your Google connection's app id, e.g. google_ibm_184bdbd3
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


def build_raw_message(to: str, subject: str, body: str) -> str:
    """The email as Gmail's API wants it: an RFC 822 message, base64url encoded. Raises ValueError on bad input."""
    to = (to or "").strip()
    subject = (subject or "").strip()
    if "@" not in to or any(c in to for c in " ,;\r\n"):
        raise ValueError(f"invalid recipient: {to!r} (give exactly one email address)")
    if not subject:
        raise ValueError("subject is required")
    if "\r" in subject or "\n" in subject:
        raise ValueError("subject must be a single line")
    if not (body or "").strip():
        raise ValueError("body is required")
    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")


@tool(
    permission=ToolPermission.READ_WRITE,
    expected_credentials=[ExpectedCredentials(app_id=GOOGLE_APP_ID, type=ConnectionType.OAUTH2_AUTH_CODE)],
)
def send_email_gmail(to: str, subject: str, body: str) -> dict:
    """Send one plain-text email from the connected Google (Gmail) account.

    Args:
        to: The recipient's email address (exactly one address).
        subject: The subject line (one line).
        body: The message, plain text. Use line breaks for paragraphs.

    Returns:
        status ("sent"), message_id and to, or {"error": ...} if the input is invalid or Gmail
        refuses the message.
    """
    try:
        raw = build_raw_message(to, subject, body)
    except ValueError as exc:
        return {"error": str(exc)}

    try:
        import requests
        from ibm_watsonx_orchestrate.run import connections

        token = connections.oauth2_auth_code(GOOGLE_APP_ID).access_token
        response = requests.post(GMAIL_SEND_URL, headers={"Authorization": f"Bearer {token}"},
                                 json={"raw": raw}, timeout=20)
    # SystemExit too: the ADK's BadRequest (raised when the connection has no credentials or the wrong
    # type) calls sys.exit(1) in its constructor.
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        logger.warning("Gmail send failed before reaching Gmail: %r", exc)
        return {"error": f"could not get a Google token or reach Gmail: {exc!r}. Is the Google connection "
                         f"signed in for this environment?"}

    if response.status_code != 200:
        # Gmail explains the problem in the body (invalid_grant, insufficientPermissions, ...).
        logger.warning("Gmail returned HTTP %s: %s", response.status_code, response.text[:300])
        return {"error": f"Gmail returned HTTP {response.status_code}: {response.text[:300]}"}
    try:
        message_id = response.json().get("id")
    except ValueError:
        message_id = None
    logger.info("email sent to %s (id %s)", to.strip(), message_id)
    return {"status": "sent", "message_id": message_id, "to": to.strip()}
