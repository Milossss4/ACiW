import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

from aiokafka import AIOKafkaConsumer

from shared.events.envelope import EventEnvelope

logger = logging.getLogger(__name__)

EventHandler = Callable[[str, EventEnvelope], Awaitable[None]]


class KafkaEventConsumer:
    def __init__(
        self,
        bootstrap_servers: str,
        topics: list[str],
        group_id: str,
        handler: EventHandler,
        enabled: bool = True,
    ) -> None:
        self._bootstrap_servers = bootstrap_servers
        self._topics = topics
        self._group_id = group_id
        self._handler = handler
        self._enabled = enabled
        self._consumer: AIOKafkaConsumer | None = None
        self._task: asyncio.Task[None] | None = None
        self._stopping = False

    async def start(self) -> None:
        if not self._enabled:
            logger.info("Kafka consumer disabled for group %s", self._group_id)
            return
        self._stopping = False
        self._task = asyncio.create_task(self._run_loop(), name=f"kafka-consumer-{self._group_id}")

    async def _run_loop(self) -> None:
        while not self._stopping:
            try:
                self._consumer = AIOKafkaConsumer(
                    *self._topics,
                    bootstrap_servers=self._bootstrap_servers,
                    group_id=self._group_id,
                    auto_offset_reset="earliest",
                    enable_auto_commit=True,
                    value_deserializer=lambda v: json.loads(v.decode("utf-8")),
                )
                await self._consumer.start()
                logger.info(
                    "Kafka consumer started for group %s on topics %s",
                    self._group_id,
                    self._topics,
                )
                async for msg in self._consumer:
                    if self._stopping:
                        break
                    try:
                        envelope = EventEnvelope.model_validate(msg.value)
                        await self._handler(msg.topic, envelope)
                    except Exception:
                        logger.exception(
                            "Error processing Kafka message from topic %s offset %s",
                            msg.topic,
                            msg.offset,
                        )
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Kafka consumer loop error; retrying in 5s")
                await asyncio.sleep(5)
            finally:
                if self._consumer is not None:
                    try:
                        await self._consumer.stop()
                    except Exception:
                        pass
                    self._consumer = None

    async def stop(self) -> None:
        self._stopping = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
