"""Shared fetch/parse helpers and rate limiting for job spiders."""

import time
from dataclasses import dataclass
from typing import Iterator, Optional

import httpx
from bs4 import BeautifulSoup

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


@dataclass
class Job:
    """Single job listing as returned by a spider."""

    source: str
    external_id: Optional[str]
    title: str
    company_name: Optional[str]
    company_url: Optional[str]
    location: Optional[str]
    description_raw: Optional[str]
    url: str


class BaseSpider:
    """Base class for job board spiders: HTTP client with rate limiting."""

    source_name: str = "base"
    default_delay_seconds: float = 1.5

    def __init__(
        self,
        delay_seconds: Optional[float] = None,
        user_agent: Optional[str] = None,
        timeout: float = 15.0,
    ):
        self.delay = delay_seconds if delay_seconds is not None else self.default_delay_seconds
        self.user_agent = user_agent or DEFAULT_USER_AGENT
        self.timeout = timeout
        self._last_request_time: float = 0

    def _wait_rate_limit(self) -> None:
        """Ensure we don't hit the server faster than self.delay between requests."""
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)
        self._last_request_time = time.monotonic()

    def _get(self, url: str) -> str:
        """GET URL with rate limiting and return response text."""
        self._wait_rate_limit()
        with httpx.Client(
            follow_redirects=True,
            timeout=self.timeout,
            headers={"User-Agent": self.user_agent},
        ) as client:
            resp = client.get(url)
            resp.raise_for_status()
            return resp.text

    def _soup(self, html: str) -> BeautifulSoup:
        """Parse HTML with BeautifulSoup (lxml if available, else html.parser)."""
        return BeautifulSoup(html, "html.parser")

    def scrape(self, query: str, max_pages: int = 5, **kwargs) -> Iterator[Job]:
        """Override in subclasses: yield Job instances for the given query."""
        raise NotImplementedError
