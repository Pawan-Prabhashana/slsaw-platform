"""Runs against real Elasticsearch and Kafka: `pytest -m integration` with the stack up."""

import threading
import time
import uuid
from datetime import timedelta

import pytest

from slsaw.config import Settings
from slsaw.schema import utcnow
from slsaw.storage import elastic
from slsaw.streaming import bus as bus_module
from slsaw.streaming.processor import Processor

pytestmark = pytest.mark.integration


@pytest.fixture
def store(monkeypatch):
    prefix = f"test-{uuid.uuid4().hex[:6]}"
    names = {n: f"{prefix}-{n.lower()}" for n in ("ARTICLES", "STORIES", "SNAPSHOTS")}
    mappings = {names[n]: elastic.MAPPINGS[getattr(elastic, n)] for n in names}
    for key, value in names.items():
        monkeypatch.setattr(elastic, key, value)
    monkeypatch.setattr(elastic, "MAPPINGS", mappings)
    made = elastic.ElasticStore(Settings(_env_file=None))
    made.setup()
    yield made
    made._es.indices.delete(index=",".join(names.values()))


def test_store_and_pipeline(store, encoder, news_model, raw):
    processor = Processor(store, bus_module.MemoryBus(), encoder, news_model)
    items = [
        raw("Bus overturns in Maskeliya"),
        raw("Dengue cases pass 121,000"),
        raw("නොවැම්බරේ උද්ධමනය 9.8%ට නගී", outlet="divaina"),
        raw("Old report", hours_ago=24 * 90),
    ]
    processor.handle([i.model_dump(mode="json") for i in items])
    assert store.counts() == {"articles": 4, "stories": 4}
    assert store.known_ids([items[0].id, "missing"]) == {items[0].id}

    found, total = store.stories(district="LK23")
    assert (total, found[0].title) == (1, "Bus overturns in Maskeliya")
    assert store.get_story(found[0].id).headlines[0].url == items[0].url
    assert len(store.open_stories(utcnow() - timedelta(days=1))) == 3

    for query in ("dengue", "උද්ධමනය"):
        vector = news_model.align_query(encoder.encode([query])[0], "en")
        assert query in store.search(query, vector.tolist())[0][0].title.lower()

    assert len(store.article_times(utcnow() - timedelta(days=1))) == 3
    store.save_snapshot("risk", {"a": [1, 2]})
    assert store.get_snapshot("risk") == {"a": [1, 2]}
    assert store.get_snapshot("nothing") is None
    assert store.delete_older_than(utcnow() - timedelta(days=60)) == 2


def test_kafka_delivers_every_message_once_the_handler_recovers(monkeypatch):
    topic = f"test.{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(bus_module, "TOPICS", (topic,))
    bus = bus_module.KafkaBus(Settings(_env_file=None, kafka_brokers="localhost:29092"))
    bus.setup()
    bus.setup()  # creating topics twice must be harmless
    for n in range(100):
        bus.publish(topic, str(n), {"n": n})
    bus.flush()
    stop, got, failed = threading.Event(), [], []

    def handler(batch):
        if not failed:
            failed.append(1)
            raise RuntimeError("store down")
        got.extend(m["n"] for m in batch)

    thread = threading.Thread(target=bus.consume, args=(topic, f"g-{topic}", handler, stop))
    thread.start()
    deadline = time.monotonic() + 45
    while len(got) < 100 and time.monotonic() < deadline:
        time.sleep(0.2)
    stop.set()
    thread.join(10)
    assert got == list(range(100))
