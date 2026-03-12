"""Platsbanken (Arbetsförmedlingen) spider using the official JobSearch API. Swedish job ads."""

import time
from typing import Iterator, Optional

import httpx

from .base import Job

# Official open-data API (no auth required)
API_BASE = "https://jobsearch.api.jobtechdev.se"
DEFAULT_LIMIT = 100  # max per request
MAX_OFFSET = 2000    # API cap


class PlatsbankenSpider:
    """Fetch jobs from Platsbanken via JobSearch API. Swedish only."""

    source_name = "platsbanken"
    default_delay_seconds = 0.5  # API is rate-friendly

    def __init__(
        self,
        delay_seconds: Optional[float] = None,
        timeout: float = 15.0,
    ):
        self.delay = delay_seconds if delay_seconds is not None else self.default_delay_seconds
        self.timeout = timeout

    def scrape(
        self,
        query: str,
        max_pages: int = 5,
        location: str = "",
        **kwargs,
    ) -> Iterator[Job]:
        """Yield jobs from Platsbanken (freetext query, optional location in q)."""
        offset = 0
        page = 0
        with httpx.Client(timeout=self.timeout) as client:
            while page < max_pages:
                params = {
                    "q": query if not location else f"{query} {location}".strip(),
                    "limit": DEFAULT_LIMIT,
                    "offset": offset,
                }
                if offset >= MAX_OFFSET:
                    break
                if offset > 0:
                    time.sleep(self.delay)
                try:
                    resp = client.get(f"{API_BASE}/search", params=params)
                    resp.raise_for_status()
                    data = resp.json()
                except Exception as e:
                    raise RuntimeError(f"Platsbanken API error: {e}") from e
                hits = data.get("hits") or []
                for ad in hits:
                    job = self._ad_to_job(ad)
                    if job:
                        yield job
                if len(hits) < DEFAULT_LIMIT:
                    break
                offset += DEFAULT_LIMIT
                page += 1

    def _ad_to_job(self, ad: dict) -> Optional[Job]:
        """Map one API hit to our Job dataclass."""
        ad_id = ad.get("id")
        headline = ad.get("headline") or ""
        if not headline and not ad_id:
            return None
        employer = ad.get("employer") or {}
        company_name = employer.get("name")
        company_url = employer.get("url")
        workplace_address = ad.get("workplace_address") or {}
        parts = [
            workplace_address.get("city"),
            workplace_address.get("municipality"),
            workplace_address.get("region"),
        ]
        location = ", ".join(p for p in parts if p) or employer.get("workplace")
        description = ad.get("description") or {}
        description_raw = description.get("text") if isinstance(description, dict) else None
        url = ad.get("webpage_url") or ""
        if url and not url.startswith("http"):
            url = f"https://arbetsformedlingen.se/platsbanken/annonser/{ad_id}" if ad_id else url
        return Job(
            source=self.source_name,
            external_id=str(ad_id) if ad_id else None,
            title=headline,
            company_name=company_name,
            company_url=company_url,
            location=location,
            description_raw=description_raw,
            url=url,
        )
