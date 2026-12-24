from datetime import timedelta

import httpx
import pytest

from slsaw.ingestion import signals
from slsaw.schema import utcnow


def http(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def ports_reply(last_week: int):
    today = utcnow().date()

    def handler(request):
        rows = [
            {
                "attributes": {
                    "date": (today - timedelta(days=i)).isoformat(),
                    "portcalls": last_week if i < 7 else 10 + i % 3,
                }
            }
            for i in range(400)
        ]
        return httpx.Response(200, json={"features": rows})

    return handler


def test_port_slump_is_flagged_and_a_busy_week_is_not():
    slump = signals.port_calls(http(ports_reply(2)))[0]
    assert slump.severity == "critical"
    assert "below" in slump.detail
    assert len(slump.series) == 90
    assert signals.port_calls(http(ports_reply(20)))[0].severity == "info"


def test_rupee_skips_missing_days():
    def handler(request):
        day = request.url.path.split("@")[-1].split("/")[0]
        if day.endswith("5"):
            return httpx.Response(404)
        return httpx.Response(200, json={"usd": {"lkr": 333.0 + int(day[-1]) / 10}})

    (found,) = signals.rupee(http(handler))
    assert found.unit == "LKR per USD"
    assert found.severity == "info"


@pytest.mark.parametrize(
    ("place", "magnitude", "severity"),
    [((8.0, 81.0), 5.6, "warning"), ((-2.0, 95.0), 5.2, "info"), ((3.3, 95.9), 7.9, "warning")],
)
def test_earthquake_severity_depends_on_size_and_distance(place, magnitude, severity):
    feature = {
        "id": "q",
        "geometry": {"coordinates": [place[1], place[0], 10]},
        "properties": {"mag": magnitude, "place": "sea", "time": 1_798_000_000_000, "url": "u", "tsunami": 0},
    }
    (found,) = signals.earthquakes(http(lambda r: httpx.Response(200, json={"features": [feature]})))
    assert found.severity == severity


def test_distance():
    assert signals.distance_km(6.93, 79.86, (7.29, 80.63)) == pytest.approx(94, abs=3)  # Colombo to Kandy
