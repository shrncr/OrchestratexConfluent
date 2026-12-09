"""Create the topics the store writes to on Confluent Cloud (1 partition each), if missing,
and register their value schemas.

Existing topics are left exactly as they are. On a fresh lab cluster this creates all three.
It then registers the schemas (the same step the backend repeats at startup):
- store.clickstream.events-value: the store's own schema;
- logistics.*-value: the bundled schema, ONLY if that subject does not exist yet.
With the schemas in place, both Flink statements in ../flink/ can be created right away, before
the store has ever run. logistics.orders.at-risk and store.carts.abandoned are created by them.

Run from backend/:  python scripts/create_topics.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from confluent_kafka.admin import AdminClient, NewTopic  # noqa: E402
from confluent_kafka.schema_registry import SchemaRegistryClient  # noqa: E402

from app.config import CLICKSTREAM_TOPIC, LOGISTICS_ORDERS_TOPIC, SHIPMENTS_TOPIC, settings  # noqa: E402
from app.producer import register_schemas  # noqa: E402

TOPICS = [CLICKSTREAM_TOPIC, LOGISTICS_ORDERS_TOPIC, SHIPMENTS_TOPIC]
PARTITIONS = 1
REPLICATION_FACTOR = 3  # Confluent Cloud requires 3


def create_topics() -> bool:
    admin = AdminClient(settings.kafka_conf())
    existing = set(admin.list_topics(timeout=20).topics)

    to_create = [t for t in TOPICS if t not in existing]
    for t in TOPICS:
        if t in existing:
            print(f"exists   {t}")
    if not to_create:
        return True

    futures = admin.create_topics(
        [NewTopic(t, num_partitions=PARTITIONS, replication_factor=REPLICATION_FACTOR) for t in to_create]
    )
    ok = True
    for topic, future in futures.items():
        try:
            future.result()
            print(f"created  {topic} ({PARTITIONS} partition)")
        except Exception as exc:  # TopicExistsError on a race, auth errors, quota
            if "TOPIC_ALREADY_EXISTS" in str(exc):
                print(f"exists   {topic}")
            else:
                print(f"FAILED   {topic}: {exc}")
                ok = False
    return ok


def main() -> int:
    if settings.missing:
        print(f"Missing settings in .env: {', '.join(settings.missing)}")
        return 1

    topics_ok = create_topics()

    print("\nSchemas:")
    schemas_ok = True
    for ok, message in register_schemas(SchemaRegistryClient(settings.schema_registry_conf())):
        print(f"{'ok      ' if ok else 'FAILED  '} {message}")
        schemas_ok = schemas_ok and ok
    if not schemas_ok:
        print("Check SCHEMA_REGISTRY_URL and the Schema Registry API key (SR_API_KEY / SR_API_SECRET).")

    if topics_ok and schemas_ok:
        print("\nReady: you can create the two Flink statements in ../flink/ now.")
    return 0 if topics_ok and schemas_ok else 1


if __name__ == "__main__":
    sys.exit(main())
