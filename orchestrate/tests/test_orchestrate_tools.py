"""Tests for the Orchestrate tools and the import helper. Run from orchestrate/: `pytest tests -q`.

Calling a PythonTool returns a ToolResponse wrapper; `call()` unwraps its content.
"""

import json
import re
import shutil
import smtplib
import sys
import types
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import import_assets  # noqa: E402
from store_tools import format_timestamp, get_store_account, get_store_product  # noqa: E402
from rep_alert_tool import notify_sales_rep  # noqa: E402

AGENTS = ["cart_reminder_agent", "order_placed_agent", "late_order_resolution_agent"]


def call(tool, *args, **kwargs):
    result = tool(*args, **kwargs)
    return getattr(result, "content", result)


# ------------------------------------------------------------------ store_tools
def test_get_store_account_known_and_case_insensitive():
    acct = call(get_store_account, "acc-10021")
    assert acct["company_name"] == "Halvorsen Freight Systems"
    assert acct["account_tier"] == "Strategic"
    assert acct["rep_email"] == "dana.whitlock@stubstech.example"


def test_get_store_account_unknown():
    assert "error" in call(get_store_account, "ACC-99999")


def test_get_store_product():
    assert call(get_store_product, "srv-ks2")["name"] == "Keystone 2U Dual-Socket Server"
    assert "error" in call(get_store_product, "SKU-LAPTOP-14")


@pytest.mark.parametrize("value", ["1797521024512", 1797521024512, "2026-12-17T15:23:44Z", "2026-12-17T10:23:44-05:00"])
def test_format_timestamp_accepts_epoch_ms_and_iso(value):
    out = call(format_timestamp, value)
    assert out["iso_utc"] == "2026-12-17T15:23:44Z"
    assert out["readable"] == "Thursday, December 17, 2026"


def test_format_timestamp_rejects_garbage():
    assert "error" in call(format_timestamp, "next tuesday")


def test_notify_sales_rep_validates_and_logs():
    assert "error" in call(notify_sales_rep, "nobody", "ACC-10021", 45000, "m")
    assert "error" in call(notify_sales_rep, "dana.whitlock@stubstech.example", "ACC-10021", "lots", "m")
    ok = call(notify_sales_rep, "dana.whitlock@stubstech.example", "ACC-10021", 45000, "Call Priya.")
    assert ok["status"] == "logged" and ok["alert_id"].startswith("ALERT-")
    assert ok["slack_notified"] is False and ok["slack_detail"]  # no connection here: logged, not posted


def _fake_slack(monkeypatch, webhook_url, post):
    run_pkg = sys.modules.get("ibm_watsonx_orchestrate.run")
    fake = types.SimpleNamespace(key_value=lambda app_id: {"webhook_url": webhook_url})
    monkeypatch.setitem(sys.modules, "ibm_watsonx_orchestrate.run.connections", fake)
    if run_pkg is not None:
        monkeypatch.setattr(run_pkg, "connections", fake, raising=False)
    monkeypatch.setitem(sys.modules, "requests", types.SimpleNamespace(post=post))


def test_notify_sales_rep_posts_to_slack(monkeypatch):
    posted = []

    def fake_post(url, json=None, timeout=None):
        posted.append((url, json))
        return types.SimpleNamespace(status_code=200, text="ok")

    _fake_slack(monkeypatch, "https://hooks.slack.com/services/T/B/X", fake_post)
    ok = call(notify_sales_rep, "dana.whitlock@stubstech.example", "ACC-10021", 41800, "Halvorsen ordered 2 servers.")
    assert ok["status"] == "logged" and ok["slack_notified"] is True
    text = posted[0][1]["text"]
    assert "dana.whitlock@stubstech.example" in text and "$41,800.00" in text and "Halvorsen ordered 2 servers." in text


