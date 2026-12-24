"""Wire the parts together for each process role."""

from __future__ import annotations

import logging
from collections.abc import Callable
from threading import Event, Thread

from slsaw.config import Settings
from slsaw.jobs import InsightsJob, NewsJob, RetentionJob, RiskJob, SignalsJob, run_every
from slsaw.ml.encoder import Encoder
from slsaw.ml.news_model import NewsModel
from slsaw.storage.base import Store, open_store
from slsaw.streaming.bus import RAW, Bus, open_bus, wait_until_ready
from slsaw.streaming.processor import Processor

logger = logging.getLogger(__name__)
DAY = 86400


class Runtime:
    """Shared resources, created on first use so each role loads only what it needs."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.stop = Event()
        self.threads: list[Thread] = []
        self.store: Store = open_store(settings)
        self._bus: Bus | None = None
        self._encoder: Encoder | None = None
        self._news_model: NewsModel | None = None

    @property
    def bus(self) -> Bus:
        if self._bus is None:
            self._bus = open_bus(self.settings)
        return self._bus

    @property
    def encoder(self) -> Encoder:
        if self._encoder is None:
            self._encoder = Encoder(self.settings.encoder_dir, self.settings.encoder_threads)
        return self._encoder

    @property
    def news_model(self) -> NewsModel:
        if self._news_model is None:
            self._news_model = NewsModel(self.settings.models_dir / "news" / "heads.npz")
        return self._news_model

    def prepare(self, needs_bus: bool = True) -> None:
        wait_until_ready(self.store.ping, "store")
        self.store.setup()
        if needs_bus:
            wait_until_ready(self.bus.setup, "message bus")

    def _thread(self, name: str, target: Callable[[], None]) -> None:
        thread = Thread(target=target, name=name, daemon=True)
        thread.start()
        self.threads.append(thread)

    def start_ingest(self) -> None:
        job = NewsJob(self.settings, self.store, self.bus)
        self.threads.append(run_every("news", self.settings.news_interval_seconds, job, self.stop))
        self._thread("backfill", job.backfill)

    def start_process(self) -> None:
        processor = Processor(self.store, self.bus, self.encoder, self.news_model)
        self._thread(
            "processor", lambda: self.bus.consume(RAW, "slsaw-processor", processor.handle, self.stop)
        )

    def start_analyse(self) -> None:
        s = self.settings
        for name, seconds, job in (
            ("signals", s.signals_interval_seconds, SignalsJob(s, self.store)),
            ("risk", s.risk_interval_seconds, RiskJob(s, self.store)),
            ("insights", s.insights_interval_seconds, InsightsJob(self.store)),
            ("retention", DAY, RetentionJob(s, self.store)),
        ):
            warmup = 300 if name == "insights" else 0
            self.threads.append(run_every(name, seconds, job, self.stop, warmup=warmup))

    def shutdown(self) -> None:
        self.stop.set()
        for thread in self.threads:
            thread.join(timeout=10)
        if self._bus is not None:
            self._bus.flush()
        logger.info("stopped")
