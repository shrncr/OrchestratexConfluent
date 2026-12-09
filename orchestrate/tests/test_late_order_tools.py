"""Deterministic tests for the tool layer. Run from the project root: `pytest tests -q`.

Calling a PythonTool returns a ToolResponse wrapper; `call()` unwraps its content.
"""

import json
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import escalation_tool  # noqa: E402
import late_order_tools  # noqa: E402
from late_order_tools import (  # noqa: E402
    _parse_ts,
    check_alternate_inventory,
    expedite_shipment,
    get_customer_profile,
    issue_credit,
    normalize_order_times,
)
from escalation_tool import escalate_to_human  # noqa: E402

CASES_DIR = ROOT / "tests" / "late_order_cases"
PAYLOADS = CASES_DIR / "payloads"
EXPECTED = json.loads((CASES_DIR / "expected.json").read_text(encoding="utf-8"))
CASES = sorted(EXPECTED)


def call(tool, *args, **kwargs):
    result = tool(*args, **kwargs)
    return getattr(result, "content", result)


def load(case):
    return json.loads((PAYLOADS / f"{case}.json").read_text(encoding="utf-8"))


def reference_policy(order):
    """The agent's procedure (PLAN section 3), run deterministically against the tools.

    Returns the expected final JSON (without reasoning), the write tool called and the
    recommendation text an escalation would carry.
    """
    times = call(normalize_order_times, order["detected_at"], order["promised_delivery_at"], order["estimated_delivery_at"])
    profile = call(get_customer_profile, order["customer_id"])
    inventory = call(
        check_alternate_inventory, order["sku"], order["warehouse_id"], order["quantity"],
        order["order_value"], times["detected_at"], times["promised_delivery_at"],
    )
    tool_error = any("error" in r for r in (times, profile, inventory))

    rec = None if "error" in inventory else inventory["recommended_option"]
    credit = None if "error" in profile else round(order["order_value"] * profile["credit_rate"], 2)
    proposed = "EXPEDITE" if rec else "NOTIFY"
    recommendation = (
        f"expedite from {rec['warehouse_id']} for {rec['expedite_cost']:.2f}" if rec
        else f"notify with credit {credit:.2f}" if credit is not None else "unknown"
    )

    escalate = (
        order["priority"] == "HIGH"
        or (not tool_error and profile["tier"] == "Platinum" and order["hours_late"] > 48)
        or (proposed == "NOTIFY" and credit is not None and credit > 500)
        or tool_error
    )
    result = {"order_id": order["order_id"], "credit_amount": 0.0, "new_eta": times["estimated_delivery_at"]}
    if escalate:
        out = call(escalate_to_human, order["order_id"], "rule triggered", recommendation)
        assert out["case_id"] == f"ESC-{order['order_id']}"
        result.update(status="ESCALATED", action="ESCALATE")
        writes = ["escalate_to_human"]
    elif proposed == "EXPEDITE":
        out = call(expedite_shipment, order["order_id"], rec["warehouse_id"], order["sku"], times["detected_at"])
        result.update(status="RESOLVED", action="EXPEDITE", new_eta=out["new_eta"])
        writes = ["expedite_shipment"]
    else:
        writes = []
        if credit > 0:
            out = call(issue_credit, order["order_id"], credit, "Late delivery")
            result.update(credit_amount=out["amount"])
            writes.append("issue_credit")
        writes.append("send_email_gmail")  # the email itself is tested in test_orchestrate_tools.py
        result.update(status="RESOLVED", action="NOTIFY_WITH_CREDIT" if credit > 0 else "NOTIFY_ONLY")
    return result, writes, recommendation


# --------------------------------------------------------------------------------------
# Timestamps
# --------------------------------------------------------------------------------------

