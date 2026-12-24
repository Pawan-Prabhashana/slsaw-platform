"""One HTTP client for every connector: honest user agent, timeouts, polite retries."""

from __future__ import annotations

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from slsaw.config import Settings


def client(settings: Settings) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": settings.user_agent, "Accept": "*/*"},
        timeout=httpx.Timeout(30, connect=10),
        follow_redirects=True,
    )


def _worth_retrying(error: BaseException) -> bool:
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code >= 500  # a 403 or 429 is an answer, not a glitch
    return isinstance(error, httpx.TransportError)


@retry(
    retry=retry_if_exception(_worth_retrying),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, max=8),
    reraise=True,
)
def get(http: httpx.Client, url: str, params: dict | None = None) -> httpx.Response:
    response = http.get(url, params=params)
    response.raise_for_status()
    return response
