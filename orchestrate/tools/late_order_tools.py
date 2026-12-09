"""Tools for the Late Order Resolution Agent (trigger topic: logistics.orders.at-risk).

normalize_order_times, get_customer_profile, check_alternate_inventory, expedite_shipment and
issue_credit. The customer email goes through send_email_gmail (gmail_tool.py) and escalation through
escalate_to_human (escalation_tool.py), each in its own file because each is bound to a connection.

All tools return a dict. Errors are returned as {"error": "<message>"} and never raised,
so the agent can react to them (escalation rule 5d).

All data below is mock data. Companies and people are fictional and every email address uses a
reserved example domain. Two sets of customers and SKUs live side by side:
- the store's accounts (ACC-...) and SKUs (SRV-KS2, ...): what at-risk orders built from real store
  orders carry. Store tiers map to this agent's tiers: Strategic -> Platinum, Growth -> Gold,
  Standard -> Standard. Account data is copied from stubs-store/backend/app/catalog.py.
- the original CUST-... customers and SKU-... products used by the test cases TC1-TC8.
"""

import logging
from datetime import datetime, timedelta, timezone

from ibm_watsonx_orchestrate.agent_builder.tools import tool, ToolPermission

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------------------
# Mock data
# --------------------------------------------------------------------------------------

CREDIT_RATES = {"Platinum": 0.10, "Gold": 0.05, "Standard": 0.0}

CUSTOMERS = {
    "CUST-1001": {"name": "Harborview Medical Group", "email": "orders@harborview-medical.example.com", "tier": "Platinum", "account_manager": "Dana Whitfield"},
    "CUST-1002": {"name": "Northwind Analytics", "email": "procurement@northwind-analytics.example.com", "tier": "Gold", "account_manager": "Marcus Lee"},
    "CUST-1003": {"name": "Pinecrest Dental", "email": "office@pinecrest-dental.example.com", "tier": "Standard", "account_manager": "Priya Natarajan"},
    "CUST-1004": {"name": "Atlas Freight Partners", "email": "purchasing@atlas-freight.example.com", "tier": "Platinum", "account_manager": "Dana Whitfield"},
    "CUST-1005": {"name": "Bluebird Design Co.", "email": "studio@bluebird-design.example.com", "tier": "Gold", "account_manager": "Marcus Lee"},
    "CUST-1006": {"name": "Cedar Valley Schools", "email": "it-orders@cedar-valley-schools.example.com", "tier": "Standard", "account_manager": "Priya Natarajan"},
    "CUST-1007": {"name": "Summit Legal LLP", "email": "admin@summit-legal.example.com", "tier": "Gold", "account_manager": "Owen Brooks"},
    "CUST-1008": {"name": "Lakeside Coffee Roasters", "email": "hello@lakeside-coffee.example.com", "tier": "Standard", "account_manager": "Owen Brooks"},
    # Stubs Technology Supply store accounts (Strategic -> Platinum, Growth -> Gold, Standard -> Standard)
    "ACC-10021": {"name": "Halvorsen Freight Systems", "email": "priya.raman@halvorsenfreight.example", "tier": "Platinum", "account_manager": "Dana Whitlock"},
    "ACC-10034": {"name": "Brightwater Regional Health", "email": "m.oyelaran@brightwaterhealth.example", "tier": "Platinum", "account_manager": "Dana Whitlock"},
    "ACC-10058": {"name": "Copperline Credit Union", "email": "esokolova@copperlinecu.example", "tier": "Gold", "account_manager": "Theo Barrington"},
    "ACC-10077": {"name": "Meridian Ridge School District", "email": "jwhitaker@meridianridge-sd.example", "tier": "Gold", "account_manager": "Theo Barrington"},
    "ACC-10093": {"name": "Pellham Tool & Die", "email": "rosa@pellhamtool.example", "tier": "Standard", "account_manager": "Imani Castellanos"},
}

