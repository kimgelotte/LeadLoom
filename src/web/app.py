"""Flask app for LeadLoom: browse, filter, export leads, and run job searches."""

import csv
import io
import os
from pathlib import Path
from urllib.parse import urlencode

from flask import Flask, render_template, request, Response, redirect, url_for

# Ensure project root is on path when running as __main__ or module
import sys
_here = Path(__file__).resolve().parent
_project_root = _here.parent.parent
if _project_root not in sys.path:
    sys.path.insert(0, str(_project_root))

from src.db.models import get_db, init_db, query_leads, count_leads
from src.runner import run_pipeline

app = Flask(__name__, template_folder="templates", static_folder="static")


def _format_lead_type(value):
    """Convert snake_case lead_type to readable title (e.g. development_outsourcing -> Development outsourcing)."""
    if not value:
        return ""
    return value.replace("_", " ").strip().title()


app.jinja_env.filters["format_lead_type"] = _format_lead_type


def get_lead_types(conn=None):
    """Return distinct lead_type values for filter dropdown."""
    own = conn is None
    if own:
        conn = get_db()
    try:
        cur = conn.execute("SELECT DISTINCT lead_type FROM leads ORDER BY lead_type")
        return [r[0] for r in cur.fetchall()]
    finally:
        if own:
            conn.close()


# All job sources (for filter dropdown so every option is always shown)
ALL_SOURCES = ["platsbanken", "jobbsafari", "ework", "indeed", "linkedin"]


def get_sources(conn=None):
    """Return distinct source values from DB (for reference). Use ALL_SOURCES for filter dropdown."""
    own = conn is None
    if own:
        conn = get_db()
    try:
        cur = conn.execute("SELECT DISTINCT source FROM leads ORDER BY source")
        return [r[0] for r in cur.fetchall()]
    finally:
        if own:
            conn.close()


def get_inferred_needs(conn=None):
    """Return distinct inferred_need values for filter dropdown (exclude nulls)."""
    own = conn is None
    if own:
        conn = get_db()
    try:
        cur = conn.execute(
            "SELECT DISTINCT inferred_need FROM leads WHERE inferred_need IS NOT NULL AND inferred_need != '' ORDER BY inferred_need"
        )
        return [r[0] for r in cur.fetchall()]
    finally:
        if own:
            conn.close()


@app.route("/")
def index():
    lead_type = request.args.get("lead_type", "").strip() or None
    source = request.args.get("source", "").strip() or None
    company = request.args.get("company", "").strip() or None
    location = request.args.get("location", "").strip() or None
    job_title = request.args.get("job_title", "").strip() or None
    inferred_need = request.args.get("inferred_need", "").strip() or None
    date_from = request.args.get("date_from", "").strip() or None
    date_to = request.args.get("date_to", "").strip() or None
    page = max(1, request.args.get("page", 1, type=int))
    per_page = 50
    offset = (page - 1) * per_page

    conn = get_db()
    try:
        total = count_leads(
            conn,
            lead_type=lead_type,
            source=source,
            company_search=company,
            location_search=location,
            job_title_search=job_title,
            inferred_need=inferred_need,
            date_from=date_from,
            date_to=date_to,
        )
        leads = query_leads(
            conn,
            lead_type=lead_type,
            source=source,
            company_search=company,
            location_search=location,
            job_title_search=job_title,
            inferred_need=inferred_need,
            date_from=date_from,
            date_to=date_to,
            limit=per_page,
            offset=offset,
        )
        leads = [dict(r) for r in leads]
        lead_types = get_lead_types(conn)
        sources = ALL_SOURCES
        inferred_needs = get_inferred_needs(conn)
    finally:
        conn.close()
    total_pages = (total + per_page - 1) // per_page if total else 1

    def _page_url(p: int) -> str:
        params = {"page": p}
        if lead_type:
            params["lead_type"] = lead_type
        if source:
            params["source"] = source
        if company:
            params["company"] = company
        if location:
            params["location"] = location
        if job_title:
            params["job_title"] = job_title
        if inferred_need:
            params["inferred_need"] = inferred_need
        if date_from:
            params["date_from"] = date_from
        if date_to:
            params["date_to"] = date_to
        return "?" + urlencode(params)

    prev_url = _page_url(page - 1) if page > 1 else None
    next_url = _page_url(page + 1) if page < total_pages else None

    return render_template(
        "index.html",
        leads=leads,
        total=total,
        page=page,
        per_page=per_page,
        total_pages=total_pages,
        lead_types=lead_types,
        sources=sources,
        inferred_needs=inferred_needs,
        filters={
            "lead_type": lead_type or "",
            "source": source or "",
            "company": company or "",
            "location": location or "",
            "job_title": job_title or "",
            "inferred_need": inferred_need or "",
            "date_from": date_from or "",
            "date_to": date_to or "",
        },
        prev_url=prev_url,
        next_url=next_url,
        run_jobs=request.args.get("jobs", type=int),
        run_leads=request.args.get("leads", type=int),
        run_error=request.args.get("error"),
    )


