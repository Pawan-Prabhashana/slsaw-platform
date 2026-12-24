"""Measured signals from open data: ports, the rupee, hazards and search interest."""

from __future__ import annotations

import calendar
import logging
import math
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import feedparser
import httpx
import numpy as np

from slsaw.ingestion.http import get
from slsaw.ml.anomaly import change_score, severity_from_z, weekday_adjusted
from slsaw.schema import SeriesPoint, Severity, Signal, make_id, utcnow

logger = logging.getLogger(__name__)

PORTWATCH = (
    "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/"
    "Daily_Ports_Data/FeatureServer/0/query"
)
PORTS = {"port254": "Colombo", "port678": "Hambantota"}
CURRENCY = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{day}/v1/currencies/usd.min.json"
GDACS = "https://www.gdacs.org/xml/rss.xml"
USGS = "https://earthquake.usgs.gov/fdsnws/event/1/query"
TRENDS = "https://trends.google.com/trending/rss?geo=LK"
CENTRE = (7.87, 80.77)


def _at_midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


def distance_km(lat: float, lon: float, origin: tuple[float, float] = CENTRE) -> float:
    a1, o1, a2, o2 = map(math.radians, (*origin, lat, lon))
    h = math.sin((a2 - a1) / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin((o2 - o1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def port_calls(http: httpx.Client) -> list[Signal]:
    """Ships calling at Colombo and Hambantota, from satellite tracking (IMF PortWatch)."""
    signals = []
    for port_id, name in PORTS.items():
        rows = get(
            http,
            PORTWATCH,
            {
                "where": f"portid='{port_id}'",
                "outFields": "date,portcalls",
                "orderByFields": "date DESC",
                "resultRecordCount": 500,
                "f": "json",
            },
        ).json()["features"]
        points = sorted((str(r["attributes"]["date"])[:10], r["attributes"]["portcalls"]) for r in rows)
        found = weekday_adjusted(np.array([v for _, v in points]))
        if found is None:
            continue
        change = (found.value / found.expected - 1) * 100 if found.expected else 0.0
        if abs(change) < 1:
            detail = f"In line with the past-year norm of {found.expected:.1f} a day."
        else:
            side = "below" if change < 0 else "above"
            detail = f"{abs(change):.0f}% {side} the past-year norm of {found.expected:.1f} a day."
        severity = severity_from_z(found.z) if found.z < 0 else "info"
        signals.append(
            Signal(
                id=make_id("port", port_id),
                kind="port",
                title=f"{name} port: {found.value:.1f} ship calls a day",
                detail=detail,
                severity=severity,
                value=round(found.value, 2),
                expected=round(found.expected, 2),
                z_score=round(found.z, 2),
                unit="calls/day",
                observed_at=_at_midnight(date.fromisoformat(points[-1][0])),
                source="IMF PortWatch",
                source_url=f"https://portwatch.imf.org/pages/{port_id}",
                series=[SeriesPoint(date=date.fromisoformat(d), value=v) for d, v in points[-90:]],
            )
        )
    return signals


def rupee(http: httpx.Client, days: int = 60) -> list[Signal]:
    """Rupees per US dollar over the last two months."""
    points: list[tuple[date, float]] = []
    today = utcnow().date()
    for back in range(days, -1, -1):
        day = today - timedelta(days=back)
        try:
            rates = http.get(CURRENCY.format(day=day.isoformat()))
        except httpx.TransportError:
            continue
        if rates.status_code == 200:  # days that were never published return 404
            points.append((day, float(rates.json()["usd"]["lkr"])))
    values = np.array([v for _, v in points])
    found = change_score(values)
    if found is None:
        return []
    if abs(found.value) < 0.05:
        detail = "Rupee unchanged over the last week."
    else:
        direction = "weaker" if found.value > 0 else "stronger"
        detail = f"Rupee {abs(found.value):.1f}% {direction} over the last week."
    return [
        Signal(
            id=make_id("currency", "usdlkr"),
            kind="currency",
            title=f"US dollar: Rs {values[-1]:.2f}",
            detail=detail,
            severity=severity_from_z(found.z) if abs(found.value) >= 1 else "info",
            value=round(float(values[-1]), 2),
            expected=round(float(values[-8]), 2),
            z_score=round(found.z, 2),
            unit="LKR per USD",
            observed_at=_at_midnight(points[-1][0]),
            source="Exchange API",
            source_url="https://github.com/fawazahmed0/exchange-api",
            series=[SeriesPoint(date=d, value=round(v, 2)) for d, v in points],
        )
    ]


def disaster_alerts(http: httpx.Client, within_km: float = 1200) -> list[Signal]:
    """Current GDACS alerts that name Sri Lanka or sit close to the island."""
    levels: dict[str, Severity] = {"Green": "info", "Orange": "warning", "Red": "critical"}
    signals = []
    for entry in feedparser.parse(get(http, GDACS).content).entries:
        try:
            lat, lon = float(entry["geo_lat"]), float(entry["geo_long"])
        except (KeyError, ValueError):
            continue
        named = "sri lanka" in f"{entry.get('gdacs_country', '')} {entry.get('title', '')}".lower()
        distance = distance_km(lat, lon)
        parsed = entry.get("published_parsed")
        when = datetime.fromtimestamp(calendar.timegm(parsed), UTC) if parsed else utcnow()
        if not (named or distance <= within_km) or utcnow() - when > timedelta(days=10):
            continue
        signals.append(
            Signal(
                id=make_id("gdacs", entry.get("id", entry.link)),
                kind="hazard",
                title=entry.title[:200],
                detail=f"GDACS {entry.get('gdacs_alertlevel', 'Green').lower()} alert, "
                f"{distance:,.0f} km from the centre of the island.",
                severity=levels.get(entry.get("gdacs_alertlevel", "Green"), "info"),
                value=round(distance),
                unit="km away",
                observed_at=when,
                source="GDACS",
                source_url=entry.link,
            )
        )
    return signals


def earthquakes(http: httpx.Client, days: int = 7) -> list[Signal]:
    """Quakes of magnitude 5 or more in the region, including the Sumatra trench."""
    features = get(
        http,
        USGS,
        {
            "format": "geojson",
            "latitude": CENTRE[0],
            "longitude": CENTRE[1],
            "maxradiuskm": 2200,
            "minmagnitude": 5,
            "starttime": (utcnow() - timedelta(days=days)).date().isoformat(),
        },
    ).json()["features"]
    signals = []
    for feature in features:
        props = feature["properties"]
        lon, lat = feature["geometry"]["coordinates"][:2]
        distance, magnitude = distance_km(lat, lon), float(props["mag"])
        near = distance < 400
        severity: Severity = "info"
        if magnitude >= 7.5 or (near and magnitude >= 5.5):
            severity = "critical" if props.get("tsunami") else "warning"
        elif magnitude >= 6.5 or near:
            severity = "watch"
        signals.append(
            Signal(
                id=make_id("usgs", feature["id"]),
                kind="hazard",
                title=f"Magnitude {magnitude:.1f} earthquake, {props['place']}",
                detail=f"{distance:,.0f} km from the centre of the island.",
                severity=severity,
                value=magnitude,
                unit="magnitude",
                observed_at=datetime.fromtimestamp(props["time"] / 1000, UTC),
                source="USGS",
                source_url=props["url"],
            )
        )
    return signals


def search_trends(http: httpx.Client, limit: int = 10) -> list[Signal]:
    """What Sri Lanka is searching for today (Google Trends public feed)."""
    signals = []
    for entry in feedparser.parse(get(http, TRENDS).content).entries[:limit]:
        volume = entry.get("ht_approx_traffic", "")
        parsed = entry.get("published_parsed")
        digits = "".join(ch for ch in volume if ch.isdigit())
        signals.append(
            Signal(
                id=make_id("trend", entry.title, entry.get("published", "")[:16]),
                kind="search",
                title=entry.title,
                detail=f"{volume} searches." if volume else "Trending now.",
                value=float(digits) if digits else None,
                unit="searches",
                observed_at=datetime.fromtimestamp(calendar.timegm(parsed), UTC) if parsed else utcnow(),
                source="Google Trends",
                source_url="https://trends.google.com/trending?geo=LK",
            )
        )
    return signals


CONNECTORS: dict[str, Callable[[httpx.Client], list[Signal]]] = {
    "ports": port_calls,
    "rupee": rupee,
    "alerts": disaster_alerts,
    "earthquakes": earthquakes,
    "trends": search_trends,
}