WAREHOUSES = ["WH-TAMPA", "WH-DALLAS", "WH-RENO", "WH-COLUMBUS"]

# sku -> warehouse -> (qty_available, ship_days, expedite_cost). Missing warehouse = no stock.
INVENTORY = {
    "SKU-LAPTOP-14": {
        "WH-TAMPA": (40, 1, 95.00),
        "WH-DALLAS": (25, 2, 70.00),
        "WH-COLUMBUS": (12, 3, 55.00),
    },
    "SKU-MONITOR-27": {
        "WH-DALLAS": (8, 1, 180.00),
        "WH-RENO": (15, 2, 140.00),
    },
    "SKU-DOCK-USB4": {},
    "SKU-HEADSET-PRO": {
        "WH-RENO": (60, 5, 30.00),
        "WH-COLUMBUS": (30, 4, 35.00),
    },
    # Stubs Technology Supply store SKUs. The store ships servers and storage from WH-COLUMBUS,
    # switches from WH-RENO, laptops from WH-TAMPA and workstations from WH-DALLAS, so the stock
    # below is the alternate stock elsewhere. Support plans (SVC-*) never ship.
    "SRV-KS1": {"WH-TAMPA": (4, 2, 180.00), "WH-DALLAS": (2, 3, 150.00)},
    "SRV-KS2": {"WH-DALLAS": (3, 2, 650.00), "WH-RENO": (5, 3, 520.00)},
    "SRV-KS4": {},                                          # no alternate stock: notify or escalate
    "STO-VLH": {"WH-DALLAS": (2, 3, 900.00)},
    "STO-VLF": {},
    "NET-TW24": {"WH-DALLAS": (20, 1, 45.00), "WH-TAMPA": (12, 2, 30.00)},
    "NET-TW48": {"WH-TAMPA": (6, 2, 260.00)},
    "LAP-RB25": {"WH-DALLAS": (2, 2, 1400.00)},
    "LAP-RB50": {"WH-COLUMBUS": (1, 4, 2600.00)},
    "GPU-FG1": {"WH-TAMPA": (5, 2, 300.00)},
    "GPU-FG4": {"WH-RENO": (2, 3, 700.00)},
}

EXPEDITE_BUDGET_PCT = 0.10
MAX_CREDIT = 500.00

# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------


def _parse_ts(value) -> datetime:
    """Parse epoch milliseconds (all digits) or ISO 8601 into an aware UTC datetime.

    A trailing Z is accepted, offsets are converted to UTC and a value without an offset
    is treated as UTC. Raises ValueError on anything else.
    """
    if value is None:
        raise ValueError("timestamp is missing")
    if isinstance(value, bool):
        raise ValueError(f"invalid timestamp: {value!r}")
    if isinstance(value, (int, float)):
        value = str(int(value))
    text = str(value).strip()
    if not text:
        raise ValueError("timestamp is empty")
    if text.isdigit():
        return datetime.fromtimestamp(int(text) / 1000, tz=timezone.utc)
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"invalid timestamp: {value!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------------------
# Tools
# --------------------------------------------------------------------------------------


@tool(permission=ToolPermission.READ_ONLY)
def normalize_order_times(detected_at: str, promised_delivery_at: str, estimated_delivery_at: str) -> dict:
    """Convert the order's three timestamps to ISO 8601 UTC. Call this FIRST on every run.

    Inputs may be epoch milliseconds (e.g. "1796652000000") or ISO strings; pass them
    exactly as received in the order.

    Args:
        detected_at: The order's detected_at value, exactly as received.
        promised_delivery_at: The order's promised_delivery_at value, exactly as received.
        estimated_delivery_at: The order's estimated_delivery_at value, exactly as received.

    Returns:
        detected_at, promised_delivery_at, estimated_delivery_at (ISO 8601 UTC, YYYY-MM-DDTHH:MM:SSZ)
        and hours_until_promised (float), or {"error": ...} if any value cannot be parsed.
    """
    try:
        detected = _parse_ts(detected_at)
        promised = _parse_ts(promised_delivery_at)
        estimated = _parse_ts(estimated_delivery_at)
    except ValueError as exc:
        return {"error": str(exc)}
    return {
        "detected_at": _iso(detected),
        "promised_delivery_at": _iso(promised),
        "estimated_delivery_at": _iso(estimated),
        "hours_until_promised": round((promised - detected).total_seconds() / 3600, 2),
    }


