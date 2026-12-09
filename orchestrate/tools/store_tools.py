"""Shared, credential-free tools for the Stubs Technology Supply agents.

- get_store_account   who the business account is, its tier and its sales rep
- get_store_product   what a SKU is
- format_timestamp    epoch milliseconds or ISO 8601 -> ISO UTC and a readable date

notify_sales_rep (alert the rep, posted to Slack) is in rep_alert_tool.py, because it is bound to the
Slack connection.

All tools return a dict. Errors are returned as {"error": "<message>"} and never raised, so the
agents can react to them.

The data is mock data, copied from the store (stubs-store/backend/app/catalog.py). If you change
an account or product there, change it here too. Companies and people are fictional and every
email address uses the reserved .example domain.
"""

import logging
from datetime import datetime, timezone

from ibm_watsonx_orchestrate.agent_builder.tools import ToolPermission, tool

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------------------
# Mock data
# --------------------------------------------------------------------------------------

REPS = {
    "Dana Whitlock": "dana.whitlock@stubstech.example",
    "Theo Barrington": "theo.barrington@stubstech.example",
    "Imani Castellanos": "imani.castellanos@stubstech.example",
}

ACCOUNTS = {
    "ACC-10021": {"company_name": "Halvorsen Freight Systems", "contact_name": "Priya Raman",
                  "contact_email": "priya.raman@halvorsenfreight.example", "industry": "Logistics & Transportation",
                  "account_tier": "Strategic", "assigned_rep": "Dana Whitlock"},
    "ACC-10034": {"company_name": "Brightwater Regional Health", "contact_name": "Marcus Oyelaran",
                  "contact_email": "m.oyelaran@brightwaterhealth.example", "industry": "Healthcare",
                  "account_tier": "Strategic", "assigned_rep": "Dana Whitlock"},
    "ACC-10058": {"company_name": "Copperline Credit Union", "contact_name": "Elena Sokolova",
                  "contact_email": "esokolova@copperlinecu.example", "industry": "Financial Services",
                  "account_tier": "Growth", "assigned_rep": "Theo Barrington"},
    "ACC-10077": {"company_name": "Meridian Ridge School District", "contact_name": "Jamal Whitaker",
                  "contact_email": "jwhitaker@meridianridge-sd.example", "industry": "Education",
                  "account_tier": "Growth", "assigned_rep": "Theo Barrington"},
    "ACC-10093": {"company_name": "Pellham Tool & Die", "contact_name": "Rosa Delgado",
                  "contact_email": "rosa@pellhamtool.example", "industry": "Manufacturing",
                  "account_tier": "Standard", "assigned_rep": "Imani Castellanos"},
}

PRODUCTS = {
    "SRV-KS1": {"name": "Keystone 1U Compute Server", "category": "Rack Servers", "list_price": 9850, "lead_time": "Ships in 5 business days"},
    "SRV-KS2": {"name": "Keystone 2U Dual-Socket Server", "category": "Rack Servers", "list_price": 20900, "lead_time": "Ships in 7 business days"},
    "SRV-KS4": {"name": "Keystone 4U High-Density Server", "category": "Rack Servers", "list_price": 37400, "lead_time": "Ships in 10 business days"},
    "STO-VLH": {"name": "Vaultline Hybrid Storage Array", "category": "Storage Arrays", "list_price": 22600, "lead_time": "Ships in 10 business days"},
    "STO-VLF": {"name": "Vaultline All-Flash Storage Array", "category": "Storage Arrays", "list_price": 84500, "lead_time": "Ships in 15 business days"},
    "NET-TW24": {"name": "Tidewire 24-Port Access Switch", "category": "Network Switches", "list_price": 3150, "lead_time": "Ships in 2 business days"},
    "NET-TW48": {"name": "Tidewire 48-Port Aggregation Switch", "category": "Network Switches", "list_price": 17800, "lead_time": "Ships in 5 business days"},
    "LAP-RB25": {"name": "Roambook 14 Fleet Bundle (25 units)", "category": "Laptop Fleet Bundles", "list_price": 28500, "lead_time": "Ships in 7 business days"},
    "LAP-RB50": {"name": "Roambook 16 Pro Fleet Bundle (50 units)", "category": "Laptop Fleet Bundles", "list_price": 94000, "lead_time": "Ships in 10 business days"},
    "GPU-FG1": {"name": "Forge Creator Workstation (1 GPU)", "category": "GPU Workstations", "list_price": 14300, "lead_time": "Ships in 7 business days"},
    "GPU-FG4": {"name": "Forge Compute Workstation (4 GPU)", "category": "GPU Workstations", "list_price": 31900, "lead_time": "Ships in 12 business days"},
    "SVC-CARE": {"name": "StubsCare Business Support (1 year)", "category": "Support & Warranty", "list_price": 3200, "lead_time": "Activated on order"},
    "SVC-MC": {"name": "StubsCare Mission-Critical (1 year)", "category": "Support & Warranty", "list_price": 11800, "lead_time": "Activated on order"},
}


# --------------------------------------------------------------------------------------
# Tools
# --------------------------------------------------------------------------------------

@tool(permission=ToolPermission.READ_ONLY)
def get_store_account(account_id: str) -> dict:
    """Look up a business account of the Stubs Technology Supply store.

    Args:
        account_id: The account id from the event, e.g. "ACC-10021" (called customer_id on
            logistics.orders.created).

    Returns:
        account_id, company_name, contact_name, contact_first_name, contact_last_name,
        contact_email, industry, account_tier (Strategic|Growth|Standard), assigned_rep and
        rep_email, or {"error": ...} if unknown.
    """
    key = (account_id or "").strip().upper()
    account = ACCOUNTS.get(key)
    if account is None:
        return {"error": f"unknown account_id: {account_id!r}"}
    first, _, last = account["contact_name"].partition(" ")
    return {"account_id": key, **account, "contact_first_name": first, "contact_last_name": last,
            "rep_email": REPS[account["assigned_rep"]]}


@tool(permission=ToolPermission.READ_ONLY)
def get_store_product(sku: str) -> dict:
    """Look up a product by SKU.

    Args:
        sku: The event's sku, e.g. "SRV-KS2".

    Returns:
        sku, name, category, list_price (USD) and lead_time, or {"error": ...} if unknown.
    """
    key = (sku or "").strip().upper()
    product = PRODUCTS.get(key)
    if product is None:
        return {"error": f"unknown sku: {sku!r}"}
    return {"sku": key, **product}


@tool(permission=ToolPermission.READ_ONLY)
def format_timestamp(value: str) -> dict:
    """Turn a timestamp from an event into ISO 8601 UTC and a readable date. Use this instead of
    converting timestamps yourself.

    Args:
        value: The timestamp exactly as received in the event, passed as a string. Either epoch
            milliseconds such as "1797780224512", or an ISO 8601 date and time.

    Returns:
        iso_utc ("2026-12-17T18:00:00Z") and readable ("Thursday, December 17, 2026"),
        or {"error": ...} if the value can't be parsed.
    """
    text = str(value).strip().strip('"')
    try:
        if text.lstrip("-").isdigit():
            dt = datetime.fromtimestamp(int(text) / 1000, tz=timezone.utc)
        else:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except (ValueError, OverflowError, OSError):
        return {"error": f"not a timestamp: {value!r}"}
    return {
        "iso_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "readable": f"{dt.strftime('%A, %B')} {dt.day}, {dt.year}",
    }
