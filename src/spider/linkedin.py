"""LinkedIn job listing spider. Uses Playwright for JS-rendered content."""

from typing import Iterator, Optional
from urllib.parse import quote_plus

from .base import Job


class LinkedInSpider:
    """Scrape LinkedIn job search results via Playwright (JS required)."""

    source_name = "linkedin"
    base_url = "https://www.linkedin.com/jobs/search"
    default_delay_seconds = 2.5

    def __init__(
        self,
        delay_seconds: Optional[float] = None,
        user_agent: Optional[str] = None,
        headless: bool = True,
    ):
        self.delay = delay_seconds if delay_seconds is not None else self.default_delay_seconds
        self.headless = headless
        self._user_agent = user_agent

    def scrape(
        self,
        query: str,
        max_pages: int = 5,
        location: str = "",
        **kwargs,
    ) -> Iterator[Job]:
        """Yield jobs from LinkedIn job search. Requires: pip install playwright && playwright install chromium."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise ImportError("LinkedIn spider requires Playwright: pip install playwright && playwright install chromium")

        params = f"?keywords={quote_plus(query)}"
        if location:
            params += f"&location={quote_plus(location)}"
        url = f"{self.base_url}{params}"

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            context = browser.new_context(
                user_agent=self._user_agent
                or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = context.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(int(self.delay * 1000))
                # Wait for job list to appear (LinkedIn keeps firing requests, so don't use networkidle)
                try:
                    page.wait_for_selector(".jobs-search__results-list li, .job-card-container", timeout=15000)
                except Exception:
                    pass
                page_num = 0
                while page_num < max_pages:
                    # LinkedIn job cards in the list
                    cards = page.query_selector_all(".jobs-search__results-list li")
                    if not cards:
                        break
                    for card in cards:
                        job = self._parse_card(card, page)
                        if job:
                            yield job
                    # Next page
                    next_btn = page.query_selector('button[aria-label="Next"]')
                    if not next_btn or not next_btn.is_enabled():
                        break
                    next_btn.click()
                    page.wait_for_timeout(int(self.delay * 1000))
                    page_num += 1
            finally:
                browser.close()

    def _parse_card(self, card, page) -> Optional[Job]:
        """Extract one job from a LinkedIn list card. Clicks to get job link if needed."""
        try:
            link_el = card.query_selector("a.base-card__full-link")
            if not link_el:
                link_el = card.query_selector("a.job-card-container__link")
            href = link_el.get_attribute("href") if link_el else None
            if not href:
                return None
            title_el = card.query_selector(".base-search-card__title") or card.query_selector("h3")
            title = title_el.inner_text().strip() if title_el else ""
            company_el = card.query_selector(".base-search-card__subtitle") or card.query_selector("h4 a")
            company_name = company_el.inner_text().strip() if company_el else None
            location_el = card.query_selector(".job-search-card__location")
            location = location_el.inner_text().strip() if location_el else None
            external_id = None
            if "currentJobId" in href:
                import re
                m = re.search(r"currentJobId=(\d+)", href)
                if m:
                    external_id = m.group(1)
            return Job(
                source=self.source_name,
                external_id=external_id,
                title=title,
                company_name=company_name,
                company_url=None,
                location=location,
                description_raw=None,
                url=href,
            )
        except Exception:
            return None
