from datetime import UTC, datetime

from slsaw.ingestion.news import Outlet, canonical_url, clean, outlets, parse

OUTLET = Outlet("test", "Test Daily", "https://test.lk/feed")


def feed(*items: str) -> bytes:
    return f'<rss version="2.0"><channel>{"".join(items)}</channel></rss>'.encode()


def test_parses_and_cleans_an_item():
    body = feed(
        "<item><title>Rs. 45 Million &amp;#8216;frozen&amp;#8217;</title>"
        "<link>https://Test.lk/a/?utm_source=rss</link>"
        "<description>&lt;img src='x'/&gt; Police said. The post X appeared first on Y.</description>"
        "<pubDate>Thu, 24 Dec 2026 11:36:52 +0530</pubDate></item>"
    )
    (item,) = parse(OUTLET, body)
    assert item.title == "Rs. 45 Million ‘frozen’"
    assert item.summary == "Police said."
    assert item.url == "https://test.lk/a"
    assert item.published_at <= datetime.now(UTC)


def test_time_without_a_zone_is_sri_lankan():
    body = feed(
        "<item><title>A long enough title</title><link>https://t.lk/1</link>"
        "<pubDate>2025-12-23 10:21:44</pubDate></item>"
    )
    assert parse(OUTLET, body)[0].published_at == datetime(2025, 12, 23, 4, 51, 44, tzinfo=UTC)


def test_future_dates_are_capped_and_bad_items_skipped():
    body = feed(
        "<item><title>Dated in the future</title><link>https://t.lk/1</link>"
        "<pubDate>Thu, 24 Dec 2099 11:36:52 +0000</pubDate></item>",
        "<item><title>No link here at all</title></item>",
        "<item><title>x</title><link>https://t.lk/2</link></item>",
    )
    items = parse(OUTLET, body)
    assert len(items) == 1
    assert items[0].published_at <= datetime.now(UTC)


def test_not_a_feed_gives_nothing():
    assert parse(OUTLET, b"<html><body>Just a moment...</body></html>") == []


def test_urls_keep_article_ids_but_not_tracking():
    assert (
        canonical_url("http://www.adaderana.lk/news.php?nid=123")
        == "https://www.adaderana.lk/news.php?nid=123"
    )
    assert canonical_url("https://a.lk/x/?utm_source=rss#top") == "https://a.lk/x"


def test_sinhala_joiner_survives_cleaning():
    assert clean("ශ්\u200dරී\u200b ලංකා") == "ශ්\u200dරී ලංකා"


def test_outlet_file_is_valid():
    keys = [o.key for o in outlets()]
    assert len(keys) == len(set(keys)) >= 10
    assert all(o.url.startswith("https://") for o in outlets())
