"""Message bus: Kafka in the full stack, an in-process queue in single-container mode."""

from __future__ import annotations

import json
import logging
import queue
import time
from collections.abc import Callable
from threading import Event, Lock
from typing import Any, Protocol

from slsaw.config import Settings
from slsaw.metrics import BATCH_FAILURES, DEAD_LETTERS

logger = logging.getLogger(__name__)

RAW = "slsaw.articles.raw"
DEAD = "slsaw.articles.dead"
STORIES = "slsaw.stories.updated"
TOPICS = (RAW, DEAD, STORIES)

Message = dict[str, Any]
BatchHandler = Callable[[list[Message]], None]


class Bus(Protocol):
    def setup(self) -> None: ...

    def publish(self, topic: str, key: str, message: Message) -> None: ...

    def flush(self) -> None: ...

    def consume(
        self, topic: str, group: str, handler: BatchHandler, stop: Event, *, latest: bool = False
    ) -> None:
        """Deliver batches until `stop` is set. A batch is acknowledged only after it succeeds."""
        ...


def _deliver(handler: BatchHandler, batch: list[Message], stop: Event) -> bool:
    """Retry a batch until it succeeds. The store being down must not lose messages."""
    delay = 1.0
    while not stop.is_set():
        try:
            handler(batch)
            return True
        except Exception:
            BATCH_FAILURES.inc()
            logger.exception("batch of %d failed, retrying in %.0fs", len(batch), delay)
            stop.wait(delay)
            delay = min(delay * 2, 30)
    return False


class MemoryBus:
    def __init__(self) -> None:
        self._queues: dict[str, list[queue.Queue[Message]]] = {}
        self._backlog: dict[str, list[Message]] = {}
        self._lock = Lock()

    def setup(self) -> None:
        return None

    def publish(self, topic: str, key: str, message: Message) -> None:
        with self._lock:
            subscribers = self._queues.get(topic)
            if subscribers:
                for target in subscribers:
                    target.put(message)
            elif topic == RAW:  # nobody listening yet: hold on to it, as Kafka would
                self._backlog.setdefault(topic, []).append(message)

    def flush(self) -> None:
        return None

    def consume(
        self, topic: str, group: str, handler: BatchHandler, stop: Event, *, latest: bool = False
    ) -> None:
        inbox: queue.Queue[Message] = queue.Queue()
        with self._lock:
            for message in self._backlog.pop(topic, []):
                inbox.put(message)
            self._queues.setdefault(topic, []).append(inbox)
        try:
            while not stop.is_set():
                try:
                    batch = [inbox.get(timeout=0.5)]
                except queue.Empty:
                    continue
                while len(batch) < 64:
                    try:
                        batch.append(inbox.get_nowait())
                    except queue.Empty:
                        break
                _deliver(handler, batch, stop)
        finally:
            with self._lock:
                self._queues[topic].remove(inbox)


class KafkaBus:
    def __init__(self, settings: Settings) -> None:
        from confluent_kafka import Producer

        self._brokers = settings.kafka_brokers
        self._producer = Producer(
            {
                "bootstrap.servers": self._brokers,
                "enable.idempotence": True,
                "compression.type": "zstd",
                "linger.ms": 50,
            }
        )

    def setup(self) -> None:
        from confluent_kafka import KafkaError, KafkaException
        from confluent_kafka.admin import AdminClient, NewTopic

        admin = AdminClient({"bootstrap.servers": self._brokers})
        week = str(7 * 24 * 3600 * 1000)
        # One partition: stories are built in order by a single processor.
        wanted = [NewTopic(name, 1, 1, config={"retention.ms": week}) for name in TOPICS]
        for name, future in admin.create_topics(wanted).items():
            try:
                future.result(30)
                logger.info("created topic %s", name)
            except KafkaException as error:
                if error.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
                    raise

    def publish(self, topic: str, key: str, message: Message) -> None:
        body = json.dumps(message, ensure_ascii=False).encode()
        while True:
            try:
                self._producer.produce(topic, value=body, key=key.encode(), on_delivery=_log_failure)
                break
            except BufferError:
                self._producer.poll(0.5)
        self._producer.poll(0)

    def flush(self) -> None:
        self._producer.flush(30)

    def consume(
        self, topic: str, group: str, handler: BatchHandler, stop: Event, *, latest: bool = False
    ) -> None:
        from confluent_kafka import Consumer, KafkaError

        consumer = Consumer(
            {
                "bootstrap.servers": self._brokers,
                "group.id": group,
                "enable.auto.commit": False,
                "auto.offset.reset": "latest" if latest else "earliest",
                # Long enough for a store outage to be ridden out inside _deliver.
                "max.poll.interval.ms": 900_000,
            }
        )
        consumer.subscribe([topic])
        try:
            while not stop.is_set():
                records = consumer.consume(64, timeout=1.0)
                batch: list[Message] = []
                for record in records:
                    error = record.error()
                    if error is not None:
                        if error.code() not in (KafkaError._PARTITION_EOF, KafkaError.UNKNOWN_TOPIC_OR_PART):
                            logger.warning("consumer: %s", error)
                        continue
                    try:
                        message = json.loads(record.value() or b"")
                        if not isinstance(message, dict):
                            raise ValueError("not an object")
                        batch.append(message)
                    except ValueError:
                        DEAD_LETTERS.inc()
                        self._producer.produce(DEAD, value=record.value(), key=record.key())
                if batch and not _deliver(handler, batch, stop):
                    break  # shutting down with the batch unacknowledged: it is redelivered
                if records:
                    consumer.commit(asynchronous=False)
        finally:
            consumer.close()


def _log_failure(error: Any, _message: Any) -> None:
    if error is not None:
        logger.error("kafka delivery failed: %s", error)


def open_bus(settings: Settings) -> Bus:
    return KafkaBus(settings) if settings.bus == "kafka" else MemoryBus()


def wait_until_ready(check: Callable[[], Any], name: str, timeout: float = 180) -> None:
    """Block until a dependency answers, so start order does not matter."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            if check() is not False:
                return
        except Exception as error:
            last: object = error
        else:
            last = "not ready"
        if time.monotonic() > deadline:
            raise TimeoutError(f"{name} not ready after {timeout:.0f}s: {last}")
        logger.info("waiting for %s", name)
        time.sleep(3)
