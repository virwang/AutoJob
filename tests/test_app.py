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
    assert upload(a).headers["Location"] == "/timeline"
    page = a.get("/timeline").get_data(as_text=True)
    assert "Java Developer" in page and "Jul 2020 – Mar 2024" in page and "since 2020" in page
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
    assert "Java Developer" not in c.get("/timeline").get_data(as_text=True)
    upload(c, agree="on")
    assert "Java Developer" in c.get("/timeline").get_data(as_text=True)
