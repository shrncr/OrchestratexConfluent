"""Stubs Technology Supply: demo store API.

Run from backend/:  uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import catalog
from .config import CLICKSTREAM_TOPIC, LOGISTICS_ORDERS_TOPIC, SHIPMENTS_TOPIC, settings
from .journeys import JOURNEYS, JourneyRunner
from .logistics import DELAY_REASONS, Logistics
from .producer import EventProducer
from .sessions import Session, store
from .shop import Shop, ShopError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

producer = EventProducer(settings)
logistics = Logistics(producer)
shop = Shop(producer, logistics)
journeys = JourneyRunner(shop)


@asynccontextmanager
async def lifespan(_: FastAPI):
    producer.start()
    yield
    producer.close()


app = FastAPI(title="Stubs Technology Supply API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(ShopError)
async def shop_error_handler(_: Request, exc: ShopError):
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)})


def current_session(x_session_id: str = Header(..., min_length=8, max_length=64)) -> Session:
    return store.get(x_session_id)


# ---------------------------------------------------------------- request bodies
class AccountBody(BaseModel):
    account_id: str | None = None
    page: str | None = None


class TrackBody(BaseModel):
    event_type: Literal["page_viewed", "product_viewed", "pricing_viewed"]
    page: str = Field(..., max_length=300)
    product_id: str | None = None


class AddItemBody(BaseModel):
    product_id: str
    quantity: int = Field(1, ge=1, le=10_000)
    page: str | None = None


class QuantityBody(BaseModel):
    quantity: int = Field(..., ge=0, le=10_000)
    page: str | None = None


class CheckoutBody(BaseModel):
    page: str = "/checkout"


class OrderBody(BaseModel):
    po_number: str | None = None
    ship_to_name: str | None = None
    ship_to_address: str | None = None
    shipping_method: str | None = None
    payment_terms: str | None = None
    notes: str | None = None


class DelayBody(BaseModel):
    hours: int = Field(48, ge=1, le=24 * 30)
    reason: Literal["WEATHER", "CARRIER_CAPACITY", "ADDRESS_ISSUE", "WAREHOUSE_BACKLOG"] = "CARRIER_CAPACITY"


class QuoteBody(BaseModel):
    product_id: str
    quantity: int = Field(..., ge=1, le=10_000)
    company_name: str = Field(..., min_length=1, max_length=200)
    contact_name: str | None = None
    contact_email: str | None = None
    timeline: str | None = None
    notes: str | None = None


# ---------------------------------------------------------------- catalog & identity
@app.get("/api/catalog")
def get_catalog():
    return {
        "categories": catalog.CATEGORIES,
        "products": [catalog.product_payload(p) for p in catalog.PRODUCTS],
        "tiers": catalog.TIERS,
    }


@app.get("/api/accounts")
def get_accounts():
    return catalog.ACCOUNTS


# ---------------------------------------------------------------- session & tracking
@app.get("/api/session")
def get_session(session: Session = Depends(current_session)):
    return session.to_dict()


@app.post("/api/session/account")
def set_account(body: AccountBody, session: Session = Depends(current_session)):
    with store.lock:
        shop.set_account(session, body.account_id, body.page)
        return session.to_dict()


@app.post("/api/session/reset")
def reset_session(session: Session = Depends(current_session)):
    store.drop(session.session_id)
    return {"ok": True}


@app.post("/api/track")
def track(body: TrackBody, session: Session = Depends(current_session)):
    with store.lock:
        shop.view(session, body.event_type, body.page, body.product_id)
    return {"ok": True}


# ---------------------------------------------------------------- cart
@app.post("/api/cart/items")
def add_item(body: AddItemBody, session: Session = Depends(current_session)):
    with store.lock:
        shop.add_to_cart(session, body.product_id, body.quantity, body.page)
        return session.to_dict()


@app.patch("/api/cart/items/{product_id}")
def update_item(product_id: str, body: QuantityBody, session: Session = Depends(current_session)):
    with store.lock:
        shop.set_quantity(session, product_id, body.quantity, body.page)
        return session.to_dict()


@app.delete("/api/cart/items/{product_id}")
def remove_item(product_id: str, page: str | None = None, session: Session = Depends(current_session)):
    with store.lock:
        shop.remove_from_cart(session, product_id, page)
        return session.to_dict()


# ---------------------------------------------------------------- checkout, orders, quotes
@app.post("/api/checkout/start")
def checkout_start(body: CheckoutBody, session: Session = Depends(current_session)):
    with store.lock:
        shop.start_checkout(session, body.page)
        return session.to_dict()


@app.post("/api/orders")
def place_order(body: OrderBody, session: Session = Depends(current_session)):
    with store.lock:
        order = shop.place_order(session, body.model_dump())
    return {"order_id": order["order_id"]}


@app.get("/api/orders/{order_id}")
def get_order(order_id: str):
    return shop.get_order(order_id)


@app.post("/api/quotes")
def request_quote(body: QuoteBody, session: Session = Depends(current_session)):
    with store.lock:
        return shop.request_quote(session, body.product_id, body.quantity, body.company_name)


# ---------------------------------------------------------------- presenter
@app.get("/api/presenter/status")
def presenter_status():
    return {
        "dry_run": producer.dry_run,
        "missing_config": settings.missing,
        "bootstrap_servers": settings.bootstrap_servers or None,
        "topics": [CLICKSTREAM_TOPIC, LOGISTICS_ORDERS_TOPIC, SHIPMENTS_TOPIC],
        "delay_reasons": list(DELAY_REASONS),
        "connection": producer.connection,
        "journeys": [{"id": k, "label": v["label"]} for k, v in JOURNEYS.items()],
    }


@app.get("/api/presenter/events")
def presenter_events():
    return {"events": producer.recent(), "runs": journeys.recent()}


@app.post("/api/presenter/events/clear")
def presenter_clear():
    producer.clear_log()
    return {"ok": True}


@app.post("/api/presenter/shipments/delay-latest")
def presenter_delay_latest(body: DelayBody):
    """Send DELAYED for the most valuable not-yet-delayed shipment of the latest store order."""
    shipment = logistics.latest_undelayed()
    if shipment is None:
        # 409, not 404, so the presenter can tell "nothing to delay" apart from an outdated backend.
        raise HTTPException(409, "Nothing to delay: no store order with an undelayed shipment since the backend started. "
                                 "Place an order (servers, storage, switches, laptops or workstations, not only a support plan), then try again.")
    event = logistics.delay(shipment, hours=body.hours, reason=body.reason)
    return {"store_order_id": shipment["store_order_id"], "company_name": shipment["company_name"], "sku": shipment["sku"], **event}


@app.post("/api/presenter/journeys/{name}")
def presenter_run(name: str):
    try:
        return journeys.start(name)
    except KeyError:
        raise HTTPException(404, f"Unknown journey '{name}'")
