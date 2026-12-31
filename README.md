# Job Match (Canada): public demo

Register, list your skills, see fictional Canadian jobs with a match score and skill gaps, and track applications.

**Stack:** Python, Flask, Jinja, SQLite, HTML, CSS, Waitress.

## Run on Windows
Install Python 3.12, then double-click `start_demo.bat`. It opens http://localhost:8001.
Press **Open the demo account**, then **Plans > Subscribe** to see the checkout (demo only, nothing is charged).
All companies, people, jobs and prices are fictional.

**Profile:** upload a PDF resume to get your experience list and skills (rule-based, no AI).
`start_demo.bat` turns upload on. A public server keeps it off unless `ALLOW_UPLOAD=1` is set.
The data use notice shown at registration is [docs/data_use.md](docs/data_use.md).

Deploy to Azure: [docs/azure_demo.md](docs/azure_demo.md). Test: `python -m pytest`.

## Run with Docker and share now and then
1. Start Docker Desktop, fill in the job source keys in `.env` (see `.env.example`), then run `start.bat`.
2. `share.bat` prints a temporary public link; `stop_share.bat` closes it. The link changes each time.
3. The `scheduler` service fetches jobs once a day with Python, and catches up after the computer was off.

Data is kept in the Docker volume `appdata`. `docker compose down -v` deletes it.

## Jobs list and daily report
- **Jobs** shows each match as a card with a match gauge. Tabs: All, Pending, Gap, Tracker. Filters: title, place, work mode, minimum match.
- **Dashboard** is the daily report: new jobs today, pending, tracker, applied, interviews, gap, a 7 day chart, status bars, an updates feed and top skill gaps.
- Pending = untracked jobs at 60% match or more. Gap = untracked jobs below 60%. Applied counts Applied, Interview, Offer, Rejected and No Response.
- **Gap** analyses every job at 60% match or more (required and nice-to-have missing skills), with a report and charts of the most missing skills and areas (the report is Pro). It is worked out on each visit from the current job list, by keyword rules, with no AI service.
- Every status change is written to the `activity` table, which feeds the report. Days use Toronto time; set `APP_TZ` to change.
