"""Kafka producer with Avro values (Confluent Schema Registry) and plain string keys.

- store.clickstream.events: schema from app/schemas, auto-registered.
- logistics.* topics: these already exist with registered schemas. They are written with
  the latest registered version (use.latest.version) and auto-registration OFF, so the
  store never changes their schemas. app/schemas/logistics_*.avsc are copies of those
  registered versions, used only by the dry-run mock registry.

In dry-run mode there is no Kafka connection: events are still serialized with
the real AvroSerializer against an in-memory mock Schema Registry, so schema
mistakes surface locally, and the event is printed to the console.
"""
from __future__ import annotations

import itertools
import json
import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from confluent_kafka import KafkaException, Producer
from confluent_kafka.schema_registry import Schema, SchemaRegistryClient
from confluent_kafka.schema_registry.avro import AvroSerializer
from confluent_kafka.serialization import MessageField, SerializationContext, StringSerializer

from .config import CLICKSTREAM_TOPIC, LOGISTICS_ORDERS_TOPIC, SHIPMENTS_TOPIC, Settings

log = logging.getLogger("stubs.events")

SCHEMA_DIR = Path(__file__).parent / "schemas"
CLICKSTREAM_SCHEMA = (SCHEMA_DIR / "clickstream_event.avsc").read_text()
LOGISTICS_ORDER_SCHEMA = (SCHEMA_DIR / "logistics_order_created.avsc").read_text()
SHIPMENT_SCHEMA = (SCHEMA_DIR / "logistics_shipment_status_changed.avsc").read_text()

ALL_TOPICS = (CLICKSTREAM_TOPIC, LOGISTICS_ORDERS_TOPIC, SHIPMENTS_TOPIC)

LOG_SIZE = 50


def register_schemas(sr: SchemaRegistryClient) -> list[tuple[bool, str]]:
    """Register the value schemas, so Flink statements see every column before the first event:
    - the clickstream schema (ours, may evolve; registering an unchanged schema is a no-op);
    - for the logistics topics, the bundled schema ONLY if the subject does not exist yet (a fresh
      lab cluster). An existing logistics subject is never touched.
    Returns (ok, message) per subject."""
    results: list[tuple[bool, str]] = []
    subject = f"{CLICKSTREAM_TOPIC}-value"
    try:
        sid = sr.register_schema(subject, Schema(CLICKSTREAM_SCHEMA, "AVRO"))
        results.append((True, f"{subject}: registered (id {sid})"))
    except Exception as exc:  # incompatible change, auth, network
        results.append((False, f"{subject}: could not register: {exc}"))
    try:
        existing = set(sr.get_subjects())
    except Exception as exc:
        results.append((False, f"could not list Schema Registry subjects: {exc}"))
        return results
    for topic, schema in ((LOGISTICS_ORDERS_TOPIC, LOGISTICS_ORDER_SCHEMA), (SHIPMENTS_TOPIC, SHIPMENT_SCHEMA)):
        subject = f"{topic}-value"
        if subject in existing:
            results.append((True, f"{subject}: already exists, left as it is"))
            continue
        try:
            sid = sr.register_schema(subject, Schema(schema, "AVRO"))
            results.append((True, f"{subject}: did not exist; registered the bundled schema (id {sid})"))
        except Exception as exc:
            results.append((False, f"{subject}: could not register: {exc}"))
    return results


