"""Settings loaded from the repo-root .env file (or the process environment)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

CLICKSTREAM_TOPIC = "store.clickstream.events"

# Existing logistics topics (created outside this repo, schemas already registered).
# The store writes to them with the registered schema as-is and never registers a new version.
LOGISTICS_ORDERS_TOPIC = "logistics.orders.created"
SHIPMENTS_TOPIC = "logistics.shipments.status-changed"


def _flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    bootstrap_servers: str
    kafka_api_key: str
    kafka_api_secret: str
    schema_registry_url: str
    sr_api_key: str
    sr_api_secret: str
    dry_run_requested: bool

    @property
    def missing(self) -> list[str]:
        names = {
            "BOOTSTRAP_SERVERS": self.bootstrap_servers,
            "KAFKA_API_KEY": self.kafka_api_key,
            "KAFKA_API_SECRET": self.kafka_api_secret,
            "SCHEMA_REGISTRY_URL": self.schema_registry_url,
            "SR_API_KEY": self.sr_api_key,
            "SR_API_SECRET": self.sr_api_secret,
        }
        return [k for k, v in names.items() if not v]

    @property
    def dry_run(self) -> bool:
        """Dry run when asked for explicitly, or when any credential is missing."""
        return self.dry_run_requested or bool(self.missing)

    def kafka_conf(self) -> dict:
        return {
            "bootstrap.servers": self.bootstrap_servers,
            "security.protocol": "SASL_SSL",
            "sasl.mechanisms": "PLAIN",
            "sasl.username": self.kafka_api_key,
            "sasl.password": self.kafka_api_secret,
        }

    def schema_registry_conf(self) -> dict:
        return {
            "url": self.schema_registry_url,
            "basic.auth.user.info": f"{self.sr_api_key}:{self.sr_api_secret}",
        }


def load_settings() -> Settings:
    return Settings(
        bootstrap_servers=os.getenv("BOOTSTRAP_SERVERS", "").strip(),
        kafka_api_key=os.getenv("KAFKA_API_KEY", "").strip(),
        kafka_api_secret=os.getenv("KAFKA_API_SECRET", "").strip(),
        schema_registry_url=os.getenv("SCHEMA_REGISTRY_URL", "").strip().rstrip("/"),
        sr_api_key=os.getenv("SR_API_KEY", "").strip(),
        sr_api_secret=os.getenv("SR_API_SECRET", "").strip(),
        dry_run_requested=_flag("DRY_RUN"),
    )


settings = load_settings()
