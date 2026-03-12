"""Shared pipeline: run spider, map jobs to leads, persist to DB. Used by CLI and web app."""

from typing import Optional

from src.db import get_db, init_db, insert_job, upsert_lead
from src.mapper import LeadMapper
from src.spider import IndeedSpider, IndeedPlaywrightSpider, JobbsafariSpider, LinkedInSpider, PlatsbankenSpider


def run_pipeline(
    source: str,
    query: str,
    locations: list[str],
    max_pages: int,
    use_browser: bool = False,
    delay_seconds: Optional[float] = None,
) -> tuple[int, int]:
    """
    Run the spider for the given source/query/locations, map to leads, and save to DB.
    Returns (count_jobs, count_leads). Uses a single transaction for the whole run (batch commit).
    """
    locations = [loc.strip() for loc in locations if loc.strip()] or [""]
    if source == "indeed":
        spider = (
            IndeedPlaywrightSpider(delay_seconds=delay_seconds)
            if use_browser
            else IndeedSpider(delay_seconds=delay_seconds)
        )
    elif source == "linkedin":
        spider = LinkedInSpider(delay_seconds=delay_seconds)
    elif source == "jobbsafari":
        spider = JobbsafariSpider(delay_seconds=delay_seconds)
    elif source == "ework":
        spider = JobbsafariSpider(delay_seconds=delay_seconds)
        # Ework source: default query is the company name on Jobbsafari (source-specific, not a generic search term)
        query = "Ework Group" if not query.strip() else query.strip()
    else:
        spider = PlatsbankenSpider(delay_seconds=delay_seconds)

    # When source is "ework" we run Jobbsafari but store jobs as source "ework"
    save_source = "ework" if source == "ework" else None

    mapper = LeadMapper()
    init_db()
    conn = get_db()
    try:
        count_jobs = 0
        count_leads = 0
        for loc in locations:
            for job in spider.scrape(query=query, max_pages=max_pages, location=loc or ""):
                src = save_source if save_source else job.source
                job_id = insert_job(
                    conn,
                    source=src,
                    title=job.title,
                    url=job.url,
                    external_id=job.external_id,
                    company_name=job.company_name,
                    company_url=job.company_url,
                    location=job.location,
                    description_raw=job.description_raw,
                    commit=False,
                )
                count_jobs += 1
                mapped = mapper.map_job(job)
                if mapped:
                    lead_type, inferred_need = mapped
                    upsert_lead(
                        conn,
                        job_id=job_id,
                        lead_type=lead_type,
                        inferred_need=inferred_need,
                        company_name=job.company_name,
                        job_title=job.title,
                        source=src,
                        url=job.url,
                        location=job.location,
                        commit=False,
                    )
                    count_leads += 1
        conn.commit()
        return count_jobs, count_leads
    finally:
        conn.close()
