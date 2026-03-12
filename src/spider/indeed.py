"""Indeed job board spider. Uses static HTML when available; use IndeedPlaywrightSpider when site returns 403."""

import re
from typing import Iterator, Optional
from urllib.parse import quote_plus, urljoin

from .base import BaseSpider, Job


def _extract_jk_from_url(url: str) -> Optional[str]:
    m = re.search(r"[?&]jk=([^&]+)", url)
    return m.group(1) if m else None


class IndeedSpider(BaseSpider):
    """Scrape Indeed search results. Rate-limited to avoid blocks."""

    source_name = "indeed"
    base_url = "https://www.indeed.com"
    default_delay_seconds = 2.0

    def scrape(
        self,
        query: str,
        max_pages: int = 5,
        location: str = "",
        **kwargs,
    ) -> Iterator[Job]:
        """Yield jobs from Indeed search for the given query."""
        encoded_q = quote_plus(query)
        encoded_l = quote_plus(location) if location else ""
        start = 0
        page = 0
        while page < max_pages:
            if encoded_l:
                url = f"{self.base_url}/jobs?q={encoded_q}&l={encoded_l}&start={start}"
            else:
                url = f"{self.base_url}/jobs?q={encoded_q}&start={start}"
            try:
                html = self._get(url)
            except Exception as e:
                # Indeed often returns 403 for automated requests; yield nothing and stop
                raise RuntimeError(
                    "Indeed returned an error (e.g. 403). Try running with Playwright for JS rendering, or use a different source."
                ) from e
            soup = self._soup(html)
            jobs = self._parse_list_page(soup)
            if not jobs:
                break
            for job in jobs:
                yield job
            # Indeed shows ~10 results per page
            start += 10
            page += 1
            if len(jobs) < 10:
                break

    def _parse_list_page(self, soup) -> list[Job]:
        """Extract job cards from a search results page. Handles common Indeed markup."""
        jobs = []
        # Indeed often uses job cards with data-jk (job key) or class containing job result
        # Selectors that have been used on Indeed (they change; these are common patterns)
        cards = soup.select("[data-jk]") or soup.select(".job_seen_beacon") or soup.select(".jobsearch-ResultsList > div")
        for card in cards:
            jk = card.get("data-jk")
            if not jk and card.select_one("[data-jk]"):
                jk = card.select_one("[data-jk]").get("data-jk")
            link = card.select_one('a[href*="/viewjob"], a[href*="jk="]') or card.select_one("a.jcs-JobTitle")
            if not link:
                continue
            href = link.get("href") or ""
            if not href.startswith("http"):
                href = urljoin(self.base_url, href)
            title = (link.get_text(strip=True) or "").strip()
            if not title:
                continue
            # Company name: various possible selectors
            company_el = (
                card.select_one("[data-testid='company-name']")
                or card.select_one(".companyName")
                or card.select_one(".company")
            )
            company_name = company_el.get_text(strip=True) if company_el else None
            company_link = card.select_one("a[data-testid='company-link']") or card.select_one(".companyName a")
            company_url = None
            if company_link and company_link.get("href"):
                company_url = urljoin(self.base_url, company_link["href"])
            # Location
            loc_el = card.select_one("[data-testid='text-location']") or card.select_one(".companyLocation")
            location = loc_el.get_text(strip=True) if loc_el else None
            # Snippet as minimal description (full description would require a detail page fetch)
            snippet_el = card.select_one(".job-snippet") or card.select_one("[data-testid='job-snippet']")
            description_raw = snippet_el.get_text(strip=True) if snippet_el else None
            external_id = jk or _extract_jk_from_url(href)
            jobs.append(
                Job(
                    source=self.source_name,
                    external_id=external_id,
                    title=title,
                    company_name=company_name or None,
                    company_url=company_url,
                    location=location,
                    description_raw=description_raw,
                    url=href,
                )
            )
        return jobs

    @staticmethod
    def _extract_jk_from_url(url: str) -> Optional[str]:
        return _extract_jk_from_url(url)


class IndeedPlaywrightSpider:
    """Indeed spider using Playwright (use when simple HTTP gets 403)."""

    source_name = "indeed"
    base_url = "https://www.indeed.com"
    default_delay_seconds = 2.0

    def __init__(
        self,
        delay_seconds: Optional[float] = None,
        headless: bool = True,
    ):
        self.delay = delay_seconds if delay_seconds is not None else self.default_delay_seconds
        self.headless = headless

    def scrape(
        self,
        query: str,
        max_pages: int = 5,
        location: str = "",
        **kwargs,
    ) -> Iterator[Job]:
        """Yield jobs from Indeed search using a real browser."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise ImportError(
                "Playwright required for Indeed (403 bypass). Run: pip install playwright && playwright install chromium"
            ) from None

        encoded_q = quote_plus(query)
        encoded_l = quote_plus(location) if location else ""
        start = 0
        page_num = 0

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                )
            )
            page = context.new_page()
            try:
                while page_num < max_pages:
                    if encoded_l:
                        url = f"{self.base_url}/jobs?q={encoded_q}&l={encoded_l}&start={start}"
                    else:
                        url = f"{self.base_url}/jobs?q={encoded_q}&start={start}"
                    page.goto(url, wait_until="domcontentloaded", timeout=20000)
                    page.wait_for_timeout(int(self.delay * 1000))
                    # Wait for job cards (optional; page may show "no results")
                    try:
                        page.wait_for_selector("[data-jk], .job_seen_beacon, .jobsearch-ResultsList li", timeout=8000)
                    except Exception:
                        pass
                    cards = page.query_selector_all("[data-jk]")
                    if not cards:
                        cards = page.query_selector_all(".job_seen_beacon")
                    if not cards:
                        cards = page.query_selector_all(".jobsearch-ResultsList > div")
                    for card in cards:
                        job = self._parse_card(card)
                        if job:
                            yield job
                    if len(cards) < 10:
                        break
                    start += 10
                    page_num += 1
                    # Next page
                    next_btn = page.query_selector('a[data-testid="pagination-page-next"]')
                    if not next_btn:
                        next_btn = page.query_selector('a[aria-label="Next Page"]')
                    if not next_btn:
                        break
                    next_btn.click()
                    page.wait_for_timeout(int(self.delay * 1000))
            finally:
                browser.close()

    def _parse_card(self, card) -> Optional[Job]:
        """Extract one job from a Playwright element handle."""
        try:
            link = card.query_selector('a[href*="/viewjob"], a[href*="jk="], a.jcs-JobTitle')
            if not link:
                return None
            href = link.get_attribute("href") or ""
            if href and not href.startswith("http"):
                href = urljoin(self.base_url, href)
            title = (link.inner_text() or "").strip()
            if not title:
                return None
            jk_el = card.query_selector("[data-jk]")
            jk = card.get_attribute("data-jk") or (jk_el.get_attribute("data-jk") if jk_el is not None else None)
            company_el = card.query_selector("[data-testid='company-name'], .companyName, .company")
            company_name = (company_el.inner_text() or "").strip() if company_el else None
            loc_el = card.query_selector("[data-testid='text-location'], .companyLocation")
            location = (loc_el.inner_text() or "").strip() if loc_el else None
            snippet_el = card.query_selector(".job-snippet, [data-testid='job-snippet']")
            description_raw = (snippet_el.inner_text() or "").strip() if snippet_el else None
            external_id = jk or _extract_jk_from_url(href)
            return Job(
                source=self.source_name,
                external_id=external_id,
                title=title,
                company_name=company_name or None,
                company_url=None,
                location=location,
                description_raw=description_raw,
                url=href,
            )
        except Exception:
            return None