REF = datetime(2026, 12, 7, 14, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("value", [
    "1796652000000", 1796652000000, "2026-12-07T14:00:00Z", "2026-12-07T14:00:00z",
    "2026-12-07T09:00:00-05:00", "2026-12-07T14:00:00+00:00", "2026-12-07T14:00:00",
    " 2026-12-07T14:00:00Z ",
])
def test_parse_ts_formats(value):
    assert _parse_ts(value) == REF


@pytest.mark.parametrize("value", [None, "", "yesterday", "2026-13-40T00:00:00Z", True])
def test_parse_ts_rejects(value):
    with pytest.raises(ValueError):
        _parse_ts(value)


def test_normalize_epoch_ms():
    out = call(normalize_order_times, "1796652000000", "1796760000000", "1796868000000")
    assert out == {
        "detected_at": "2026-12-07T14:00:00Z",
        "promised_delivery_at": "2026-12-08T20:00:00Z",
        "estimated_delivery_at": "2026-12-10T02:00:00Z",
        "hours_until_promised": 30.0,
    }


def test_normalize_mixed_formats():
    out = call(normalize_order_times, "2026-12-07T09:00:00-05:00", "2026-12-09T18:00:00Z", "1796932800000")
    assert out["detected_at"] == "2026-12-07T14:00:00Z"
    assert out["estimated_delivery_at"] == "2026-12-10T20:00:00Z"
    assert out["hours_until_promised"] == 52.0


def test_normalize_error():
    assert "error" in call(normalize_order_times, "garbage", "2026-12-09T18:00:00Z", "2026-12-09T18:00:00Z")


# --------------------------------------------------------------------------------------
# Customer profile
# --------------------------------------------------------------------------------------

@pytest.mark.parametrize("cid,tier,rate", [
    ("CUST-1001", "Platinum", 0.10), ("CUST-1002", "Gold", 0.05), ("CUST-1003", "Standard", 0.0),
])
def test_customer_profile(cid, tier, rate):
    out = call(get_customer_profile, cid)
    assert out["tier"] == tier and out["credit_rate"] == rate
    assert out["email"].endswith("example.com")


def test_all_customer_emails_use_example_domain():
    assert all(c["email"].endswith((".example.com", "@example.com", ".example"))
               for c in late_order_tools.CUSTOMERS.values())


@pytest.mark.parametrize("cid,tier", [
    ("ACC-10021", "Platinum"), ("ACC-10034", "Platinum"),  # store Strategic
    ("ACC-10058", "Gold"), ("ACC-10077", "Gold"),          # store Growth
    ("ACC-10093", "Standard"),
])
def test_store_accounts_map_to_agent_tiers(cid, tier):
    assert call(get_customer_profile, cid)["tier"] == tier


def test_every_shipped_store_sku_is_known():
    shipped = ["SRV-KS1", "SRV-KS2", "SRV-KS4", "STO-VLH", "STO-VLF", "NET-TW24", "NET-TW48",
               "LAP-RB25", "LAP-RB50", "GPU-FG1", "GPU-FG4"]
    for sku in shipped:
        out = call(check_alternate_inventory, sku, "WH-COLUMBUS", 1, 50000, "2026-12-07T14:00:00Z", "2026-12-20T18:00:00Z")
        assert "error" not in out, sku


def test_store_switch_order_can_be_expedited():
    # a delayed Tidewire 24-port switch (ships from WH-RENO) has cheap stock in WH-TAMPA and WH-DALLAS
    out = call(check_alternate_inventory, "NET-TW24", "WH-RENO", 1, 3150, "2026-12-07T14:00:00Z", "2026-12-12T18:00:00Z")
    assert out["recommended_option"]["warehouse_id"] == "WH-TAMPA"


def test_unknown_customer():
    assert "error" in call(get_customer_profile, "CUST-9999")


# --------------------------------------------------------------------------------------
# Inventory
# --------------------------------------------------------------------------------------

@pytest.mark.parametrize("case", CASES)
def test_recommended_option_per_case(case):
    order = load(case)
    out = call(check_alternate_inventory, order["sku"], order["warehouse_id"], order["quantity"],
               order["order_value"], order["detected_at"], order["promised_delivery_at"])
    rec = out["recommended_option"]
    assert (rec["warehouse_id"] if rec else None) == EXPECTED[case]["recommended_warehouse"]
    assert all(o["warehouse_id"] != order["warehouse_id"] for o in out["options"])


def test_tc1_options():
    order = load("tc1_expedite")
    out = call(check_alternate_inventory, order["sku"], order["warehouse_id"], 1, 1499.0,
               order["detected_at"], order["promised_delivery_at"])
    by_wh = {o["warehouse_id"]: o for o in out["options"]}
    assert set(by_wh) == {"WH-TAMPA", "WH-DALLAS", "WH-COLUMBUS"}
    assert by_wh["WH-TAMPA"]["eligible"] and by_wh["WH-DALLAS"]["eligible"]
    assert not by_wh["WH-COLUMBUS"]["meets_promised_date"]
    assert out["recommended_option"]["expedite_cost"] == 70.0


def test_tc2_over_budget():
    out = call(check_alternate_inventory, "SKU-MONITOR-27", "WH-TAMPA", 2, 698.0,
               "2026-12-07T14:00:00Z", "2026-12-09T18:00:00Z")
    for o in out["options"]:
        assert o["meets_promised_date"] and not o["eligible"]
        assert "budget" in o["ineligible_reason"]
    assert {o["warehouse_id"]: o["cost_pct_of_order_value"] for o in out["options"]} == {"WH-DALLAS": 25.79, "WH-RENO": 20.06}


def test_tc6_insufficient_stock():
    out = call(check_alternate_inventory, "SKU-MONITOR-27", "WH-RENO", 20, 6980.0,
               "2026-12-07T14:00:00Z", "2026-12-09T18:00:00Z")
    (dallas,) = out["options"]
    assert dallas["warehouse_id"] == "WH-DALLAS" and not dallas["eligible"]
    assert dallas["ineligible_reason"].startswith("insufficient stock")


def test_out_of_stock_everywhere():
    out = call(check_alternate_inventory, "SKU-DOCK-USB4", "WH-COLUMBUS", 3, 747.0,
               "1796652000000", "1796760000000")
    assert out["options"] == [] and out["recommended_option"] is None


def test_budget_boundary_is_strict():
    # 70.00 is exactly 10% of 700.00, so it is not under budget.
    out = call(check_alternate_inventory, "SKU-LAPTOP-14", "WH-TAMPA", 1, 700.0,
               "2026-12-07T14:00:00Z", "2026-12-09T18:00:00Z")
    dallas = next(o for o in out["options"] if o["warehouse_id"] == "WH-DALLAS")
    assert not dallas["eligible"]


def test_tie_break_on_ship_days(monkeypatch):
    monkeypatch.setitem(late_order_tools.INVENTORY, "SKU-TIE", {"WH-TAMPA": (5, 2, 50.0), "WH-DALLAS": (5, 1, 50.0)})
    out = call(check_alternate_inventory, "SKU-TIE", "WH-RENO", 1, 1000.0,
               "2026-12-07T14:00:00Z", "2026-12-09T18:00:00Z")
    assert out["recommended_option"]["warehouse_id"] == "WH-DALLAS"


@pytest.mark.parametrize("args", [
    ("SKU-NOPE", "WH-RENO", 1, 100.0, "2026-12-07T14:00:00Z", "2026-12-09T18:00:00Z"),
    ("SKU-LAPTOP-14", "WH-RENO", 0, 100.0, "2026-12-07T14:00:00Z", "2026-12-09T18:00:00Z"),
    ("SKU-LAPTOP-14", "WH-RENO", 1, 0, "2026-12-07T14:00:00Z", "2026-12-09T18:00:00Z"),
    ("SKU-LAPTOP-14", "WH-RENO", 1, 100.0, "bad", "2026-12-09T18:00:00Z"),
])
def test_inventory_errors(args):
    assert "error" in call(check_alternate_inventory, *args)


# --------------------------------------------------------------------------------------
# Write tools
# --------------------------------------------------------------------------------------

def test_expedite_shipment():
    out = call(expedite_shipment, 50001, "WH-DALLAS", "SKU-LAPTOP-14", "1796652000000")
    assert out == {"expedite_id": "EXP-50001-WH-DALLAS", "order_id": 50001, "from_warehouse": "WH-DALLAS",
                   "new_eta": "2026-12-09T14:00:00Z", "cost": 70.0}


@pytest.mark.parametrize("wh,sku", [("WH-RENO", "SKU-LAPTOP-14"), ("WH-MARS", "SKU-LAPTOP-14"), ("WH-DALLAS", "SKU-NOPE")])
def test_expedite_errors(wh, sku):
    assert "error" in call(expedite_shipment, 50001, wh, sku, "2026-12-07T14:00:00Z")


@pytest.mark.parametrize("amount", [34.90, 0.01, 500, "74.70"])
def test_issue_credit_ok(amount):
    out = call(issue_credit, 50002, amount, "Late delivery")
    assert out["credit_id"] == "CR-50002" and out["amount"] == round(float(amount), 2)


@pytest.mark.parametrize("amount", [0, -5, 500.01, 698.0, "abc"])
def test_issue_credit_guard_rail(amount):
    assert "error" in call(issue_credit, 50006, amount, "Late delivery")




# --------------------------------------------------------------------------------------
# Escalation and optional Slack
# --------------------------------------------------------------------------------------

def _fake_connections(monkeypatch, value):
    run_pkg = sys.modules.get("ibm_watsonx_orchestrate.run")
    fake = types.SimpleNamespace(key_value=lambda app_id: value)
    monkeypatch.setitem(sys.modules, "ibm_watsonx_orchestrate.run.connections", fake)
    if run_pkg is not None:
        monkeypatch.setattr(run_pkg, "connections", fake, raising=False)


def test_escalate_without_connection():
    out = call(escalate_to_human, 50008, "Unknown customer", "expedite from WH-DALLAS")
    assert out["case_id"] == "ESC-50008" and out["order_id"] == 50008
    assert out["slack_notified"] is False and out["slack_detail"]


def test_escalate_slack_disabled(monkeypatch):
    _fake_connections(monkeypatch, {"webhook_url": "disabled"})
    posted = []
    monkeypatch.setitem(sys.modules, "requests", types.SimpleNamespace(post=lambda *a, **k: posted.append(a)))
    assert call(escalate_to_human, 50005, "s", "r")["slack_notified"] is False
    assert posted == []


def test_escalate_slack_enabled(monkeypatch):
    _fake_connections(monkeypatch, {"webhook_url": "https://hooks.slack.com/services/T/B/X"})
    posted = []

    def fake_post(url, json=None, timeout=None):
        posted.append((url, json, timeout))
        return types.SimpleNamespace(status_code=200, text="ok")

    monkeypatch.setitem(sys.modules, "requests", types.SimpleNamespace(post=fake_post))
    assert call(escalate_to_human, 50005, "Priority HIGH", "expedite from WH-DALLAS")["slack_notified"] is True
    assert posted[0][2] == 5 and "50005" in posted[0][1]["text"]


def test_escalate_slack_failure_is_swallowed(monkeypatch):
    _fake_connections(monkeypatch, {"webhook_url": "https://hooks.slack.com/services/T/B/X"})

    def boom(*a, **k):
        raise ConnectionError("network down")

    monkeypatch.setitem(sys.modules, "requests", types.SimpleNamespace(post=boom))
    assert call(escalate_to_human, 50005, "s", "r")["slack_notified"] is False


# --------------------------------------------------------------------------------------
# expected.json is consistent with the tools
# --------------------------------------------------------------------------------------

@pytest.mark.parametrize("case", CASES)
def test_reference_policy_matches_expected(case):
    result, writes, recommendation = reference_policy(load(case))
    exp = EXPECTED[case]
    assert result == exp["result"]
    assert set(exp["required_tools"]) <= set(writes)
    assert not set(exp["forbidden_tools"]) & set(writes)
    for needle in exp["trace_must_contain"]:
        assert needle in recommendation
