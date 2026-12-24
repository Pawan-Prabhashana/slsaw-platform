"""RSS connector for Sri Lankan news outlets."""

from __future__ import annotations

import calendar
import html
import logging
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from functools import lru_cache
from importlib.resources import files
from urllib.parse import urlsplit, urlunsplit

import feedparser
import httpx
import yaml

from slsaw.ingestion.http import get
from slsaw.schema import RawArticle, make_id, utcnow

logger = logging.getLogger(__name__)

SRI_LANKA = timezone(timedelta(hours=5, minutes=30))
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")
_INVISIBLE = re.compile("[\u200b\u200e\u200f\u00ad\ufeff]")  # keep U+200D: Sinhala needs it
_BOILERPLATE = re.compile(r"The post .{0,300} (?:appeared first on|first appeared on).*$|\[?(?:…|\.\.\.)\]?$")


@dataclass(frozen=True)
class Outlet:
    key: str
    name: str
    url: str
    paged: bool = False


@lru_cache
def outlets() -> tuple[Outlet, ...]:
    raw = yaml.safe_load(files("slsaw.ingestion").joinpath("outlets.yaml").read_text("utf-8"))
    return tuple(Outlet(**row) for row in raw)


def clean(text: str) -> str:
    text = html.unescape(_TAG.sub(" ", html.unescape(text or "")))
    return _SPACE.sub(" ", _INVISIBLE.sub("", text)).strip()


def canonical_url(url: str) -> str:
    """Drop query strings and fragments so tracking parameters do not create duplicates."""
    parts = urlsplit(url.strip())
    # Ada Derana and a few others address articles through the query string.
    query = parts.query if re.search(r"(^|&)(nid|id|p)=\d+", parts.query) else ""
    return urlunsplit(("https", parts.netloc.lower(), parts.path.rstrip("/"), query, ""))


def _published(entry: feedparser.FeedParserDict, now: datetime) -> datetime:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed is None:
        return now
    moment = datetime.fromtimestamp(calendar.timegm(parsed), UTC)
    raw = entry.get("published", "")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?", raw.strip()):
        moment = moment.replace(tzinfo=SRI_LANKA).astimezone(UTC)  # no zone given: local time
    return min(moment, now)  # some feeds post-date items


def parse(outlet: Outlet, body: bytes) -> list[RawArticle]:
    now = utcnow()
    articles = []
    for entry in feedparser.parse(body).entries:
        title, link = clean(entry.get("title", "")), entry.get("link", "")
        if len(title) < 8 or not link.startswith("http"):
            continue
        url = canonical_url(link)
        summary = _BOILERPLATE.sub("", clean(entry.get("summary", ""))).strip()
        articles.append(
            RawArticle(
                id=make_id(outlet.key, url),
                outlet=outlet.key,
                outlet_name=outlet.name,
                url=url,
                title=title[:500],
                summary="" if summary == title else summary[:400],
                published_at=_published(entry, now),
                fetched_at=now,
            )
        )
    return articles


def fetch_latest(http: httpx.Client) -> Iterator[tuple[Outlet, list[RawArticle] | Exception]]:
    """Read every feed once. One broken outlet never stops the others."""
    for outlet in outlets():
        try:
            yield outlet, parse(outlet, get(http, outlet.url).content)
        except Exception as error:
            yield outlet, error


def fetch_history(http: httpx.Client, pages: int, pause: float = 1.0) -> Iterator[list[RawArticle]]:
    """Older items from feeds that page, one request a second per run."""
    for outlet in outlets():
        if not outlet.paged:
            continue
        for page in range(2, pages + 1):
            try:
                yield parse(outlet, get(http, outlet.url, {"paged": page}).content)
            except httpx.HTTPError as error:
                logger.warning("backfill %s stopped at page %d: %s", outlet.key, page, error)
                break
            time.sleep(pause)