def test_notify_sales_rep_slack_disabled_or_failing_still_logs(monkeypatch):
    posted = []
    _fake_slack(monkeypatch, "disabled", lambda *a, **k: posted.append(a))
    assert call(notify_sales_rep, "dana.whitlock@stubstech.example", "ACC-10021", 1, "m")["slack_notified"] is False
    assert posted == []

    def boom(*a, **k):
        raise ConnectionError("network down")

    _fake_slack(monkeypatch, "https://hooks.slack.com/services/T/B/X", boom)
    out = call(notify_sales_rep, "dana.whitlock@stubstech.example", "ACC-10021", 1, "m")
    assert out["status"] == "logged" and out["slack_notified"] is False and "network down" in out["slack_detail"]


# ------------------------------------------------------------------ agents and import helper
def test_sample_events_reference_known_accounts_and_skus():
    for f in (ROOT / "agents").glob("*.sample_event.json"):
        event = json.loads(f.read_text(encoding="utf-8"))
        account = event.get("account_id") or event.get("customer_id")
        assert "error" not in call(get_store_account, account), f.name
        if "sku" in event:
            assert "error" not in call(get_store_product, event["sku"]), f.name


@pytest.mark.parametrize("agent", AGENTS)
def test_rename_covers_tools_list_and_instructions(agent):
    spec = yaml.safe_load((ROOT / "agents" / f"{agent}.yaml").read_text(encoding="utf-8"))
    names = [n for f in (ROOT / "tools").glob("*.py") for n in import_assets.tool_names(f)]
    assert set(spec["tools"]) <= set(names), "agent uses a tool that is not defined in tools/"
    names = [n for f in (ROOT / "tools").glob("*.py") if not import_assets.is_verbatim(f)
             for n in import_assets.tool_names(f)]
    tool_renames = {n: f"{n}_sj" for n in names}
    renamed = import_assets.rename_agent(spec, "sj", tool_renames, {spec["name"]: spec["name"] + "_sj"})
    assert renamed["name"] == f"{agent}_sj"
    assert renamed["display_name"].endswith("(SJ)")
    assert all(t.endswith("_sj") for t in renamed["tools"])
    for old in names:  # \bname\b does not match inside name_sj, so any hit is an unrenamed reference
        assert not re.search(rf"\b{old}\b", renamed["instructions"]), old


def test_every_connection_used_by_a_tool_has_prompts():
    for f in (ROOT / "tools").glob("*.py"):
        for base in import_assets.connections_of(f, "sj"):
            assert base in import_assets.CONNECTIONS or base in import_assets.EXISTING_CONNECTIONS, f"{f.name} uses {base}"


def test_dry_run_wires_the_gmail_tool_and_the_lab_inbox(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["import_assets.py", "--initials", "zzt", "--dry-run", "--lab-inbox", "me@gmail.com",
                                      "--google-connection", "google_ibm_184bdbd3"])
    try:
        import_assets.main()
        built = ROOT / "build" / "zzt"
        source = (built / "tools" / "gmail_tool.py").read_text(encoding="utf-8")
        assert 'GOOGLE_APP_ID = "google_ibm_184bdbd3"' in source and "def send_email_gmail_zzt(" in source
        for agent in AGENTS:
            spec = yaml.safe_load((built / "agents" / f"{agent}.yaml").read_text(encoding="utf-8"))
            assert "send_email_gmail_zzt" in spec["tools"] and "send_email_gmail_zzt" in spec["instructions"]
            assert "me@gmail.com" in spec["instructions"] and "{{" not in spec["instructions"]
    finally:
        shutil.rmtree(ROOT / "build" / "zzt", ignore_errors=True)


@pytest.mark.parametrize("agent", AGENTS)
def test_agents_send_to_the_lab_inbox_not_the_customer(agent):
    text = (ROOT / "agents" / f"{agent}.yaml").read_text(encoding="utf-8")
    assert "send_email_gmail" in yaml.safe_load(text)["tools"]
    assert import_assets.LAB_INBOX_PLACEHOLDER in text and re.search(r"never\s+send\s+to", text)
    assert re.search(r"\bto\s*[:=]\s*\{\{LAB_INBOX\}\}", text), "recipient must be the lab inbox"
    assert "subject" in text and "body" in text and "NOT_AVAILABLE" in text
    spec = yaml.safe_load(text)
    renamed = import_assets.rename_agent(spec, "sj", {}, {spec["name"]: "x_sj"}, lab_inbox="me@gmail.com")
    assert "me@gmail.com" in renamed["instructions"] and "{{LAB_INBOX}}" not in renamed["instructions"]