@tool(permission=ToolPermission.READ_ONLY)
def get_customer_profile(customer_id: str) -> dict:
    """Look up a customer's profile, loyalty tier and credit rate. Call once per order, before deciding any action.

    Args:
        customer_id: The order's customer_id, e.g. "ACC-10021" or "CUST-1002".

    Returns:
        customer_id, name, email, tier (Platinum|Gold|Standard), credit_rate (0.10|0.05|0.0)
        and account_manager. Returns {"error": ...} if the customer is unknown.
    """
    key = (customer_id or "").strip().upper()
    profile = CUSTOMERS.get(key)
    if profile is None:
        return {"error": f"unknown customer_id: {customer_id!r}"}
    return {
        "customer_id": key,
        "name": profile["name"],
        "email": profile["email"],
        "tier": profile["tier"],
        "credit_rate": CREDIT_RATES[profile["tier"]],
        "account_manager": profile["account_manager"],
    }


@tool(permission=ToolPermission.READ_ONLY)
def check_alternate_inventory(
    sku: str,
    exclude_warehouse: str,
    quantity: int,
    order_value: float,
    detected_at: str,
    promised_delivery_at: str,
) -> dict:
    """Find other warehouses that can ship this SKU and decide whether an expedite from each would meet the promised date within budget.

    Call once per order after get_customer_profile. An option is eligible only if it has
    enough stock, its projected delivery is on or before the promised date, and its
    expedite cost is under 10% of order_value.

    Args:
        sku: The order's sku, e.g. "SRV-KS2" or "SKU-LAPTOP-14".
        exclude_warehouse: The order's warehouse_id (the delayed origin), which is skipped.
        quantity: The order's quantity.
        order_value: The order's order_value.
        detected_at: The detected_at timestamp (normalized ISO value preferred).
        promised_delivery_at: The promised_delivery_at timestamp (normalized ISO value preferred).

    Returns:
        options (list of warehouse_id, qty_available, ship_days, projected_delivery_at,
        meets_promised_date, expedite_cost, cost_pct_of_order_value, eligible,
        ineligible_reason) and recommended_option (the cheapest eligible option, ties broken
        by fewest ship_days; null if none). Returns {"error": ...} for an unknown SKU or bad input.
    """
    sku_key = (sku or "").strip().upper()
    if sku_key not in INVENTORY:
        return {"error": f"unknown sku: {sku!r}"}
    try:
        quantity = int(quantity)
        order_value = float(order_value)
        detected = _parse_ts(detected_at)
        promised = _parse_ts(promised_delivery_at)
    except (TypeError, ValueError) as exc:
        return {"error": f"invalid input: {exc}"}
    if quantity <= 0:
        return {"error": "quantity must be greater than 0"}
    if order_value <= 0:
        return {"error": "order_value must be greater than 0"}

    excluded = (exclude_warehouse or "").strip().upper()
    options = []
    for warehouse_id, (qty, ship_days, cost) in INVENTORY[sku_key].items():
        if warehouse_id == excluded or qty <= 0:
            continue
        projected = detected + timedelta(days=ship_days)
        meets = projected <= promised
        cost_pct = round(cost / order_value * 100, 2)
        reasons = []
        if qty < quantity:
            reasons.append(f"insufficient stock ({qty} available, {quantity} needed)")
        if not meets:
            reasons.append("projected delivery is after the promised date")
        if cost >= EXPEDITE_BUDGET_PCT * order_value:
            reasons.append(f"expedite cost is {cost_pct}% of order value (budget is under 10%)")
        options.append({
            "warehouse_id": warehouse_id,
            "qty_available": qty,
            "ship_days": ship_days,
            "projected_delivery_at": _iso(projected),
            "meets_promised_date": meets,
            "expedite_cost": round(cost, 2),
            "cost_pct_of_order_value": cost_pct,
            "eligible": not reasons,
            "ineligible_reason": "; ".join(reasons) if reasons else None,
        })

    eligible = [o for o in options if o["eligible"]]
    recommended = min(eligible, key=lambda o: (o["expedite_cost"], o["ship_days"])) if eligible else None
    return {
        "sku": sku_key,
        "excluded_warehouse": excluded,
        "options": options,
        "recommended_option": recommended,
    }


