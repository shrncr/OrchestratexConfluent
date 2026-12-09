"""Produce every event type once and wait for delivery reports.

Run from backend/:  python scripts/smoke_test.py [--with-delay]

Placing the order writes one record to logistics.orders.created (nothing else).
--with-delay additionally sends DELAYED for that shipment, which your Flink statement turns
into a logistics.orders.at-risk record (and so starts whatever consumes that topic).

Exit code 0 means every event type (7 clickstream, the logistics order and, with
--with-delay, DELAYED) was delivered to Confluent Cloud with no
serialization errors. In dry-run mode it checks Avro serialization only and says so.
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.producer import EventProducer  # noqa: E402
from app.sessions import store  # noqa: E402
from app.shop import Shop  # noqa: E402
from app.logistics import Logistics  # noqa: E402


def main() -> int:
    producer = EventProducer(settings)
    producer.start()
    with_delay = "--with-delay" in sys.argv
    logistics = Logistics(producer)
    shop = Shop(producer, logistics)

    session = store.get(f"smoke-{uuid.uuid4().hex[:8]}")
    print(f"session_id = {session.session_id}  ({'DRY RUN' if producer.dry_run else settings.bootstrap_servers})\n")

    shop.view(session, "page_viewed", "/")                                   # anonymous: null account fields
    shop.set_account(session, "ACC-10058")
    shop.view(session, "product_viewed", "/products/net-tw48", "net-tw48")
    shop.view(session, "pricing_viewed", "/pricing")
    shop.add_to_cart(session, "net-tw48", 2, "/products/net-tw48")
    shop.set_quantity(session, "net-tw48", 1, "/cart")                      # cart_item_removed (delta 1)
    shop.start_checkout(session)
    shop.request_quote(session, "sto-vlh", 3, None)
    order = shop.place_order(session, {"po_number": "SMOKE-TEST"})        # -> logistics.orders.created only
    shop.set_account(session, None, "/")                                     # signed_out, empty cart (not abandoned)
    if with_delay:
        logistics.delay(logistics.for_store_order(order["order_id"])[0], hours=48, reason="WEATHER")

    remaining = producer.flush(30)
    events = list(reversed(producer.recent()))

    ok_states = {"dry_run"} if producer.dry_run else {"delivered"}
    print(f"{'event_type':<26}{'topic':<37}{'value':>12}  status")
    for e in events:
        print(f"{e['event_type']:<26}{e['topic']:<37}{e['cart_value']:>12,.2f}  {e['status']} {e['detail']}")

    types = {e["event_type"] for e in events if e["status"] in ok_states}
    expected = {"page_viewed", "product_viewed", "pricing_viewed", "cart_item_added",
                "cart_item_removed", "checkout_started", "quote_requested", "signed_out",
                "logistics_order_created"} | ({"shipment_delayed"} if with_delay else set())
    bad = [e for e in events if e["status"] not in ok_states]
    print()
    if bad or remaining or types != expected:
        print(f"FAIL: {len(bad)} event(s) not ok, {remaining} undelivered, missing types: {sorted(expected - types)}")
        return 1
    if producer.dry_run:
        print(f"DRY RUN OK: all {len(expected)} event types serialize against the Avro schemas. Nothing was sent to Kafka.")
    else:
        print(f"OK: all {len(expected)} event types delivered to Confluent Cloud.")
    producer.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