def test_rename_suffixes_the_slack_connection():
    source = (ROOT / "tools" / "escalation_tool.py").read_text(encoding="utf-8")
    assert import_assets.app_ids(ROOT / "tools" / "escalation_tool.py") == {"SLACK_APP_ID": "slack_webhook"}
    out = import_assets.rename_tools_in_source(source, {"escalate_to_human": "escalate_to_human_sj"},
                                               {"SLACK_APP_ID": "slack_webhook_sj"})
    assert 'SLACK_APP_ID = "slack_webhook_sj"' in out and "def escalate_to_human_sj(" in out


def test_disabled_credentials_need_no_prompt():
    values, enabled = import_assets.ask_credentials("slack_webhook", "disabled")
    assert not enabled and values == {"webhook_url": "disabled"}


def test_gmail_tool_uses_the_existing_google_connection():
    f = ROOT / "tools" / "gmail_tool.py"
    assert import_assets.app_ids(f) == {"GOOGLE_APP_ID": "google"}
    assert "google" in import_assets.EXISTING_CONNECTIONS and "google" not in import_assets.CONNECTIONS
    # the real app id, without initials (the connection is shared)
    assert import_assets.connections_of(f, "sj", {"google": "google_ibm_184bdbd3"}) == {
        "google": ("google_ibm_184bdbd3", "GOOGLE_APP_ID")}
    assert not (ROOT / "catalog_tools.yaml").exists()


