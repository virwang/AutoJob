import io
import re

import pytest

from jobmatch.app import create_app
from jobmatch.db import connect, save_jobs
from jobmatch.demo import demo_jobs
from jobmatch.matching import analyse
from jobmatch.skills import find_skills, normalize

TOKEN = "t" * 30


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("TASK_TOKEN", TOKEN)
    app = create_app({"DB_PATH": str(tmp_path / "t.db"), "SECRET_KEY": "test", "TESTING": True})
    save_jobs(connect(app.config["DB_PATH"]), demo_jobs(), 14)
    return app


def token(c, path="/register"):
    return re.search(r'name="csrf" value="([^"]+)"', c.get(path).get_data(as_text=True)).group(1)


def signup(app, email="a@example.com"):
    c = app.test_client()
    r = c.post("/register", data=dict(csrf=token(c), email=email, password="long-password-1", agree="on"))
    assert r.status_code == 302
    return c


def set_plan(c, email, plan):
    return c.post("/tasks/set-plan", data=dict(email=email, plan=plan),
                  headers={"Authorization": f"Bearer {TOKEN}"})


def test_skill_words():
    assert "Java" not in find_skills("JavaScript only")
    assert {"C#", "C++", ".NET"} <= find_skills("We use C#, C++ and .NET.")
    assert normalize("js, excel, Juggling") == ["JavaScript", "Excel", "Juggling"]


def test_scoring():
    job = {"title": "Dev", "description": "Java, SQL, React.\nNice to have: Docker"}
    r = analyse(job, ["Java", "SQL"])
    assert r["score"] == 57 and r["missing_required"] == ["React"] and r["missing_nice"] == ["Docker"]
    assert analyse({"title": "Helper", "description": "Friendly person"}, ["Java"])["score"] is None


def test_needs_login_and_csrf(app):
    c = app.test_client()
    assert c.get("/jobs").status_code == 302
    assert c.post("/register", data={}).status_code == 400


def pdf(text):
    """A minimal one-page PDF with one line of text per line of input."""
    lines = [l.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for l in text.splitlines()]
    stream = ("BT /F1 10 Tf 12 TL 40 800 Td " + " ".join(f"({l}) Tj T*" for l in lines) + " ET").encode("cp1252")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref)
    return io.BytesIO(bytes(out))


def test_only_readable_pdf_is_accepted():
    from jobmatch.resume import read_resume
    assert "Java" in read_resume("cv.PDF", pdf("Java").read())
    for name, data in [("cv.txt", b"Java"), ("cv.docx", b"PK"), ("cv.pdf", b"Java"), ("cv.pdf", pdf("").read())]:
        with pytest.raises(ValueError):
            read_resume(name, data)


def test_resume_match_and_plans(app):
    c = signup(app)
    resume = (pdf("Java, Spring Boot, React, SQL, Git"), "cv.pdf")
    c.post("/profile", data=dict(csrf=token(c, "/profile"), skills="", resume=resume),
           content_type="multipart/form-data")
    listing = c.get("/jobs").get_data(as_text=True)
    assert "Junior Full Stack Developer" in listing and "%" in listing
    assert "Pro splits" in c.get("/jobs/1").get_data(as_text=True)
    assert c.get("/tracker.xlsx").status_code == 302
    assert set_plan(c, "a@example.com", "pro").json == {"updated": 1}
    assert "Missing: required" in c.get("/jobs/1").get_data(as_text=True)
    assert "Jobs asking" in c.get("/gap").get_data(as_text=True)
    c.post("/jobs/1/track", data=dict(csrf=token(c, "/profile"), status="Applied"))
    assert c.get("/tracker.xlsx").data[:2] == b"PK"


def test_users_are_separate_and_can_delete(app):
    a, b = signup(app), signup(app, "b@example.com")
    a.post("/jobs/1/track", data=dict(csrf=token(a, "/profile"), status="Saved"))
    assert "Junior Full Stack" not in b.get("/tracker").get_data(as_text=True)
    a.post("/account", data=dict(csrf=token(a, "/profile"), password="long-password-1"))
    assert a.get("/jobs").status_code == 302
    con = connect(app.config["DB_PATH"])
    assert con.execute("SELECT COUNT(*) FROM tracked").fetchone()[0] == 0


def test_free_limit(app, monkeypatch):
    monkeypatch.setattr("jobmatch.app.FREE_TRACK_LIMIT", 1)
    c = signup(app)
    for job_id in (1, 2):
        c.post(f"/jobs/{job_id}/track", data=dict(csrf=token(c, "/profile"), status="Saved"))
    assert connect(app.config["DB_PATH"]).execute("SELECT COUNT(*) FROM tracked").fetchone()[0] == 1


