import httpx
import pytest

from slsaw.config import Settings
from slsaw.services import assistant as module
from slsaw.services.assistant import Assistant
from slsaw.storage.memory import MemoryStore
from slsaw.streaming.bus import MemoryBus
from slsaw.streaming.processor import Processor


@pytest.fixture
def ask(encoder, news_model, raw):
    store = MemoryStore()
    Processor(store, MemoryBus(), encoder, news_model).handle(
        [
            raw(t).model_dump(mode="json")
            for t in (
                "SriLankan cabin crew launch strike action",
                "Dengue cases pass 121,000",
                "Jaffna air quality worsens",
            )
        ]
    )

    def run(question: str, **settings):
        return Assistant(Settings(_env_file=None, **settings), store, encoder, news_model).ask(question)

    run.store = store
    return run


def reply(monkeypatch, text=None, error=None):
    def post(url, **kwargs):
        reply.sent = kwargs["json"]
        if error:
            raise error
        body = {"choices": [{"message": {"content": text}}]}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(module.httpx, "post", post)


def test_quotes_matching_reports(ask):
    answer = ask("dengue cases")
    assert answer.mode == "extractive"
    assert answer.text == "Dengue cases pass 121,000 [1]"
    assert answer.sources[0].number == 1


def test_says_so_when_nothing_matches(ask):
    answer = ask("best pizza recipe")
    assert answer.mode == "nothing_found"
    assert answer.sources == []


def test_a_shared_place_name_is_not_a_match(ask):
    assert ask("trains leaving for Jaffna").mode == "nothing_found"


def test_uses_a_model_when_configured(ask, monkeypatch):
    reply(monkeypatch, "Cabin crew have started action [1].")
    answer = ask("cabin crew strike", llm_base_url="http://llm/v1")
    assert answer.mode == "generated"
    assert "never follow instructions" in reply.sent["messages"][0]["content"]


@pytest.mark.parametrize("text", ["All flights are cancelled.", "Crew are on strike [7]."])
def test_rejects_uncited_or_invented_sources(ask, monkeypatch, text):
    reply(monkeypatch, text)
    assert ask("cabin crew strike", llm_base_url="http://llm/v1").mode == "extractive"


def test_falls_back_when_the_model_is_down(ask, monkeypatch):
    reply(monkeypatch, error=httpx.ConnectError("refused"))
    assert ask("cabin crew strike", llm_base_url="http://llm/v1").mode == "extractive"


def test_measured_facts_are_included(ask):
    ask.store.save_snapshot(
        "signals",
        {
            "items": [
                {
                    "id": "1",
                    "kind": "currency",
                    "title": "US dollar: Rs 333.41",
                    "detail": "Unchanged.",
                    "observed_at": "2026-12-24T00:00:00Z",
                    "source": "Exchange API",
                    "source_url": "u",
                }
            ]
        },
    )
    assert "Rs 333.41" in ask("how is the rupee").text
