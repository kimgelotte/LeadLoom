"""Jobbsafari.se spider – Swedish job aggregator. List-page scrape only."""

import re
from typing import Iterator, Optional
from urllib.parse import urljoin

from .base import BaseSpider, Job

BASE_URL = "https://jobbsafari.se"
# Job detail path: /jobb/slug (single segment, not /lediga-jobb)
JOB_PATH_RE = re.compile(r"^/jobb/[^/?]+$")

# Common Swedish locations for splitting "TitleCompanyLocation" blob (link text is often concatenated)
COMMON_LOCATIONS = (
    "Stockholm", "Göteborg", "Malmö", "Uppsala", "Västerås", "Örebro", "Linköping", "Helsingborg",
    "Jönköping", "Norrköping", "Lund", "Umeå", "Gävle", "Borås", "Södertälje", "Eskilstuna",
    "Karlstad", "Täby", "Växjö", "Halmstad", "Sundsvall", "Luleå", "Trollhättan", "Östersund",
    "Borlänge", "Falun", "Kalmar", "Kristianstad", "Skövde", "Uddevalla", "Varberg", "Enköping",
    "Lidköping", "Nyköping", "Visby",
)


def _parse_jobbsafari_card_text(full_text: str) -> tuple[str, Optional[str], Optional[str]]:
    """
    Parse Jobbsafari concatenated card text into (title, company, location).
    Format is typically "TitleCompanyLocation · dates" with no spaces between segments.
    """
    if not full_text or len(full_text) > 500:
        return full_text[:200] if full_text else "Job", None, None
    # Strip " · dates" or "・dates" suffix (space-dot-space or Unicode middle dot ・)
    blob = full_text.strip()
    for sep in (" · ", "·", "\u30fb", "・"):  # U+30FB = katakana middle dot (often used on site)
        if sep in blob:
            blob = blob.split(sep)[0].strip()
            break
    # Also strip any trailing " - 3/4" style date that might remain
    blob = re.sub(r"\s*[-–]\s*\d{1,2}/\d{1,2}(?:\s*[-–]\s*(?:\d{1,2}/\d{1,2}|tills vidare))?\s*$", "", blob).strip()
    if not blob:
        return full_text[:200], None, None

    location = None
    # Strip trailing location (e.g. "...ABGöteborg" or "...Uppsala")
    for loc in COMMON_LOCATIONS:
        if blob.endswith(loc):
            location = loc
            blob = blob[: -len(loc)].strip()
            break
        if blob.endswith("AB" + loc):
            location = loc
            blob = blob[: -len(loc)].rstrip()  # keep " AB" for company parsing
            break

    title = blob
    company_name = None
    # Company often ends with " AB" (Swedish aktiebolag). Title usually ends with lowercase.
    ab_match = re.search(r"^(.+[a-zåäö])([A-ZÅÄÖ]\w*(?:\s+\w+)*\s+AB)\s*$", blob)
    if ab_match:
        title = ab_match.group(1).strip()
        company_name = ab_match.group(2).strip()
    else:
        # Fallback: any "Word(s) AB" at end
        ab_fallback = re.search(r"^(.+?)([A-ZÅÄÖ][A-Za-zåäöÅÄÖ]*(?:\s+[A-Za-zåäöÅÄÖ]+)*\s+AB)\s*$", blob)
        if ab_fallback:
            title = ab_fallback.group(1).strip()
            company_name = ab_fallback.group(2).strip()
        else:
            # Single-word company at end (e.g. "Fullstack-utvecklareLeTrend")
            single_company = re.match(r"^(.+?)([A-ZÅÄÖ][a-zåäöA-ZÅÄÖ]*)\s*$", blob)
            if single_company and len(single_company.group(2)) > 1:
                title = single_company.group(1).strip()
                company_name = single_company.group(2).strip()

    title = title[:200] if title else "Job"
    if company_name:
        company_name = company_name[:200]
    return title, company_name, location


class JobbsafariSpider(BaseSpider):
    """Scrape Jobbsafari.se search results. Swedish job aggregator."""

    source_name = "jobbsafari"
    default_delay_seconds = 1.5

    def scrape(
        self,
        query: str,
        max_pages: int = 5,
        location: str = "",
        **kwargs,
    ) -> Iterator[Job]:
        """Yield jobs from Jobbsafari for the given query and optional location."""
        page = 1
        while page <= max_pages:
            params = {"sok": query.strip()}
            if location:
                params["plats"] = location.strip()
            params["page"] = page
            qs = "&".join(f"{k}={self._quote(str(v))}" for k, v in params.items())
            url = f"{BASE_URL}/lediga-jobb?{qs}"
            try:
                html = self._get(url)
            except Exception as e:
                raise RuntimeError(f"Jobbsafari request failed: {e}") from e
            soup = self._soup(html)
            jobs = list(self._parse_list_page(soup))
            if not jobs:
                break
            for job in jobs:
                yield job
            page += 1
            if len(jobs) < 30:
                break

    def _quote(self, s: str) -> str:
        from urllib.parse import quote_plus
        return quote_plus(s)

    def _parse_list_page(self, soup) -> Iterator[Job]:
        """Extract job cards: link to /jobb/... with slug-id pattern."""
        for a in soup.select('a[href*="/jobb/"]'):
            href = (a.get("href") or "").strip()
            if not href.startswith("/jobb/") or "/lediga-jobb" in href:
                continue
            path = href.split("?")[0].rstrip("/")
            if not JOB_PATH_RE.match(path):
                continue
            full_url = urljoin(BASE_URL, href)
            # Use path as stable external id (e.g. /jobb/systemutvecklare-...-spsol-20028310)
            external_id = path.lstrip("/")
            # Link/card text is often one concatenated blob: "TitleCompanyLocation · dates"
            raw_text = (a.get_text() or "").strip()
            title, company_name, location = _parse_jobbsafari_card_text(raw_text)
            # If parsing didn't find company/location, try parent card text (may have newlines)
            if (company_name is None or location is None) and a.parent is not None:
                card_text = (a.parent.get_text() or "").strip()
                if 0 < len(card_text) <= 400 and "lediga jobb" not in card_text.lower()[:100]:
                    parsed_title, parsed_company, parsed_location = _parse_jobbsafari_card_text(card_text)
                    if company_name is None and parsed_company:
                        company_name = parsed_company
                    if location is None and parsed_location:
                        location = parsed_location
                    if not title or len(title) < 3:
                        title = parsed_title or title
            yield Job(
                source=self.source_name,
                external_id=external_id,
                title=title or "Job",
                company_name=company_name,
                company_url=None,
                location=location,
                description_raw=None,
                url=full_url,
            )