def test_tasks_need_token(app):
    c = app.test_client()
    assert c.post("/tasks/fetch").status_code == 404
    assert c.post("/tasks/set-plan", headers={"Authorization": "Bearer wrong"}).status_code == 404


def test_demo_mode_takes_no_files_or_real_jobs(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    app = create_app({"DB_PATH": str(tmp_path / "d.db"), "SECRET_KEY": "test"})
    c = signup(app)
    assert 'type="file"' not in c.get("/profile").get_data(as_text=True)
    c.post("/profile", data=dict(csrf=token(c, "/profile"), skills="", resume=(pdf("Java"), "cv.pdf")),
           content_type="multipart/form-data")
    assert connect(app.config["DB_PATH"]).execute("SELECT skills FROM users").fetchone()[0] == ""
    assert app.extensions["fetch_jobs"]()["fetched"] == 0


def test_demo_subscribe(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    app = create_app({"DB_PATH": str(tmp_path / "d.db"), "SECRET_KEY": "test"})
    c = signup(app)
    page = c.get("/subscribe").get_data(as_text=True)
    assert "Demo checkout" in page and 'name="card"' not in page
    c.post("/subscribe", data=dict(csrf=token(c, "/subscribe")))
    plan = lambda: connect(app.config["DB_PATH"]).execute("SELECT plan FROM users").fetchone()[0]
    assert plan() == "pro"
    c.post("/subscribe", data=dict(csrf=token(c, "/subscribe"), action="cancel"))
    assert plan() == "free"


def test_no_fake_subscribe_outside_demo(app):
    c = signup(app)
    assert c.get("/subscribe").status_code == 404


def test_demo_account_is_ready_to_show(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    app = create_app({"DB_PATH": str(tmp_path / "d.db"), "SECRET_KEY": "test"})
    save_jobs(connect(app.config["DB_PATH"]), demo_jobs(), 14)
    c = app.test_client()
    assert c.post("/demo-login", data=dict(csrf=token(c, "/login"))).status_code == 302
    assert "Interview" in c.get("/tracker").get_data(as_text=True)
    c.post("/jobs/3/track", data=dict(csrf=token(c, "/profile"), status="Applied", demo_apply="1"))
    assert connect(app.config["DB_PATH"]).execute("SELECT status FROM tracked WHERE uid='demo:3'").fetchone()[0] == "Applied"


def test_no_demo_login_outside_demo(app):
    c = app.test_client()
    assert c.post("/demo-login", data=dict(csrf=token(c))).status_code == 404


RESUME = """Sam Test
sam@example.com | 519-555-0100
SUMMARY
Developer since 2019 with Java.
EXPERIENCE
Java Developer Jul 2020 – Mar 2024
Sample Co, Taipei
• Built Spring Boot services and REST APIs, and supported users with Power
BI reports since 2021.
Acme Labs
Intern | 2019 - 2020
• Wrote Python scripts.
EDUCATION
Diploma in Software Sep 2025 - Present
Example College
"""


def test_timeline_parser():
    from jobmatch.timeline import parse
    jobs = parse(RESUME)
    assert [(e["title"], e["start"], e["end"]) for e in jobs] == [
        ("Java Developer", "2020-07", "2024-03"), ("Acme Labs", "2019", "2020"),
        ("Diploma in Software", "2025-09", "present")]
    assert jobs[0]["org"] == "Sample Co, Taipei" and "Power BI reports" in jobs[0]["details"]
    assert jobs[2]["kind"] == "Education"
    assert parse("Developer 2020年3月 至 至今\n公司")[0]["start"] == "2020-03"


def upload(c, **extra):
    data = dict(csrf=token(c, "/profile"), skills="", resume=(pdf(RESUME), "cv.pdf"), **extra)
    return c.post("/profile", data=data, content_type="multipart/form-data")


def test_upload_builds_private_timeline(app):
    a, b = signup(app), signup(app, "b@example.com")
    assert upload(a).headers["Location"] == "/welcome"
    page = a.get("/profile").get_data(as_text=True)
    assert "Java Developer" in page and "Jul 2020 – Mar 2024" in page
    con = connect(app.config["DB_PATH"])
    stored = " ".join(str(v) for r in con.execute("SELECT * FROM timeline") for v in r)
    assert "sam@example.com" not in stored and "555-0100" not in stored
    entry = con.execute("SELECT id FROM timeline").fetchone()[0]
    assert b.post("/timeline/entry", data=dict(csrf=token(b, "/profile"), id=entry, delete="1")).status_code == 404
    a.post("/account", data=dict(csrf=token(a, "/profile"), password="long-password-1"))
    assert con.execute("SELECT COUNT(*) FROM timeline").fetchone()[0] == 0


def test_register_needs_notice_and_guest_upload_needs_consent(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.setenv("ALLOW_UPLOAD", "1")
    app = create_app({"DB_PATH": str(tmp_path / "d.db"), "SECRET_KEY": "test"})
    c = app.test_client()
    page = c.get("/register").get_data(as_text=True)
    assert "How we use your data" in page and "consent.js" in page
    c.post("/register", data=dict(csrf=token(c), email="n@example.com", password="long-password-1"))
    assert connect(app.config["DB_PATH"]).execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    c.post("/demo-login", data=dict(csrf=token(c, "/login")))
    upload(c)
    assert "Java Developer" not in c.get("/profile").get_data(as_text=True)
    upload(c, agree="on")
    assert "Java Developer" in c.get("/profile").get_data(as_text=True)


def demo_client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    app = create_app({"DB_PATH": str(tmp_path / "r.db"), "SECRET_KEY": "test"})
    save_jobs(connect(app.config["DB_PATH"]), demo_jobs(), 14)
    c = app.test_client()
    c.post("/demo-login", data=dict(csrf=token(c, "/login")))
    return app, c


def test_dashboard_counts_add_up(tmp_path, monkeypatch):
    from jobmatch.report import APPLIED, build, local_day, today
    app, c = demo_client(tmp_path, monkeypatch)
    page = c.get("/dashboard").get_data(as_text=True)
    assert "Daily report" in page and "Pending" in page and "Tracker by status" in page
    con = connect(app.config["DB_PATH"])
    uid = con.execute("SELECT id FROM users").fetchone()[0]
    tracked = con.execute("SELECT * FROM tracked WHERE user_id=?", (uid,)).fetchall()
    skills = con.execute("SELECT skills FROM users WHERE id=?", (uid,)).fetchone()[0].split(",")
    results = [(j, analyse(j, skills)) for j in con.execute("SELECT * FROM jobs")]
    rep = build(results, tracked, con.execute("SELECT * FROM activity WHERE user_id=?", (uid,)).fetchall())
    # every job is in exactly one of: tracker, pending, gap, unscored
    assert rep["tracked"] + len(rep["pending"]) + len(rep["gap"]) + len(rep["unscored"]) == len(results)
    assert rep["applied"] == sum(1 for t in tracked if t["status"] in APPLIED) == 3
    assert rep["interviews"] == 1 and rep["applied_today"] == 1 and rep["updates_today"] == 3  # job 2 applied, job 5 saved, job 7 rejected today
    assert all(a["new_status"] for a in con.execute("SELECT * FROM activity WHERE user_id=?", (uid,)))


def test_status_change_is_logged_and_shows_in_report(tmp_path, monkeypatch):
    app, c = demo_client(tmp_path, monkeypatch)
    c.post("/jobs/3/track", data=dict(csrf=token(c, "/profile"), status="Saved", next="/dashboard"))
    r = c.post("/jobs/3/track", data=dict(csrf=token(c, "/profile"), status="Applied", next="/dashboard"))
    assert r.headers["Location"] == "/dashboard"
    rows = connect(app.config["DB_PATH"]).execute(
        "SELECT old_status,new_status FROM activity WHERE uid='demo:3' ORDER BY id").fetchall()
    assert [tuple(x) for x in rows] == [("", "Saved"), ("Saved", "Applied")]
    assert "Saved → Applied" in c.get("/dashboard").get_data(as_text=True)


def test_track_never_redirects_off_site(tmp_path, monkeypatch):
    app, c = demo_client(tmp_path, monkeypatch)
    for bad in ("https://evil.example", "//evil.example", "/\\evil.example"):
        r = c.post("/jobs/3/track", data=dict(csrf=token(c, "/profile"), status="Saved", next=bad))
        assert r.headers["Location"] == "/jobs/3"


def test_jobs_page_views_and_filters(tmp_path, monkeypatch):
    app, c = demo_client(tmp_path, monkeypatch)
    page = c.get("/jobs?q=&place=").get_data(as_text=True)
    assert "STRONG MATCH" in page and "gauge" in page and "Pending" in page
    pending = c.get("/jobs?q=&place=&view=pending").get_data(as_text=True)
    gap = c.get("/jobs?q=&place=&view=gap").get_data(as_text=True)
    assert "Marketing Coordinator" in gap and "Marketing Coordinator" not in pending
    assert "Interview" in c.get("/jobs?q=&place=&view=tracked").get_data(as_text=True)
    assert "Make-Believe Harbour" in c.get("/jobs?q=&place=&mode=remote").get_data(as_text=True)
    assert c.get("/jobs?q=&place=&min=abc").status_code == 200


def test_pages_use_no_inline_style_or_script(tmp_path, monkeypatch):
    """The site's security header blocks inline style and script, so none may be written."""
    app, c = demo_client(tmp_path, monkeypatch)
    for path in ("/dashboard", "/jobs?q=&place=", "/tracker", "/gap"):
        html = c.get(path).get_data(as_text=True)
        assert " style=" not in html and "<style" not in html and "<script>" not in html, path


def test_invite_code(tmp_path):
    app = create_app({"DB_PATH": str(tmp_path / "i.db"), "SECRET_KEY": "test", "INVITE_CODE": "open-sesame"})
    c = app.test_client()
    data = dict(email="i@example.com", password="long-password-1", agree="on")
    assert c.post("/register", data=dict(data, csrf=token(c), invite="wrong")).status_code == 200
    assert c.post("/register", data=dict(data, csrf=token(c), invite="open-sesame")).status_code == 302


def test_public_server_needs_secret_key_and_invite(tmp_path, monkeypatch):
    monkeypatch.setenv("WEBSITE_SITE_NAME", "x")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("INVITE_CODE", raising=False)
    with pytest.raises(RuntimeError):
        create_app({"DB_PATH": str(tmp_path / "s.db")})
    app = create_app({"DB_PATH": str(tmp_path / "s.db"), "SECRET_KEY": "k" * 64})
    c = app.test_client()
    r = c.post("/register", data=dict(csrf=token(c), email="c@example.com", password="long-password-1", agree="on"))
    assert "Sign-up is closed" in r.get_data(as_text=True)


def test_upload_keeps_descriptions_without_contacts(tmp_path):
    app = create_app({"DB_PATH": str(tmp_path / "u.db"), "SECRET_KEY": "test"})
    c = signup(app)
    csrf = token(c, "/profile")
    import jobmatch.app as module
    original = module.read_resume
    module.read_resume = lambda *a: "Experience\nDeveloper Jan 2020 - Present\nAcme\n- Built Python tools. Ask boss@example.com."
    try:
        c.post("/profile", data=dict(csrf=csrf, resume=(io.BytesIO(b"x"), "r.pdf")))
    finally:
        module.read_resume = original
    details = connect(app.config["DB_PATH"]).execute("SELECT details FROM timeline").fetchone()[0]
    assert "Built Python tools" in details and "boss@example.com" not in details

def test_company_boards_keep_canada_only():
    from jobmatch.sources import in_canada
    for place in ["Toronto, ON", "London, ON", "Remote - Canada", "Halifax, NS", "Mississauga",
                  "New York, NY; Toronto, ON"]:
        assert in_canada(place), place
    for place in ["Vancouver, WA", "Waterloo, Belgium", "London, UK", "On-site - New York, NY",
                  "Remote on US East", "Ontario, CA", "Taipei, Taiwan", ""]:
        assert not in_canada(place), place

def test_community_projects_are_not_counted_as_work():
    from jobmatch.timeline import parse
    text = "EXPERIENCE\nDeveloper Jul 2020 - Mar 2024\nExample Co\nCOMMUNITY PROJECTS\nSample App May 2026 - Nov 2026\nTeam capstone"
    assert [e["kind"] for e in parse(text)] == ["Work", "Project"]


def test_ten_resumes_then_remove_one(app):
    a, b = signup(app), signup(app, "b@example.com")
    for _ in range(11):
        upload(a, only="1")
    con = connect(app.config["DB_PATH"])
    assert con.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 10
    assert not con.execute("SELECT data FROM resumes").fetchone()[0].startswith(b"%PDF")  # encrypted
    assert con.execute("SELECT COUNT(*) FROM timeline").fetchone()[0] == 0  # "upload only" fills nothing
    first = con.execute("SELECT MIN(id) FROM resumes").fetchone()[0]
    assert a.get(f"/resumes/{first}").data.startswith(b"%PDF")
    assert b.get(f"/resumes/{first}").status_code == 404
    assert b.post(f"/resumes/{first}/delete", data=dict(csrf=token(b, "/profile"))).status_code == 404
    a.post(f"/resumes/{first}/delete", data=dict(csrf=token(a, "/profile")))
    upload(a, only="1")
    assert con.execute("SELECT COUNT(*) FROM resumes").fetchone()[0] == 10


def test_personal_details_from_resume_and_by_hand(app):
    c = signup(app)
    upload(c)
    row = lambda: connect(app.config["DB_PATH"]).execute("SELECT * FROM users").fetchone()
    assert (row()["name"], row()["phone"], row()["about"]) == ("Sam Test", "519-555-0100", "Developer since 2019 with Java.")
    c.post("/profile", data=dict(csrf=token(c, "/profile"), headline="Java Developer"))
    assert row()["headline"] == "Java Developer" and row()["name"] == "Sam Test" and "Java" in row()["skills"]


def test_backup_email_once_per_job_and_only_to_confirmed_address(app, monkeypatch):
    sent = []
    monkeypatch.setattr("jobmatch.mailer.send", lambda config, to, subject, body, attachments=(): sent.append(
        (to, body, list(attachments))))
    app.config.update(SMTP_HOST="smtp.example.com", MAIL_FROM="app@example.com", SITE_URL="https://app.example.com")
    c = signup(app)
    upload(c, only="1")
    apply = lambda job, status="Applied": c.post(f"/jobs/{job}/track", data=dict(csrf=token(c, "/profile"), status=status))
    apply(1)
    assert sent == []  # not confirmed yet
    c.post("/account/verify", data=dict(csrf=token(c, "/profile")))
    link = re.search(r"https://app\.example\.com(/verify/\S+)", sent.pop()[1]).group(1)
    other = signup(app, "b@example.com")
    other.get(link)
    assert connect(app.config["DB_PATH"]).execute("SELECT SUM(verified) FROM users").fetchone()[0] == 0
    c.get(link)
    apply(2)
    apply(2, "Interview")
    apply(2)
    assert len(sent) == 1 and sent[0][0] == "a@example.com"
    assert sent[0][2][0][0] == "cv.pdf" and sent[0][2][0][1].startswith(b"%PDF")


def test_gap_page_analyses_every_good_match(tmp_path, monkeypatch):
    from jobmatch.matching import gap_report
    app, c = demo_client(tmp_path, monkeypatch)
    con = connect(app.config["DB_PATH"])
    skills = con.execute("SELECT skills FROM users").fetchone()[0].split(",")
    results = [(j, analyse(j, skills)) for j in con.execute("SELECT * FROM jobs")]
    gaps = gap_report(results, 60)
    assert gaps["total"] == sum(1 for _, r in results if (r["score"] or 0) >= 60) > 0
    assert all(s["n"] == s["required"] + s["nice"] <= gaps["total"] for s in gaps["skills"])
    assert [s["n"] for s in gaps["skills"]] == sorted((s["n"] for s in gaps["skills"]), reverse=True)

    free = c.get("/gap").get_data(as_text=True)
    assert "Job by job" in free and "Missing" in free  # every job shows its missing skills
    assert "Most often missing" not in free and "Gaps by area" not in free  # the report is Pro
    assert "Marketing Coordinator" not in free  # below 60%
    c.post("/subscribe", data=dict(csrf=token(c, "/profile"), action="subscribe"))
    pro = c.get("/gap").get_data(as_text=True)
    assert "Most missing skills" in pro and "Gaps by area" in pro and "Jobs asking" in pro
    assert " style=" not in pro
    assert c.get("/gap?page=abc").status_code == 200


def test_scheduler_fetches_once_a_day(tmp_path, monkeypatch):
    from jobmatch import scheduler
    marker = str(tmp_path / "last_fetch")
    assert scheduler.due(marker, 0)
    app = create_app({"DB_PATH": str(tmp_path / "s.db"), "SECRET_KEY": "test"})
    app.extensions["fetch_jobs"] = lambda: {"fetched": 0, "errors": []}
    scheduler.run_once(app, marker)
    import os, time
    assert scheduler.due(marker, time.time())  # nothing fetched, so it tries again
    app.extensions["fetch_jobs"] = lambda: {"fetched": 3, "errors": []}
    scheduler.run_once(app, marker)
    assert not scheduler.due(marker, time.time())
    assert scheduler.due(marker, os.path.getmtime(marker) + scheduler.DAY)
