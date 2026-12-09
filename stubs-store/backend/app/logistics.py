"""Bridge from store orders to the existing logistics topics.

Placing a store order writes ONLY to `logistics.orders.created`: one record per shipped
line (that schema has a single sku per order). Shipment status changes, including DELAYED,
go to `logistics.shipments.status-changed` only when the presenter triggers them. The Flink statement that builds `logistics.orders.at-risk` joins
the two topics on order_id and keeps DELAYED shipments whose estimate is past the promise.

Field values follow the registered schemas exactly:
- order_id / shipment_id are ints. Store IDs start at 5,000,000 / 6,000,000 and are
  clock-based, so they stay unique across backend restarts.
- Nothing else writes to the shipments topic (no Datagen connector), so at-risk orders come
  only from the presenter page.
- status and delay_reason use the enum labels in the registered schema.
- timestamps are epoch milliseconds (Avro timestamp-millis).
"""
from __future__ import annotations

import re
import threading
import time

from . import catalog
from .producer import EventProducer, now_millis

STATUSES = ("LABEL_CREATED", "PICKED_UP", "IN_TRANSIT", "DELAYED", "OUT_FOR_DELIVERY", "DELIVERED")
DELAY_REASONS = ("WEATHER", "CARRIER_CAPACITY", "ADDRESS_ISSUE", "WAREHOUSE_BACKLOG")

# Where each category ships from, and with which carrier. Support plans don't ship.
FULFILLMENT = {
    "Rack Servers": ("WH-COLUMBUS", "XPO"),
    "Storage Arrays": ("WH-COLUMBUS", "XPO"),
    "Network Switches": ("WH-RENO", "UPS"),
    "Laptop Fleet Bundles": ("WH-TAMPA", "FedEx"),
    "GPU Workstations": ("WH-DALLAS", "UPS"),
}
TRANSIT_DAYS = 2
DAY_MS = 24 * 3600 * 1000
HOUR_MS = 3600 * 1000

_ID_EPOCH = 1_796_083_200  # 2026-12-01T00:00:00Z
ORDER_ID_BASE = 5_000_000
SHIPMENT_ID_OFFSET = 1_000_000


def _lead_days(product: dict) -> int:
    m = re.search(r"(\d+)", product.get("lead_time", ""))
    return int(m.group(1)) if m else 5


class Logistics:
    def __init__(self, producer: EventProducer) -> None:
        self.producer = producer
        self.shipments: list[dict] = []  # newest last
        self._lock = threading.Lock()
        self._last_id = 0

    def _next_order_id(self) -> int:
        """Unique, increasing int: seconds since 2026-12-01 on top of the base, bumped on collisions."""
        with self._lock:
            candidate = ORDER_ID_BASE + int(time.time()) - _ID_EPOCH
            self._last_id = max(self._last_id + 1, candidate)
            return self._last_id

    # ------------------------------------------------------------------ store order -> logistics
    def create_for_store_order(self, order: dict) -> list[dict]:
        created = []
        now = now_millis()
        for line in order["lines"]:
            product = catalog.get_product(line["product_id"])
            if product is None or product["category"] not in FULFILLMENT:
                continue  # services: nothing to ship
            warehouse, carrier = FULFILLMENT[product["category"]]
            order_id = self._next_order_id()
            record = {
                "order_id": order_id,
                "customer_id": order["account_id"],
                "sku": line["product_id"].upper(),
                "quantity": int(line["quantity"]),
                "order_value": float(line["line_total"]),
                "warehouse_id": warehouse,
                "promised_delivery_at": now + (_lead_days(product) + TRANSIT_DAYS) * DAY_MS,
                "created_at": now,
            }
            shipment = {
                "shipment_id": order_id + SHIPMENT_ID_OFFSET,
                "order_id": order_id,
                "carrier": carrier,
                "status": None,
                "promised_delivery_at": record["promised_delivery_at"],
                "order_value": record["order_value"],
                "sku": record["sku"],
                "store_order_id": order["order_id"],
                "session_id": order["session_id"],
                "company_name": order["company_name"],
            }
            self.producer.send_logistics_order(record, order["session_id"], order["company_name"])
            with self._lock:
                self.shipments.append(shipment)
            created.append({**record, "shipment_id": shipment["shipment_id"], "carrier": carrier})
        return created

    def set_status(self, shipment: dict, status: str, delay_reason: str | None = None, delay_hours: int = 0) -> dict:
        if status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        if delay_reason is not None and delay_reason not in DELAY_REASONS:
            raise ValueError(f"delay_reason must be one of {DELAY_REASONS}")
        event = {
            "shipment_id": shipment["shipment_id"],
            "order_id": shipment["order_id"],
            "carrier": shipment["carrier"],
            "status": status,
            "delay_reason": delay_reason,
            "estimated_delivery_at": shipment["promised_delivery_at"] + delay_hours * HOUR_MS,
            "event_time": now_millis(),
        }
        shipment["status"] = status
        self.producer.send_shipment_status(event, shipment["session_id"], shipment["company_name"], shipment["order_value"])
        return event

    def delay(self, shipment: dict, hours: int = 48, reason: str = "CARRIER_CAPACITY") -> dict:
        """DELAYED with an estimate `hours` past the promise: what the at-risk query looks for."""
        if hours <= 0:
            raise ValueError("hours must be positive so the estimate lands after the promised date")
        return self.set_status(shipment, "DELAYED", delay_reason=reason, delay_hours=hours)

    # ------------------------------------------------------------------ lookups
    def for_store_order(self, store_order_id: str) -> list[dict]:
        with self._lock:
            return [s for s in self.shipments if s["store_order_id"] == store_order_id]

    def latest_undelayed(self) -> dict | None:
        """Highest-value shipment of the most recent store order that isn't delayed yet."""
        with self._lock:
            if not self.shipments:
                return None
            latest_order = self.shipments[-1]["store_order_id"]
            candidates = [s for s in self.shipments if s["store_order_id"] == latest_order and s["status"] != "DELAYED"]
        return max(candidates, key=lambda s: s["order_value"]) if candidates else None
