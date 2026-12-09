"""Scripted shopper journeys for the presenter page.

Each run gets its own session (demo-xxxxxxxx) so it never touches the
presenter's browser cart, and goes through the same Shop actions as the real
site, so the events are identical to the ones a real click produces.
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from typing import Callable

from .sessions import Session, store
from .shop import Shop

log = logging.getLogger("stubs.journeys")

STEP_DELAY = 1.5  # seconds between steps

Step = tuple[str, Callable[[Shop, Session, dict], object]]


def _high_value_abandon() -> tuple[str, list[Step]]:
    return "ACC-10021", [  # Halvorsen Freight Systems (Strategic)
        ("Lands on catalog", lambda s, ss, ctx: s.view(ss, "page_viewed", "/")),
        ("Views Keystone 2U server", lambda s, ss, ctx: s.view(ss, "product_viewed", "/products/srv-ks2", "srv-ks2")),
        ("Views Keystone 4U server", lambda s, ss, ctx: s.view(ss, "product_viewed", "/products/srv-ks4", "srv-ks4")),
        ("Views pricing", lambda s, ss, ctx: s.view(ss, "pricing_viewed", "/pricing")),
        ("Views pricing again", lambda s, ss, ctx: s.view(ss, "pricing_viewed", "/pricing")),
        ("Adds 2x Keystone 2U ($41,800)", lambda s, ss, ctx: s.add_to_cart(ss, "srv-ks2", 2, "/products/srv-ks2")),
        ("Opens cart", lambda s, ss, ctx: s.view(ss, "page_viewed", "/cart")),
        ("Adds StubsCare Business Support ($3,200)", lambda s, ss, ctx: s.add_to_cart(ss, "svc-care", 1, "/cart")),
        ("Starts checkout ($45,000)", lambda s, ss, ctx: s.start_checkout(ss)),
        ("Signs out without ordering", lambda s, ss, ctx: s.set_account(ss, None, "/checkout")),
    ]


def _small_purchase() -> tuple[str, list[Step]]:
    def place(s: Shop, ss: Session, ctx: dict):
        order = s.place_order(ss, {"po_number": "PO-PTD-4471", "shipping_method": "Ground"})
        ctx["order_id"] = order["order_id"]

    return "ACC-10093", [  # Pellham Tool & Die (Standard)
        ("Lands on catalog", lambda s, ss, ctx: s.view(ss, "page_viewed", "/")),
        ("Filters to switches", lambda s, ss, ctx: s.view(ss, "page_viewed", "/?category=networking")),
        ("Views Tidewire 24-port switch", lambda s, ss, ctx: s.view(ss, "product_viewed", "/products/net-tw24", "net-tw24")),
        ("Adds 1 switch ($3,150)", lambda s, ss, ctx: s.add_to_cart(ss, "net-tw24", 1, "/products/net-tw24")),
        ("Opens cart", lambda s, ss, ctx: s.view(ss, "page_viewed", "/cart")),
        ("Starts checkout", lambda s, ss, ctx: s.start_checkout(ss)),
        ("Places order", place),
        ("Sees confirmation", lambda s, ss, ctx: s.view(ss, "page_viewed", f"/orders/{ctx['order_id']}")),
    ]


def _quote_request() -> tuple[str, list[Step]]:
    return "ACC-10077", [  # Meridian Ridge School District (Growth)
        ("Lands on catalog", lambda s, ss, ctx: s.view(ss, "page_viewed", "/")),
        ("Views 50-unit Roambook bundle", lambda s, ss, ctx: s.view(ss, "product_viewed", "/products/lap-rb50", "lap-rb50")),
        ("Views pricing", lambda s, ss, ctx: s.view(ss, "pricing_viewed", "/pricing")),
        ("Opens quote form", lambda s, ss, ctx: s.view(ss, "page_viewed", "/quote?product=lap-rb50")),
        ("Requests quote for 50 laptops", lambda s, ss, ctx: s.request_quote(ss, "lap-rb50", 1, None)),
    ]


def _late_shipment() -> tuple[str, list[Step]]:
    """Order -> shipment progresses -> DELAYED past the promise. Feeds logistics.orders.at-risk."""
    def place(s: Shop, ss: Session, ctx: dict):
        order = s.place_order(ss, {"po_number": "PO-BRH-20931", "shipping_method": "Ground, 5–7 business days"})
        ctx["order_id"] = order["order_id"]
        ctx["shipment"] = s.logistics.for_store_order(order["order_id"])[0]

    return "ACC-10034", [  # Brightwater Regional Health (Strategic)
        ("Views Vaultline Hybrid array", lambda s, ss, ctx: s.view(ss, "product_viewed", "/products/sto-vlh", "sto-vlh")),
        ("Adds 2 arrays ($45,200)", lambda s, ss, ctx: s.add_to_cart(ss, "sto-vlh", 2, "/products/sto-vlh")),
        ("Starts checkout", lambda s, ss, ctx: s.start_checkout(ss)),
        ("Places order (logistics order + label created)", place),
        ("Carrier picks up", lambda s, ss, ctx: s.logistics.set_status(ctx["shipment"], "PICKED_UP")),
        ("In transit", lambda s, ss, ctx: s.logistics.set_status(ctx["shipment"], "IN_TRANSIT")),
        ("Delayed 48h past promise (warehouse backlog)",
         lambda s, ss, ctx: s.logistics.delay(ctx["shipment"], hours=48, reason="WAREHOUSE_BACKLOG")),
    ]


JOURNEYS: dict[str, dict] = {
    "high_value_abandon": {"label": "High-value abandon", "build": _high_value_abandon},
    "small_purchase": {"label": "Small purchase", "build": _small_purchase},
    "quote_request": {"label": "Quote request", "build": _quote_request},
    "late_shipment": {"label": "Late shipment", "build": _late_shipment},
}


class JourneyRunner:
    def __init__(self, shop: Shop) -> None:
        self.shop = shop
        self.runs: dict[str, dict] = {}
        self._lock = threading.Lock()

    def start(self, name: str) -> dict:
        if name not in JOURNEYS:
            raise KeyError(name)
        account_id, steps = JOURNEYS[name]["build"]()
        run = {
            "run_id": uuid.uuid4().hex[:8],
            "journey": name,
            "label": JOURNEYS[name]["label"],
            "session_id": f"demo-{uuid.uuid4().hex[:8]}",
            "account_id": account_id,
            "state": "running",
            "step": 0,
            "total": len(steps),
            "current": "",
            "error": None,
            "started_at": time.time(),
        }
        with self._lock:
            self.runs[run["run_id"]] = run
        threading.Thread(target=self._run, args=(run, steps), name=f"journey-{name}", daemon=True).start()
        return dict(run)

    def _run(self, run: dict, steps: list[Step]) -> None:
        session = store.get(run["session_id"])
        self.shop.set_account(session, run["account_id"])
        ctx: dict = {}
        try:
            for i, (label, action) in enumerate(steps, start=1):
                if i > 1:
                    time.sleep(STEP_DELAY)
                with self._lock:
                    run["step"], run["current"] = i, label
                with store.lock:
                    action(self.shop, session, ctx)
            run["state"] = "done"
        except Exception as exc:  # keep the demo alive, show it on the presenter page
            log.exception("Journey %s failed", run["journey"])
            run["state"], run["error"] = "error", str(exc)

    def recent(self) -> list[dict]:
        with self._lock:
            runs = sorted(self.runs.values(), key=lambda r: r["started_at"], reverse=True)[:10]
            return [dict(r) for r in runs]
