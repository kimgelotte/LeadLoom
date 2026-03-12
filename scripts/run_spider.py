#!/usr/bin/env python3
"""CLI to run the job spider: scrape jobs, map to leads, save to DB."""

import argparse
import sys
from pathlib import Path

_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from src.runner import run_pipeline


def main():
    parser = argparse.ArgumentParser(description="LeadLoom spider: scrape job sites and build leads.")
    parser.add_argument("--source", choices=["indeed", "linkedin", "platsbanken", "jobbsafari", "ework"], default="platsbanken", help="Job site (platsbanken/jobbsafari/ework = Swedish)")
    parser.add_argument("--query", type=str, required=True, help="Search query (job title/keywords)")
    parser.add_argument(
        "--location",
        type=str,
        action="append",
        dest="locations",
        metavar="AREA",
        help="Search area (city, country, etc.). Can be repeated for multiple areas.",
    )
    parser.add_argument("--max-pages", type=int, default=3, help="Max result pages to fetch per location")
    parser.add_argument("--delay", type=float, default=None, help="Delay in seconds between requests (default: site default)")
    parser.add_argument("--use-browser", action="store_true", help="Use Playwright for Indeed when you get 403.")
    args = parser.parse_args()

    locations = args.locations if args.locations is not None else [""]
    try:
        count_jobs, count_leads = run_pipeline(
            source=args.source,
            query=args.query,
            locations=locations,
            max_pages=args.max_pages,
            use_browser=args.use_browser,
            delay_seconds=args.delay,
        )
        print(f"Done. Jobs: {count_jobs}, Leads: {count_leads}")
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
