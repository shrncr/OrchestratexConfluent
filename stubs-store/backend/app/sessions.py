"""In-memory shopper sessions: chosen account + cart. The backend owns the cart,
so cart_value on every event is computed here, never trusted from the browser."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field

from . import catalog


@dataclass
class Session:
    session_id: str
    account_id: str | None = None
    # product_id -> quantity, in insertion order
    cart: dict[str, int] = field(default_factory=dict)
    # carts left behind on sign-out, per account, restored when that account signs back in
    saved_carts: dict[str, dict[str, int]] = field(default_factory=dict)

    @property
    def account(self) -> dict | None:
        return catalog.get_account(self.account_id)

    def lines(self) -> list[dict]:
        out = []
        for product_id, qty in self.cart.items():
            product = catalog.get_product(product_id)
            if product is None:
                continue
            price = catalog.unit_price(product, qty)
            out.append({
                "product_id": product_id,
                "product_name": product["name"],
                "category": product["category"],
                "quantity": qty,
                "list_price": float(product["price"]),
                "unit_price": price,
                "line_total": price * qty,
            })
        return out

    def cart_summary(self) -> str | None:
        """Readable cart contents for the signed_out event, e.g. '2 x Keystone 2U ($20,900 each); ...'."""
        lines = self.lines()
        if not lines:
            return None
        return "; ".join(f"{l['quantity']} x {l['product_name']} (${l['unit_price']:,.0f} each)" for l in lines)

    def cart_value(self) -> float:
        return float(sum(line["line_total"] for line in self.lines()))

    def to_dict(self) -> dict:
        lines = self.lines()
        return {
            "session_id": self.session_id,
            "account": self.account,
            "cart": {
                "lines": lines,
                "item_count": sum(line["quantity"] for line in lines),
                "total": self.cart_value(),
            },
        }


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self.lock = threading.RLock()

    def get(self, session_id: str) -> Session:
        with self.lock:
            session = self._sessions.get(session_id)
            if session is None:
                session = Session(session_id=session_id)
                self._sessions[session_id] = session
            return session

    def drop(self, session_id: str) -> None:
        with self.lock:
            self._sessions.pop(session_id, None)


store = SessionStore()