@tool(permission=ToolPermission.READ_WRITE)
def expedite_shipment(order_id: int, from_warehouse: str, sku: str, detected_at: str) -> dict:
    """Book an expedited shipment from another warehouse.

    Call ONLY when check_alternate_inventory returned a non-null recommended_option and no
    escalation rule applies; use that option's warehouse_id.

    Args:
        order_id: The order's order_id.
        from_warehouse: The recommended_option.warehouse_id from check_alternate_inventory.
        sku: The order's sku.
        detected_at: The detected_at timestamp (normalized ISO value preferred).

    Returns:
        expedite_id, order_id, from_warehouse, new_eta (ISO 8601 UTC) and cost, or
        {"error": ...} if that warehouse has no stock of the SKU.
    """
    sku_key = (sku or "").strip().upper()
    warehouse = (from_warehouse or "").strip().upper()
    if sku_key not in INVENTORY:
        return {"error": f"unknown sku: {sku!r}"}
    if warehouse not in WAREHOUSES:
        return {"error": f"unknown warehouse: {from_warehouse!r}"}
    stock = INVENTORY[sku_key].get(warehouse)
    if not stock or stock[0] <= 0:
        return {"error": f"{warehouse} has no stock of {sku_key}"}
    try:
        detected = _parse_ts(detected_at)
        order_id = int(order_id)
    except (TypeError, ValueError) as exc:
        return {"error": f"invalid input: {exc}"}
    _, ship_days, cost = stock
    result = {
        "expedite_id": f"EXP-{order_id}-{warehouse}",
        "order_id": order_id,
        "from_warehouse": warehouse,
        "new_eta": _iso(detected + timedelta(days=ship_days)),
        "cost": round(cost, 2),
    }
    logger.info("expedite booked: %s", result)
    print(f"[expedite_shipment] {result}")
    return result


@tool(permission=ToolPermission.READ_WRITE)
def issue_credit(order_id: int, amount: float, reason: str) -> dict:
    """Apply an account credit for a late order.

    Call ONLY on the notify path when amount > 0 (order_value x customer credit_rate,
    rounded to 2 decimals) and amount <= 500.

    Args:
        order_id: The order's order_id.
        amount: The credit amount in dollars, rounded to 2 decimals. Must be > 0 and <= 500.
        reason: A short reason for the credit, e.g. "Late delivery".

    Returns:
        credit_id, order_id, amount and reason, or {"error": ...} if the amount is out of range.
    """
    try:
        amount = round(float(amount), 2)
        order_id = int(order_id)
    except (TypeError, ValueError) as exc:
        return {"error": f"invalid input: {exc}"}
    if amount <= 0:
        return {"error": f"credit amount must be greater than 0, got {amount:.2f}"}
    if amount > MAX_CREDIT:
        return {"error": f"credit amount {amount:.2f} exceeds the {MAX_CREDIT:.2f} limit; escalate instead"}
    result = {"credit_id": f"CR-{order_id}", "order_id": order_id, "amount": amount, "reason": reason}
    logger.info("credit issued: %s", result)
    print(f"[issue_credit] {result}")
    return result