def test_credential_prompts_slack(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    monkeypatch.setattr(import_assets.getpass, "getpass", lambda prompt="": "https://hooks.slack.com/services/T/B/X")
    values, enabled = import_assets.ask_credentials("slack_webhook", "ask")
    assert enabled and values == {"webhook_url": "https://hooks.slack.com/services/T/B/X"}
    assert import_assets.secret_keys("slack_webhook") == ["webhook_url"]


def test_credential_prompts_reject_a_non_slack_webhook(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    monkeypatch.setattr(import_assets.getpass, "getpass", lambda prompt="": "https://example.org/hook")
    with pytest.raises(SystemExit):
        import_assets.ask_credentials("slack_webhook", "ask")


def test_secrets_are_masked_in_printed_commands():
    shown = import_assets._show(["orchestrate", "-e", "webhook_url=abcdabcdabcdabcd"], ["abcdabcdabcdabcd"])
    assert "abcdabcdabcdabcd" not in shown and "****" in shown


def test_skipped_credentials_never_overwrite_an_existing_connection(monkeypatch):
    commands = []

    def fake_run(cmd, dry_run, secrets=None, allow_exists=False):
        commands.append(cmd)
        return allow_exists  # "connections add" reports that the connection already exists

    monkeypatch.setattr(import_assets, "run", fake_run)
    import_assets.setup_connection("slack_webhook_sj", "key_value", {"webhook_url": "disabled"}, ["webhook_url"],
                                   dry_run=False, enabled=False)
    assert commands == [["orchestrate", "connections", "add", "-a", "slack_webhook_sj"]]

    commands.clear()  # entered credentials do update an existing connection
    import_assets.setup_connection("slack_webhook_sj", "key_value", {"webhook_url": "https://hooks.slack.com/x"},
                                   ["webhook_url"], dry_run=False, enabled=True)
    assert any(c[:3] == ["orchestrate", "connections", "set-credentials"] and "-e" in c for c in commands)



def test_get_store_account_splits_the_contact_name():
    acct = call(get_store_account, "ACC-10021")
    assert (acct["contact_first_name"], acct["contact_last_name"]) == ("Priya", "Raman")


CART = yaml.safe_load((ROOT / "agents" / "cart_reminder_agent.yaml").read_text(encoding="utf-8"))


def test_cart_reminder_uses_no_hubspot():
    assert "hubspot" not in (ROOT / "agents" / "cart_reminder_agent.yaml").read_text(encoding="utf-8").lower()


# What `orchestrate connections list -v` shows in a shared environment (one entry per app id and environment).
def _conn(app_id, env, scheme=None):
    return {"app_id": app_id, "environment": env, "security_scheme": scheme}


ENV_CONNECTIONS = [
    _conn("google_ibm_184bdbd3", "draft"), _conn("google_ibm_184bdbd3", "live"),
    _conn("google_oauth2_auth_code_ibm_184bdbd3", "draft", "oauth2"),       # deprecated
    _conn("google_key_value_ibm_184bdbd3", "draft", "key_value_creds"),     # deprecated
    _conn("gmail_svh", "draft", "key_value_creds"), _conn("google_maps", "draft", "key_value_creds"),
    _conn("slack_webhook_sj", "draft", "key_value_creds"),
]


def test_parse_connections_reads_verbose_output():
    out = 'log line\n[\n  {"app_id": "google_ibm_184bdbd3", "environment": "draft", "security_scheme": null}\n]\n'
    assert import_assets.parse_connections(out) == [
        {"app_id": "google_ibm_184bdbd3", "environment": "draft", "security_scheme": None}]
    assert import_assets.parse_connections("nothing") is None


def test_the_google_connection_is_found_and_only_unconfigured_envs_are_configured(monkeypatch):
    assert import_assets.matching_connections("google", ENV_CONNECTIONS) == ["google_ibm_184bdbd3"]
    assert import_assets.resolve_existing_connection("google", None, ENV_CONNECTIONS) == "google_ibm_184bdbd3"
    assert import_assets.resolve_existing_connection("google", None, ENV_CONNECTIONS[2:]) is None
    assert import_assets.resolve_existing_connection("google", "google_ibm_abc", None) == "google_ibm_abc"
    with pytest.raises(SystemExit):  # several, none chosen
        import_assets.resolve_existing_connection("google", None, ENV_CONNECTIONS + [_conn("google_ibm_99999999", "draft")])
    with pytest.raises(SystemExit):  # chosen one doesn't exist
        import_assets.resolve_existing_connection("google", "google_ibm_nope", ENV_CONNECTIONS)

    commands = []
    monkeypatch.setattr(import_assets, "run", lambda cmd, dry_run, *a, **k: commands.append(cmd))
    import_assets.configure_existing_connection("google", "google_ibm_184bdbd3", set(), "team", dry_run=False)
    assert commands == [["orchestrate", "connections", "configure", "-a", "google_ibm_184bdbd3", "--env", env,
                         "--type", "team", "--kind", "oauth_auth_code_flow"] for env in ("draft", "live")]
    commands.clear()  # an existing configuration is never touched (it would lose its credentials)
    import_assets.configure_existing_connection("google", "google_ibm_184bdbd3", {"draft", "live"}, "team", dry_run=False)
    assert commands == []


def test_without_a_google_connection_the_email_is_skipped():
    spec = yaml.safe_load((ROOT / "agents" / "order_placed_agent.yaml").read_text(encoding="utf-8"))
    out = import_assets.rename_agent(spec, "sj", {"send_email_gmail": import_assets.NOT_AVAILABLE}, {spec["name"]: "x_sj"},
                                     "me@gmail.com")
    assert "send_email_gmail" not in out["tools"] and import_assets.NOT_AVAILABLE not in out["tools"]
    assert "Send one email with NOT_AVAILABLE" in out["instructions"]


# ------------------------------------------------------------------ gmail_tool
from gmail_tool import build_raw_message, send_email_gmail  # noqa: E402


def test_gmail_message_is_base64url_rfc822():
    import base64
    raw = build_raw_message("me@gmail.com", "Order 1 confirmed", "Hi Priya,\n\nThanks.")
    text = base64.urlsafe_b64decode(raw).decode("utf-8")
    assert "To: me@gmail.com" in text and "Subject: Order 1 confirmed" in text and "Hi Priya," in text


@pytest.mark.parametrize("to,subject,body", [
    ("not-an-address", "s", "b"), ("a@x.com, b@x.com", "s", "b"), ("a@x.com", "", "b"),
    ("a@x.com", "two\nlines", "b"), ("a@x.com", "s", "  "),
])
def test_gmail_tool_rejects_bad_input_without_calling_gmail(to, subject, body):
    assert "error" in call(send_email_gmail, to, subject, body)
