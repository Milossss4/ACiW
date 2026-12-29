import json
import logging
from typing import Any

from aiokafka import AIOKafkaProducer

from shared.events.envelope import EventEnvelope
from shared.logging import get_correlation_id

logger = logging.getLogger(__name__)


class KafkaEventProducer:
    def __init__(
        self,
        bootstrap_servers: str,
        service_name: str,
        enabled: bool = True,
    ) -> None:
        self._bootstrap_servers = bootstrap_servers
        self._service_name = service_name
        self._enabled = enabled
        self._producer: AIOKafkaProducer | None = None

    async def start(self) -> None:
        if not self._enabled:
            logger.info("Kafka producer disabled for %s", self._service_name)
            return
        self._producer = AIOKafkaProducer(
            bootstrap_servers=self._bootstrap_servers,
            value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
        )
        try:
            await self._producer.start()
            logger.info("Kafka producer started (%s)", self._bootstrap_servers)
        except Exception:
            logger.exception("Failed to start Kafka producer; events will be dropped until reconnect")
            self._producer = None

    async def stop(self) -> None:
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None

    async def publish(
        self,
        topic: str,
        payload: dict[str, Any],
        key: str | None = None,
        event_type: str | None = None,
    ) -> EventEnvelope:
        envelope = EventEnvelope(
            event_type=event_type or topic,
            producer=self._service_name,
            correlation_id=get_correlation_id(),
            payload=payload,
        )
        if not self._enabled or self._producer is None:
            logger.debug("Kafka disabled/unconnected; skipped event %s on %s", envelope.event_id, topic)
            return envelope

        try:
            await self._producer.send_and_wait(
                topic=topic,
                key=key,
                value=envelope.model_dump(mode="json"),
            )
            logger.info("Published event %s to topic %s", envelope.event_id, topic)
        except Exception:
            logger.exception("Failed to publish event %s to topic %s", envelope.event_id, topic)
        return envelope

    @property
    def is_connected(self) -> bool:
        return (not self._enabled) or (self._producer is not None)
