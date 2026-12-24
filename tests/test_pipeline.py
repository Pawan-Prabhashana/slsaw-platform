import threading
import time

import pytest

from slsaw.storage.memory import MemoryStore
from slsaw.streaming.bus import DEAD, RAW, STORIES, MemoryBus
from slsaw.streaming.processor import Processor


class RecordingBus(MemoryBus):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list[tuple[str, dict]] = []

    def publish(self, topic, key, message):
        self.sent.append((topic, message))
        super().publish(topic, key, message)


@pytest.fixture
def setup(encoder, news_model):
    store, bus = MemoryStore(), RecordingBus()
    return store, bus, Processor(store, bus, encoder, news_model)


def test_enriches_stores_and_announces(setup, raw):
    store, bus, processor = setup
    processor.handle([raw("Bus overturns in Maskeliya").model_dump(mode="json")])
    assert store.counts() == {"articles": 1, "stories": 1}
    (story,), total = store.stories()
    assert total == 1
    assert story.districts == ["LK23"]
    topics = [topic for topic, _ in bus.sent]
    assert topics == [STORIES]
    assert "centroid" not in bus.sent[0][1]


def test_redelivery_is_harmless(setup, raw):
    store, _, processor = setup
    message = raw("Landslide warning for Badulla").model_dump(mode="json")
    processor.handle([message, message])
    processor.handle([message])
    assert store.counts()["articles"] == 1
    assert store.stories()[0][0].article_count == 1


def test_bad_message_goes_to_the_dead_letter_topic(setup, raw):
    store, bus, processor = setup
    processor.handle([{"id": "x", "title": ""}, raw("A good report").model_dump(mode="json")])
    assert store.counts()["articles"] == 1
    assert [t for t, _ in bus.sent].count(DEAD) == 1


def test_stories_survive_a_restart(setup, raw, encoder, news_model):
    store, bus, processor = setup
    processor.handle([raw("Fuel prices to rise from midnight").model_dump(mode="json")])
    restarted = Processor(store, bus, encoder, news_model)
    restarted.handle([raw("Fuel prices to rise from midnight", outlet="island").model_dump(mode="json")])
    assert store.stories()[0][0].article_count == 2


def test_crash_between_writes_is_repaired_by_the_retry(setup, raw):
    store, bus, processor = setup
    message = raw("Water cut in Colombo tomorrow").model_dump(mode="json")
    broken = {"id": "x", "title": ""}
    save, calls = store.save_articles, []

    def fail_once(articles):
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError("store went away")
        save(articles)

    store.save_articles = fail_once
    with pytest.raises(ConnectionError):
        processor.handle([message, broken])
    processor.handle([message, broken])
    assert store.counts() == {"articles": 1, "stories": 1}
    assert store.stories()[0][0].article_count == 1
    assert [t for t, _ in bus.sent].count(DEAD) == 1


def test_memory_bus_keeps_early_messages_and_retries_failures():
    bus, stop, got, failures = MemoryBus(), threading.Event(), [], iter([True, False])
    bus.publish(RAW, "a", {"n": 1})  # before anyone is listening

    def handler(batch):
        if next(failures, False):
            raise RuntimeError("first delivery fails")
        got.extend(batch)

    thread = threading.Thread(target=bus.consume, args=(RAW, "g", handler, stop))
    thread.start()
    deadline = time.monotonic() + 5
    while not got and time.monotonic() < deadline:
        time.sleep(0.05)
    stop.set()
    thread.join(3)
    assert got == [{"n": 1}]
