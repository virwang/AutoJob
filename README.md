# Job Match (Canada): public demo

Register, list your skills, see fictional Canadian jobs with a match score and skill gaps, and track applications.

**Stack:** Python, Flask, Jinja, SQLite, HTML, CSS, Waitress.

## Run on Windows
Install Python 3.12, then double-click `start_demo.bat`. It opens http://localhost:8001.
Press **Open the demo account**, then **Plans > Subscribe** to see the checkout (demo only, nothing is charged).
All companies, people, jobs and prices are fictional.

**Timeline:** upload a PDF resume on **Profile** to get a dated timeline and skill list (rule-based, no AI).
`start_demo.bat` turns upload on. A public server keeps it off unless `ALLOW_UPLOAD=1` is set.
The data use notice shown at registration is [docs/data_use.md](docs/data_use.md).

Deploy to Azure: [docs/azure_demo.md](docs/azure_demo.md). Test: `python -m pytest`.

## Jobs list and daily report
- **Jobs** shows each match as a card with a match gauge. Tabs: All, Pending, Gap, Tracker. Filters: title, place, work mode, minimum match.
- **Dashboard** is the daily report: new jobs today, pending, tracker, applied, interviews, gap, a 7 day chart, status bars, an updates feed and top skill gaps.
- Pending = untracked jobs at 60% match or more. Gap = untracked jobs below 60%. Applied counts Applied, Interview, Offer, Rejected and No Response.
- Every status change is written to the `activity` table, which feeds the report. Days use Toronto time; set `APP_TZ` to change.
