# LeadLoom – Job-Site Lead Spider

**Repository:** [https://github.com/kimgelotte/LeadLoom](https://github.com/kimgelotte/LeadLoom)

A local Python spider that scrapes public job boards, maps job postings to lead types (e.g. "hiring Marketing Director" → marketing/recruitment lead), stores results in SQLite, and provides a simple web UI to browse, filter, and export leads.

**Runs entirely on your machine – no cloud or API costs.**

- **Python**: 3.10+
- **Database**: SQLite (file in `data/`, created automatically)

## Legal / ToS notice

Scraping job sites may violate their Terms of Service (Indeed, LinkedIn, etc.) and can result in IP blocks or legal risk. This tool uses rate limiting and polite delays. Use for personal, local prototyping only. Prefer official APIs or licensed data for production.

## Quick start

### 0. Get the code

Clone the repository (if you don’t have it yet):

```bash
git clone https://github.com/kimgelotte/LeadLoom.git
cd LeadLoom
```

### 1. Install

**Windows (venv)**

1. Open **Command Prompt** or **PowerShell** and go to the project folder:
   ```powershell
   cd path\to\LeadLoom
   ```
2. Create a virtual environment:
   ```powershell
   python -m venv .venv
   ```
   If you have multiple Python versions, use e.g. `py -3.11 -m venv .venv` to pick one.
3. Activate it:
   ```powershell
   .venv\Scripts\activate
   ```
   You should see `(.venv)` at the start of the line.
4. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

**macOS / Linux**

```bash
cd path/to/LeadLoom
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Playwright (optional)**  
If you use the LinkedIn or Indeed-with-browser spider, install Chromium once after activating the venv:

```bash
playwright install chromium
```

### 2. Run the spider

```bash
python scripts/run_spider.py --source indeed --query "marketing director" --max-pages 3
```

Options: `--source` (indeed | linkedin | **platsbanken** | **jobbsafari** | **ework**), `--query`, `--max-pages`, `--delay` (seconds between requests). If Indeed returns 403, add `--use-browser` to run with Playwright (requires `playwright install chromium`).

**Swedish job sites:**
- **Platsbanken** – `--source platsbanken`: Arbetsförmedlingen’s official API. No browser. Example: `python scripts/run_spider.py --source platsbanken --query "utvecklare" --location "Stockholm" --max-pages 5`
- **Jobbsafari** – `--source jobbsafari`: Swedish job aggregator (jobbsafari.se). Example: `python scripts/run_spider.py --source jobbsafari --query "utvecklare" --max-pages 2`
- **Ework** – `--source ework`: Fetches jobs from Ework Group (via Jobbsafari). Use to find openings at Ework Group. Default query is "Ework Group" if left empty.

**Search areas (locations):** Use `--location` to restrict results to a city, country, or region. You can pass it multiple times to search several areas in one run:

```bash
python scripts/run_spider.py --source indeed --query "marketing director" --location "New York" --location "London" --location "Remote" --max-pages 2
```

### 3. Start the web UI

```bash
python -m src.web.app
```

Open http://127.0.0.1:5000 – browse leads, filter by type, source, company, **location** (city/country), and date; export CSV. The UI includes an interactive spiderweb-style background.

**Optional:** Set `FLASK_DEBUG=true` to run the dev server with debug mode (e.g. auto-reload). Leave unset for a safer default.

## Configuration

- **Lead rules**: Edit `config/lead_rules.yaml` to add or change keyword → lead type mapping and inferred needs.
- **Database**: Stored in `data/leadloom.db` (created automatically).
- **Clear data**: `python scripts/clear_db.py` removes all jobs and leads (tables remain).

## Scheduling (optional)

To refresh leads automatically, run the spider on a schedule. From project root:

- **Windows (Task Scheduler)**: Create a task that runs `python scripts/run_spider.py --source indeed --query "marketing director" --max-pages 5`.
- **macOS/Linux (cron)**: Add a line to crontab, e.g. daily at 6:00: `0 6 * * * cd /path/to/LeadLoom && .venv/bin/python scripts/run_spider.py --source indeed --query "marketing director" --max-pages 5`.

Or use the `schedule` library inside a long-running Python process if you prefer.

## Project structure

```
config/lead_rules.yaml   # Lead type rules (keywords → category)
src/
  spider/                # Scrapers: base, Indeed, LinkedIn, Platsbanken, Jobbsafari
  mapper/                # Job → lead mapping from rules
  db/                    # SQLite schema and access
  web/                   # Flask app, templates, static (incl. spiderweb background)
  runner.py              # Shared pipeline (spider + map + save); used by CLI and web
scripts/
  run_spider.py          # CLI to run spider
  clear_db.py            # Clear all jobs and leads
```

Run all commands from the **project root** (where `requirements.txt` and `src/` live).

## Repository

- **GitHub:** [github.com/kimgelotte/LeadLoom](https://github.com/kimgelotte/LeadLoom)
- **Clone:** `git clone https://github.com/kimgelotte/LeadLoom.git`

### Publish to GitHub (first time)

1. **From project root** (`E:\AI\Projects\LeadLoom` or wherever LeadLoom lives):

   ```powershell
   git init
   git remote add origin https://github.com/kimgelotte/LeadLoom.git
   git add .
   git status
   ```

2. **Check `git status`** – you should **not** see `data/`, `.venv/`, `__pycache__/`, or any `.db` file. If you do, fix `.gitignore` and run `git add .` again.

3. **Commit and push:**

   ```powershell
   git commit -m "Initial commit: LeadLoom spider and web UI"
   git branch -M main
   git push -u origin main
   ```

**Ignored by default** (see `.gitignore`): `data/`, database files, `.venv/`, `__pycache__/`, `.env`, `.vscode/`, Playwright reports.