class EventProducer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.dry_run = settings.dry_run
        self._log: deque[dict] = deque(maxlen=LOG_SIZE)
        self._log_lock = threading.Lock()
        self._seq = itertools.count(1)
        self._stop = threading.Event()
        self._poller: threading.Thread | None = None
        self.connection = {"state": "dry_run" if self.dry_run else "connecting", "detail": "", "missing_topics": []}

        if self.dry_run:
            sr = SchemaRegistryClient.new_client({"url": "mock://stubs-dry-run"})
            # stand-ins for the schemas registered on the real cluster
            sr.register_schema(f"{LOGISTICS_ORDERS_TOPIC}-value", Schema(LOGISTICS_ORDER_SCHEMA, "AVRO"))
            sr.register_schema(f"{SHIPMENTS_TOPIC}-value", Schema(SHIPMENT_SCHEMA, "AVRO"))
            self._producer = None
        else:
            sr = SchemaRegistryClient(settings.schema_registry_conf())
            self._sr = sr
            self._producer = Producer({
                **settings.kafka_conf(),
                "client.id": "stubs-store-backend",
                "acks": "all",
                "linger.ms": 5,
            })

        own = {"auto.register.schemas": True}
        existing = {"auto.register.schemas": False, "use.latest.version": True}
        self._value_serializers = {
            CLICKSTREAM_TOPIC: AvroSerializer(sr, CLICKSTREAM_SCHEMA, conf=own),
            LOGISTICS_ORDERS_TOPIC: AvroSerializer(sr, LOGISTICS_ORDER_SCHEMA, conf=existing),
            SHIPMENTS_TOPIC: AvroSerializer(sr, SHIPMENT_SCHEMA, conf=existing),
        }
        self._key_serializer = StringSerializer("utf_8")

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        if self.dry_run:
            reason = "DRY_RUN=true" if self.settings.dry_run_requested else f"missing {', '.join(self.settings.missing)}"
            log.warning("DRY RUN (%s): events are validated against the Avro schemas and logged, not sent to Kafka.", reason)
            return
        self._poller = threading.Thread(target=self._poll_loop, name="kafka-poll", daemon=True)
        self._poller.start()
        threading.Thread(target=self._check_connection, name="kafka-check", daemon=True).start()

    def close(self) -> None:
        self._stop.set()
        if self._producer is not None:
            remaining = self._producer.flush(10)
            if remaining:
                log.error("%d event(s) were not delivered before shutdown", remaining)

    def flush(self, timeout: float = 15.0) -> int:
        return 0 if self._producer is None else self._producer.flush(timeout)

    def _poll_loop(self) -> None:
        while not self._stop.is_set():
            self._producer.poll(0.2)

    def _check_connection(self) -> None:
        try:
            md = self._producer.list_topics(timeout=15)
            missing = [t for t in ALL_TOPICS if t not in md.topics]
            self.connection = {
                "state": "connected",
                "detail": f"{len(md.brokers)} broker(s) reachable",
                "missing_topics": missing,
            }
            self._register_own_schema()
            if missing:
                log.warning("Topics not found: %s. Run: python scripts/create_topics.py", ", ".join(missing))
            else:
                log.info("Connected to Kafka; topics present.")
        except KafkaException as exc:
            self.connection = {"state": "error", "detail": str(exc), "missing_topics": []}
            log.error("Could not reach Kafka: %s", exc)

    def _register_own_schema(self) -> None:
        """Also at startup (not only on the first event); scripts/create_topics.py does the same."""
        for ok, message in register_schemas(self._sr):
            (log.info if ok else log.error)(message)

    # ------------------------------------------------------------------ producing
    def send_clickstream(self, event: dict) -> dict:
        return self._send(CLICKSTREAM_TOPIC, event, {
            "event_type": event["event_type"],
            "cart_value": event["cart_value"],
            "product_name": event.get("product_name"),
            "quantity": event.get("quantity"),
            "page": event.get("page"),
        })

    def send_logistics_order(self, event: dict, session_id: str, company_name: str) -> dict:
        return self._send(LOGISTICS_ORDERS_TOPIC, event, {
            "event_type": "logistics_order_created",
            "cart_value": event["order_value"],
            "product_name": f"#{event['order_id']}: {event['sku']} from {event['warehouse_id']}",
            "quantity": event["quantity"],
            "page": None,
        }, key=str(event["order_id"]), session_id=session_id, company_name=company_name, event_time=event["created_at"])

    def send_shipment_status(self, event: dict, session_id: str, company_name: str, order_value: float) -> dict:
        reason = f", {event['delay_reason']}" if event.get("delay_reason") else ""
        return self._send(SHIPMENTS_TOPIC, event, {
            "event_type": f"shipment_{event['status'].lower()}",
            "cart_value": order_value,
            "product_name": f"#{event['order_id']} shipment {event['shipment_id']} ({event['carrier']}{reason})",
            "quantity": None,
            "page": None,
        }, key=str(event["order_id"]), session_id=session_id, company_name=company_name, event_time=event["event_time"])

    def _send(self, topic: str, event: dict, summary: dict, *, key: str | None = None, session_id: str | None = None,
              company_name: str | None = None, event_time: int | None = None) -> dict:
        entry = {
            "seq": next(self._seq),
            "topic": topic,
            "session_id": session_id or event["session_id"],
            "account_id": event.get("account_id"),
            "company_name": company_name or event.get("company_name"),
            "event_time": event_time or event["event_time"],
            "status": "pending",
            "detail": "",
            **summary,
        }
        with self._log_lock:
            self._log.appendleft(entry)

        key = key or event["session_id"]
        try:
            value = self._value_serializers[topic](event, SerializationContext(topic, MessageField.VALUE))
            key_bytes = self._key_serializer(key, SerializationContext(topic, MessageField.KEY))
        except Exception as exc:  # SerializationError, SR auth/network errors
            self._mark(entry, "error", f"serialization: {exc}")
            log.error("Serialization failed for %s on %s: %s", summary["event_type"], topic, exc)
            return entry

        if self.dry_run:
            self._mark(entry, "dry_run", f"{len(value)} bytes Avro")
            log.info("[DRY RUN] %s key=%s %s", topic, key, json.dumps(event, default=str))
            return entry

        def on_delivery(err, msg):
            if err is not None:
                self._mark(entry, "error", str(err))
                log.error("Delivery failed for %s: %s", summary["event_type"], err)
            else:
                self._mark(entry, "delivered", f"partition {msg.partition()} offset {msg.offset()}")
                log.info("Delivered %s -> %s [%d] @ %d", summary["event_type"], topic, msg.partition(), msg.offset())

        try:
            self._producer.produce(topic, key=key_bytes, value=value, on_delivery=on_delivery)
        except (BufferError, KafkaException) as exc:
            self._mark(entry, "error", f"produce: {exc}")
            log.error("Produce failed for %s: %s", summary["event_type"], exc)
        return entry

    def _mark(self, entry: dict, status: str, detail: str) -> None:
        with self._log_lock:
            entry["status"] = status
            entry["detail"] = detail

    # ------------------------------------------------------------------ presenter log
    def recent(self) -> list[dict]:
        with self._log_lock:
            return [dict(e) for e in self._log]

    def clear_log(self) -> None:
        with self._log_lock:
            self._log.clear()


def now_millis() -> int:
    return int(time.time() * 1000)


def iso(millis: int) -> str:
    return datetime.fromtimestamp(millis / 1000, tz=timezone.utc).isoformat()
