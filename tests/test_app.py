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


def test_resume_match_and_plans(app):
    c = signup(app)
    resume = (io.BytesIO(b"Java, Spring Boot, React, SQL, Git"), "cv.txt")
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
    c.post("/profile", data=dict(csrf=token(c, "/profile"), skills="", resume=(io.BytesIO(b"Java"), "cv.txt")),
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
