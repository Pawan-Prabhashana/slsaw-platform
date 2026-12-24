import pytest
from fastapi.testclient import TestClient

from slsaw import runtime as runtime_module
from slsaw.api.main import create_app
from slsaw.config import Settings
from slsaw.schema import utcnow
from slsaw.streaming.processor import Processor
from tests.conftest import ROOT, FakeEncoder


@pytest.fixture
def client(monkeypatch, raw):
    monkeypatch.setattr(runtime_module, "Encoder", lambda *_: FakeEncoder())
    app = create_app(Settings(_env_file=None, models_dir=ROOT / "models", rate_limit_per_minute=20))
    with TestClient(app) as test_client:
        runtime = app.state.runtime
        processor = Processor(runtime.store, runtime.bus, runtime.encoder, runtime.news_model)
        titles = ["Bus overturns in Maskeliya", "Dengue cases pass 121,000", "Fuel prices to rise"]
        processor.handle([raw(t).model_dump(mode="json") for t in titles])
        yield test_client


def test_health_and_metrics(client):
    assert client.get("/health/live").json()["status"] == "ok"
    assert client.get("/health/ready").status_code == 200
    assert "slsaw_articles_processed_total" in client.get("/metrics").text


def test_stories_filter_and_hide_vectors(client):
    page = client.get("/api/v1/stories").json()
    assert page["total"] == 3
    assert "centroid" not in page["items"][0]
    only = client.get("/api/v1/stories", params={"district": "LK23"}).json()
    assert [s["title"] for s in only["items"]] == ["Bus overturns in Maskeliya"]
    story = only["items"][0]
    assert client.get(f"/api/v1/stories/{story['id']}").json()["title"] == story["title"]


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/api/v1/stories?district=XX99", 422),
        ("/api/v1/stories?topic=nonsense", 422),
        ("/api/v1/stories?limit=1000", 422),
        ("/api/v1/stories/unknown", 404),
        ("/api/v1/search?q=a", 422),
        ("/api/v1/risk", 503),  # the risk job has not run yet
        ("/api/v1/overview", 503),
    ],
)
def test_errors_are_specific(client, path, status):
    response = client.get(path)
    assert response.status_code == status
    assert response.json()["detail"]


def test_search_and_ask(client):
    hits = client.get("/api/v1/search", params={"q": "dengue cases"}).json()
    assert hits[0]["title"].startswith("Dengue")
    answer = client.post("/api/v1/ask", json={"question": "dengue cases"}).json()
    assert answer["sources"]
    assert client.post("/api/v1/ask", json={"question": "  "}).status_code == 422


def test_model_endpoints_are_rate_limited(client):
    codes = [client.get("/api/v1/search", params={"q": "dengue"}).status_code for _ in range(12)]
    assert codes[0] == 200
    assert codes[-1] == 429
    assert client.get("/api/v1/stories").status_code == 200


def test_reference_endpoints(client):
    assert len(client.get("/api/v1/districts").json()) == 25
    assert set(client.get("/api/v1/models").json()) == {"flood", "news"}
    assert len(client.get("/api/v1/risk/replay/ditwah").json()["days"]) == 14


def test_overview_snapshot_round_trip(client):
    client.app.state.runtime.store.save_snapshot(
        "overview",
        {"updated_at": utcnow().isoformat(), "conditions": [], "activity": [], "insights": []},
    )
    assert client.get("/api/v1/overview").status_code == 200