@app.route("/search", methods=["GET"])
def search_page():
    """Show the search form so users can run the spider from the browser."""
    return render_template(
        "search.html",
        error=request.args.get("error"),
        done_jobs=request.args.get("jobs", type=int),
        done_leads=request.args.get("leads", type=int),
    )


@app.route("/run-search", methods=["POST"])
def run_search():
    """Run the spider with form parameters; redirect to leads or search with result."""
    source = (request.form.get("source") or "platsbanken").strip()
    if source not in ("indeed", "linkedin", "platsbanken", "jobbsafari", "ework"):
        source = "platsbanken"
    query = (request.form.get("query") or "").strip()
    locations_text = (request.form.get("locations") or "").strip()
    locations = [line.strip() for line in locations_text.splitlines() if line.strip()]
    max_pages = request.form.get("max_pages", type=int) or 3
    max_pages = max(1, min(20, max_pages))
    use_browser = request.form.get("use_browser") == "on"
    if not query:
        return redirect(url_for("search_page", error="Please enter a search query."))
    try:
        count_jobs, count_leads = run_pipeline(
            source=source,
            query=query,
            locations=locations,
            max_pages=max_pages,
            use_browser=use_browser,
        )
        return redirect(url_for("index", jobs=count_jobs, leads=count_leads))
    except Exception as e:
        return redirect(url_for("search_page", error=str(e)))


@app.route("/export")
def export_csv():
    """Export filtered leads as CSV. Uses same query params as index."""
    lead_type = request.args.get("lead_type", "").strip() or None
    source = request.args.get("source", "").strip() or None
    company = request.args.get("company", "").strip() or None
    location = request.args.get("location", "").strip() or None
    job_title = request.args.get("job_title", "").strip() or None
    inferred_need = request.args.get("inferred_need", "").strip() or None
    date_from = request.args.get("date_from", "").strip() or None
    date_to = request.args.get("date_to", "").strip() or None

    rows = []
    conn = get_db()
    try:
        leads = query_leads(
            conn,
            lead_type=lead_type,
            source=source,
            company_search=company,
            location_search=location,
            job_title_search=job_title,
            inferred_need=inferred_need,
            date_from=date_from,
            date_to=date_to,
            limit=10000,
            offset=0,
        )
        rows = [dict(r) for r in leads]
    finally:
        conn.close()

    out = io.StringIO()
    if rows:
        writer = csv.DictWriter(out, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    else:
        out.write("lead_type,company_name,job_title,source,url,location,inferred_need,created_at\n")

    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=leadloom_leads.csv"},
    )


def main():
    init_db()
    debug = os.environ.get("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    app.run(host="127.0.0.1", port=5000, debug=debug)


if __name__ == "__main__":
    main()
