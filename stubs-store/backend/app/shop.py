"""Store actions. Each mutates the session (if needed) and emits exactly one event.
Used by the HTTP API and by the scripted presenter journeys."""
from __future__ import annotations

import random
import threading
import uuid

from . import catalog
from .producer import EventProducer, now_millis
from .sessions import Session

VIEW_EVENTS = {"page_viewed", "product_viewed", "pricing_viewed"}


class ShopError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


class Shop:
    def __init__(self, producer: EventProducer, logistics=None) -> None:
        self.producer = producer
        self.logistics = logistics  # app.logistics.Logistics; None = store topics only
        self.orders: dict[str, dict] = {}
        self._orders_lock = threading.Lock()

    # ------------------------------------------------------------------ helpers
    def _clickstream(self, event_type: str, session: Session, *, page: str | None = None,
                     product: dict | None = None, quantity: int | None = None,
                     unit_price: float | None = None, company_name: str | None = None,
                     cart_items: str | None = None) -> dict:
        account = session.account
        event = {
            "event_id": str(uuid.uuid4()),
            "event_type": event_type,
            "session_id": session.session_id,
            "account_id": account["account_id"] if account else None,
            "company_name": account["company_name"] if account else company_name,
            "page": page,
            "product_id": product["id"] if product else None,
            "product_name": product["name"] if product else None,
            "category": product["category"] if product else None,
            "quantity": quantity,
            "unit_price": unit_price,
            "cart_value": session.cart_value(),
            "cart_items": cart_items,
            "event_time": now_millis(),
        }
        self.producer.send_clickstream(event)
        return event

    @staticmethod
    def _product(product_id: str) -> dict:
        product = catalog.get_product(product_id)
        if product is None:
            raise ShopError(f"Unknown product '{product_id}'", 404)
        return product

    # ------------------------------------------------------------------ actions
    def set_account(self, session: Session, account_id: str | None, page: str | None = None) -> None:
        """Sign in as an account, or sign out with account_id=None.

        Leaving an account (sign out, or switch to another one) sends signed_out with that account's
        cart, then sets the cart aside: it belongs to the account that built it, not to whoever signs
        in next. Signing back into that account in the same session restores it. Items added while
        anonymous are kept and become the cart of the account that signs in."""
        if account_id and catalog.get_account(account_id) is None:
            raise ShopError(f"Unknown account '{account_id}'", 404)
        new_id = account_id or None
        if session.account_id == new_id:
            return
        if session.account_id:
            self._clickstream("signed_out", session, page=page, cart_items=session.cart_summary())
            if session.cart:
                session.saved_carts[session.account_id] = dict(session.cart)
            session.cart.clear()
        session.account_id = new_id
        for product_id, qty in session.saved_carts.pop(new_id, {}).items() if new_id else ():
            session.cart[product_id] = session.cart.get(product_id, 0) + qty

    def view(self, session: Session, event_type: str, page: str, product_id: str | None = None) -> dict:
        if event_type not in VIEW_EVENTS:
            raise ShopError(f"'{event_type}' is not a view event")
        product = None
        price = None
        if event_type == "product_viewed":
            if not product_id:
                raise ShopError("product_viewed needs product_id")
            product = self._product(product_id)
            price = float(product["price"])
        return self._clickstream(event_type, session, page=page, product=product, unit_price=price)

    def add_to_cart(self, session: Session, product_id: str, quantity: int, page: str | None = None) -> dict:
        if quantity < 1:
            raise ShopError("Quantity must be at least 1")
        product = self._product(product_id)
        new_qty = session.cart.get(product_id, 0) + quantity
        session.cart[product_id] = new_qty
        return self._clickstream("cart_item_added", session, page=page, product=product,
                                 quantity=quantity, unit_price=catalog.unit_price(product, new_qty))

    def set_quantity(self, session: Session, product_id: str, quantity: int, page: str | None = None) -> dict | None:
        """Cart quantity edit. Emits cart_item_added / cart_item_removed for the delta."""
        product = self._product(product_id)
        current = session.cart.get(product_id, 0)
        if current == 0:
            raise ShopError("Item is not in the cart", 404)
        if quantity <= 0:
            return self.remove_from_cart(session, product_id, page=page)
        if quantity == current:
            return None
        session.cart[product_id] = quantity
        event_type = "cart_item_added" if quantity > current else "cart_item_removed"
        return self._clickstream(event_type, session, page=page, product=product,
                                 quantity=abs(quantity - current), unit_price=catalog.unit_price(product, quantity))

    def remove_from_cart(self, session: Session, product_id: str, page: str | None = None) -> dict:
        product = self._product(product_id)
        current = session.cart.pop(product_id, 0)
        if current == 0:
            raise ShopError("Item is not in the cart", 404)
        return self._clickstream("cart_item_removed", session, page=page, product=product,
                                 quantity=current, unit_price=catalog.unit_price(product, current))

    def start_checkout(self, session: Session, page: str = "/checkout") -> dict:
        if not session.cart:
            raise ShopError("Cart is empty")
        return self._clickstream("checkout_started", session, page=page)

    def request_quote(self, session: Session, product_id: str, quantity: int, company_name: str | None,
                      page: str = "/quote") -> dict:
        if quantity < 1:
            raise ShopError("Quantity must be at least 1")
        product = self._product(product_id)
        self._clickstream("quote_requested", session, page=page, product=product, quantity=quantity,
                          unit_price=catalog.unit_price(product, quantity),
                          company_name=(company_name or "").strip() or None)
        return {"quote_ref": f"Q-{random.randint(100000, 999999)}"}

    def place_order(self, session: Session, details: dict | None = None) -> dict:
        account = session.account
        if account is None:
            raise ShopError("Sign in to an account to place an order", 401)
        lines = session.lines()
        if not lines:
            raise ShopError("Cart is empty")
        order_id = f"SO-{now_millis() % 10_000_000:07d}-{random.randint(10, 99)}"
        event = {
            "order_id": order_id,
            "session_id": session.session_id,
            "account_id": account["account_id"],
            "company_name": account["company_name"],
            "line_items": [
                {"product_id": l["product_id"], "product_name": l["product_name"],
                 "quantity": l["quantity"], "unit_price": l["unit_price"]}
                for l in lines
            ],
            "order_total": session.cart_value(),
            "event_time": now_millis(),
        }
        # The order itself is only published as logistics.orders.created records (one per shipped line).
        order = {**event, "lines": lines, "account": account, "details": details or {}}
        order["shipments"] = self.logistics.create_for_store_order(order) if self.logistics else []
        with self._orders_lock:
            self.orders[order_id] = order
        session.cart.clear()
        return order

    def get_order(self, order_id: str) -> dict:
        order = self.orders.get(order_id)
        if order is None:
            raise ShopError("Order not found", 404)
        return order
