import hmac
import io
import os
import re
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from functools import wraps

from itsdangerous import BadData, URLSafeTimedSerializer
from flask import (Flask, abort, flash, g, redirect, render_template, request, send_file, session, url_for)
from openpyxl import Workbook
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from . import db as database
from .db import db
from . import jobmeta, mailer, report, resumes
from .demo import DEMO_HISTORY, PRO_PRICE, SAMPLE_RESUME, SAMPLE_TRACKED
from .matching import analyse, by_category, gap_report
from .notice import notice_html
from .resume import read_resume
from .skills import find_skills, normalize
from .sources import DEFAULT_QUERIES, fetch_all
from .timeline import build_view, parse, parse_personal, valid_date

FREE_TRACK_LIMIT = 20
STATUSES = ["Saved", "Applied", "Interview", "Offer", "Rejected", "No Response", "Withdrawn"]
PAGE_SIZE = 25
KINDS = ["Work", "Education", "Project", "Certificate", "Volunteer", "Activity", "Award"]
NOTICE_VERSION = "V1.3"


def stored_key(db_path):
    """Make a secret key once and keep it beside the database, so sign-ins survive restarts."""
    path = os.path.join(os.path.dirname(os.path.abspath(db_path)), "secret_key")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        DB_PATH=os.environ.get("DB_PATH", "data/jobmatch.db"),
        MAX_CONTENT_LENGTH=3 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
        DEMO_MODE=os.environ.get("DEMO_MODE") == "1",
        MAX_AGE_DAYS=int(os.environ.get("MAX_AGE_DAYS", "14")),
        **{k: os.environ.get(k, "").strip() for k in
           ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM", "SITE_URL")},
    )
    app.config.setdefault("INVITE_CODE", os.environ.get("INVITE_CODE", "").strip())
    app.config.update(config or {})
    on_azure = bool(os.environ.get("WEBSITE_SITE_NAME"))
    # Real uploads are always on for a private copy. A public demo must switch them on.
    app.config.setdefault("ALLOW_UPLOAD", not app.config["DEMO_MODE"] or os.environ.get("ALLOW_UPLOAD") == "1")
    # On a public server the key must come from the app settings, not from a file beside the data.
    if on_azure and len(app.config["SECRET_KEY"] or "") < 32:
        raise RuntimeError("Set the SECRET_KEY app setting (32 or more random characters).")
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = stored_key(app.config["DB_PATH"])
    if on_azure or os.environ.get("TRUST_PROXY") == "1":  # behind one proxy: see the real visitor address
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    database.init_app(app)
    closed = on_azure and app.config["ALLOW_UPLOAD"] and not app.config["INVITE_CODE"]
    hits = {}
    last_purge = [0.0]

    def limited(limit=10, seconds=600):
        now = time.time()
        key = (request.endpoint, (request.remote_addr or "").rsplit(":", 1)[0])
        recent = [t for t in hits.get(key, []) if now - t < seconds]
        hits[key] = recent + [now]
        return len(recent) >= limit

    def csrf_token():
        return session.setdefault("csrf", secrets.token_urlsafe(16))

    app.jinja_env.globals.update(csrf_token=csrf_token, statuses=STATUSES, pro_price=PRO_PRICE,
                                 sample_resume=SAMPLE_RESUME, card_facts=jobmeta.card_facts, age_label=jobmeta.age_label,
                                 initials=jobmeta.initials, logo_class=jobmeta.logo_class, tier=jobmeta.tier,
                                 donut=jobmeta.donut, today=report.today)

    @app.before_request
    def load_user():
        if app.config["DEMO_MODE"] and time.time() - last_purge[0] > 3600:
            last_purge[0] = time.time()
            purge_demo_users()
        uid = session.get("uid")
        g.user = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone() if uid else None
        if request.method == "POST" and not request.path.startswith("/tasks/"):
            sent = request.form.get("csrf", "")
            if not sent or not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()):
                abort(400, "Your session expired. Reload the page and try again.")

    @app.after_request
    def headers(resp):
        resp.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; form-action 'self'"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if session.get("uid"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not g.user:
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    def my_skills():
        return [s for s in g.user["skills"].split(",") if s]

    def is_pro():
        return g.user["plan"] == "pro"

    def all_results():
        have = my_skills()
        return [(j, analyse(j, have)) for j in db().execute("SELECT * FROM jobs")]

    @app.get("/")
    def home():
        return redirect(url_for("dashboard" if g.user else "login"))

    def purge_demo_users():
        db().execute("DELETE FROM users WHERE created < datetime('now','-1 day')")
        db().commit()

    @app.post("/demo-login")
    def demo_login():
        """One click: a throwaway account already filled with fictional data."""
        if not app.config["DEMO_MODE"]:
            abort(404)
        if limited(20):
            flash("Too many tries. Please wait a few minutes.")
            return redirect(url_for("login"))
        purge_demo_users()
        cur = db().execute("INSERT INTO users(email,password,skills) VALUES(?,?,?)",
                           (f"guest-{secrets.token_hex(4)}@example.com",
                            generate_password_hash(secrets.token_urlsafe(24)),
                            ",".join(sorted(find_skills(SAMPLE_RESUME)))))
        session.clear()
        session["uid"] = cur.lastrowid
        now = datetime.now(timezone.utc)
        for n, status in SAMPLE_TRACKED:
            db().execute("""INSERT INTO tracked(user_id,uid,title,company,location,url,status)
                SELECT ?,uid,title,company,location,url,? FROM jobs WHERE uid=?""",
                         (cur.lastrowid, status, f"demo:{n}"))
            row = db().execute("SELECT * FROM tracked WHERE user_id=? AND uid=?", (cur.lastrowid, f"demo:{n}")).fetchone()
            if not row:  # that job is not in the list (no demo jobs loaded)
                continue
            before = ""
            for new, days_ago in DEMO_HISTORY.get(n, [(status, 0)]):  # a believable week of changes
                at = (now - timedelta(days=days_ago, hours=days_ago and 2)).strftime("%Y-%m-%d %H:%M:%S")
                database.log_activity(db(), cur.lastrowid, row, before, new, at)
                db().execute("UPDATE tracked SET updated=? WHERE user_id=? AND uid=?", (at, cur.lastrowid, f"demo:{n}"))
                before = new
        database.save_timeline(db(), cur.lastrowid, parse(SAMPLE_RESUME))
        db().commit()
        return redirect(url_for("dashboard"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if app.config["DEMO_MODE"]:  # demo accounts last one day
            purge_demo_users()
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if limited(5):
                flash("Too many tries. Please wait a few minutes.")
            elif closed:
                flash("Sign-up is closed.")
            elif app.config["INVITE_CODE"] and not hmac.compare_digest(
                    request.form.get("invite", "").strip().encode(), app.config["INVITE_CODE"].encode()):
                flash("That invite code is not valid.")
            elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 200:
                flash("Enter a valid email address.")
            elif not 10 <= len(password) <= 128:
                flash("Use a password of 10 to 128 characters.")
            elif not request.form.get("agree"):
                flash("Please read and accept the data use notice.")
            elif db().execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                flash("That email cannot be used. Try signing in.")
            else:
                cur = db().execute("INSERT INTO users(email,password,consent) VALUES(?,?,?)",
                                   (email, generate_password_hash(password), f"{NOTICE_VERSION} {date.today()}"))
                db().commit()
                session.clear()
                session["uid"] = cur.lastrowid
                return redirect(url_for("profile"))
        return render_template("auth.html", mode="register", notice=notice_html())

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            if limited(10):
                flash("Too many tries. Please wait a few minutes.")
            else:
                row = db().execute("SELECT * FROM users WHERE email=?",
                                   (request.form.get("email", "").strip().lower(),)).fetchone()
                if row and check_password_hash(row["password"], request.form.get("password", "")[:128]):
                    session.clear()
                    session["uid"] = row["id"]
                    return redirect(url_for("dashboard"))
                flash("Wrong email or password.")
        return render_template("auth.html", mode="login")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    def fill_profile(text):
        """Copy what a resume says into the profile. Parts the resume lacks are left as they are."""
        skills = sorted(find_skills(text))
        entries = parse(text)
        if entries:
            db().execute("DELETE FROM timeline WHERE user_id=?", (g.user["id"],))
            database.save_timeline(db(), g.user["id"], entries)
        found = {k: v[:database.PERSONAL[k]] for k, v in parse_personal(text).items() if v}
        for column, value in found.items():  # column names come from the fixed list above
            db().execute(f"UPDATE users SET {column}=? WHERE id=?", (value, g.user["id"]))
        db().execute("UPDATE users SET skills=? WHERE id=?", (",".join(skills), g.user["id"]))
        flash(f"Found {len(skills)} skills and {len(entries)} experience entries. Please check them."
              if entries else f"Found {len(skills)} skills, but no dated entries. You can add entries by hand.")

    def no_entries():
        return not db().execute("SELECT 1 FROM timeline WHERE user_id=?", (g.user["id"],)).fetchone()

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        if request.method == "POST":
            form = request.form
            upload = request.files.get("resume")
            text, first, back = None, no_entries(), "profile"
            # only the fields that were sent are changed, so each card can save on its own
            changed = {k: form[k].strip()[:n] for k, n in {**database.PERSONAL, "title": 80, "location": 80}.items()
                       if k in form}
            if "skills" in form:
                changed["skills"] = ",".join(normalize(form["skills"]))
            for column, value in changed.items():  # column names come from the fixed lists above
                db().execute(f"UPDATE users SET {column}=? WHERE id=?", (value, g.user["id"]))
            if form.get("sample") and app.config["DEMO_MODE"]:
                text = SAMPLE_RESUME
            elif upload and upload.filename and app.config["ALLOW_UPLOAD"]:
                accepted = (g.user["consent"] or "").startswith(NOTICE_VERSION + " ")
                if (app.config["INVITE_CODE"] or on_azure) and g.user["email"].startswith("guest-"):
                    flash("The demo account cannot upload files. Register with an invite code, or use the sample resume.")
                elif not accepted and not form.get("agree"):
                    flash("Please read and accept the data use notice before uploading.")
                elif limited(30):
                    flash("Too many tries. Please wait a few minutes.")
                else:
                    data = upload.read()
                    try:
                        read = read_resume(upload.filename, data)
                    except ValueError as e:
                        flash(str(e))
                    else:
                        if not resumes.add(db(), app.config["SECRET_KEY"], g.user["id"], upload.filename, data):
                            flash(f"You already have {resumes.MAX_RESUMES} resumes. Remove one to add a new one.")
                        else:
                            db().execute("UPDATE users SET consent=? WHERE id=?",
                                         (f"{NOTICE_VERSION} {date.today()}", g.user["id"]))
                            if form.get("only"):
                                flash("Resume saved.")
                            else:
                                text = read
            elif changed:
                flash("Profile saved.")
            if text is not None:
                fill_profile(text)
                if first:
                    back = "welcome"  # first upload: check the basics, away from the history
            db().commit()
            return redirect(url_for("jobs" if form.get("next") == "jobs" else back))
        rows = db().execute("SELECT * FROM timeline WHERE user_id=?", (g.user["id"],)).fetchall()
        items = build_view([dict(r) for r in rows], date.today())
        return render_template("profile.html", skills=my_skills(), items=items, kinds=KINDS,
                               files=resumes.listing(db(), g.user["id"]), max_files=resumes.MAX_RESUMES,
                               accepted=(g.user["consent"] or "").startswith(NOTICE_VERSION + " "))

    def my_resume(resume_id):
        return resumes.read(db(), app.config["SECRET_KEY"], g.user["id"], resume_id) or abort(404)

    @app.get("/resumes/<int:resume_id>")
    @login_required
    def download_resume(resume_id):
        name, data = my_resume(resume_id)
        return send_file(io.BytesIO(data), mimetype="application/pdf", as_attachment=True, download_name=name)

    @app.post("/resumes/<int:resume_id>/fill")
    @login_required
    def fill_from_resume(resume_id):
        name, data = my_resume(resume_id)
        try:
            fill_profile(read_resume(name, data))
            db().commit()
        except ValueError as e:
            flash(str(e))
        return redirect(url_for("profile"))

    @app.post("/resumes/<int:resume_id>/delete")
    @login_required
    def delete_resume(resume_id):
        if not resumes.delete(db(), g.user["id"], resume_id):
            abort(404)
        db().commit()
        flash("Resume removed.")
        return redirect(url_for("profile", _anchor="resumes"))

    def signer():
        return URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="verify-email")

    def is_guest():
        return g.user["email"].startswith("guest-")

    @app.post("/account/verify")
    @login_required
    def send_verification():
        if not mailer.configured(app.config) or is_guest():
            abort(404)
        if limited(3):
            flash("Too many tries. Please wait a few minutes.")
        else:
            token = signer().dumps([g.user["id"], g.user["email"]])
            link = app.config["SITE_URL"].rstrip("/") + url_for("verify_email", token=token)
            try:
                mailer.send(app.config, g.user["email"], "Confirm your email for AutoJob",
                            f"Open this link within one day to get backup emails:\n\n{link}\n\n"
                            "If you did not ask for this, ignore this message.\n")
                flash("Check your inbox for the confirmation link.")
            except (OSError, ValueError) as e:  # smtplib errors are OSError
                app.logger.warning("verification mail failed: %s", type(e).__name__)
                flash("The email could not be sent. Please try again later.")
        return redirect(url_for("account"))

    @app.get("/verify/<token>")
    @login_required
    def verify_email(token):
        try:
            claim = signer().loads(token, max_age=86400)
        except BadData:
            claim = None
        if claim != [g.user["id"], g.user["email"]]:
            flash("That link is not valid for this account, or it has expired.")
        else:
            db().execute("UPDATE users SET verified=1 WHERE id=?", (g.user["id"],))
            db().commit()
            flash("Email confirmed. You will get a backup after each application.")
        return redirect(url_for("account"))

    def send_backup(row):
        """After an application: mail the job details and the saved resumes to the user's confirmed address."""
        if not mailer.configured(app.config) or is_guest():
            return
        if not g.user["verified"]:
            flash("No backup email yet: confirm your email on the Account page.")
            return
        files, left_out, total = [], [], 0
        for f in resumes.listing(db(), g.user["id"]):  # newest first
            found = resumes.read(db(), app.config["SECRET_KEY"], g.user["id"], f["id"])
            if found and total + len(found[1]) <= mailer.MAX_ATTACHED:
                files.append(found)
                total += len(found[1])
            else:
                left_out.append(f["name"])
        body = (f"You marked this job as Applied:\n\n{row['title']}\n{row['company']}\n{row['location']}\n{row['url']}\n\n"
                f"Date: {report.today()}\nAttached resumes: {len(files)}\n")
        if left_out:
            body += "Not attached (download them from your profile): " + ", ".join(left_out) + "\n"
        try:
            mailer.send(app.config, g.user["email"], f"Application backup: {row['title']} - {row['company']}", body, files)
            flash("A backup email with your resumes was sent to you.")
        except (OSError, ValueError) as e:
            app.logger.warning("backup mail failed: %s", type(e).__name__)
            flash("Your application was recorded, but the backup email could not be sent.")

    @app.get("/welcome")
    @login_required
    def welcome():
        return render_template("welcome.html", skills=my_skills())

    @app.post("/timeline/entry")
    @login_required
    def save_entry():
        f = request.form
        entry_id = f.get("id", "")
        if entry_id and not db().execute("SELECT 1 FROM timeline WHERE id=? AND user_id=?",
                                         (entry_id, g.user["id"])).fetchone():
            abort(404)
        if f.get("delete"):
            db().execute("DELETE FROM timeline WHERE id=? AND user_id=?", (entry_id, g.user["id"]))
        else:
            e = dict(kind=f.get("kind") if f.get("kind") in KINDS else "Work", title=f.get("title", "").strip()[:120],
                     org=f.get("org", "").strip()[:160], start=valid_date(f.get("start")),
                     end=valid_date(f.get("end"), allow_present=True), details=f.get("details", "").strip()[:3000])
            if not e["title"] or not e["start"]:
                flash("A title and a start date are needed.")
                return redirect(url_for("profile", _anchor="history"))
            if entry_id:
                db().execute('UPDATE timeline SET kind=?,title=?,org=?,start=?,"end"=?,details=? WHERE id=?',
                             (e["kind"], e["title"], e["org"], e["start"], e["end"], e["details"], entry_id))
            else:
                database.save_timeline(db(), g.user["id"], [e])
            # skills named in a new or changed entry join the skill list
            extra = find_skills(f"{e['title']}\n{e['org']}\n{e['details']}") - set(my_skills())
            db().execute("UPDATE users SET skills=? WHERE id=?",
                         (",".join(my_skills() + sorted(extra)), g.user["id"]))
        db().commit()
        return redirect(url_for("profile", _anchor="history"))

    @app.get("/jobs")
    @login_required
    def jobs():
        q = request.args.get("q", g.user["title"]).strip().lower()
        place = request.args.get("place", g.user["location"]).strip().lower()
        view = request.args.get("view", "all")
        view = view if view in ("all", "pending", "gap", "tracked") else "all"
        mode = request.args.get("mode", "")
        mode = mode if mode in ("remote", "hybrid", "on-site") else ""
        try:
            page = max(1, int(request.args.get("page", 1)))
            min_score = min(100, max(0, int(request.args.get("min", 0))))
        except ValueError:
            page, min_score = 1, 0
        words = q.split()
        results = all_results()
        saved = {t["uid"]: t["status"] for t in db().execute("SELECT * FROM tracked WHERE user_id=?", (g.user["id"],))}
        rep = report.build(results, my_tracked(), my_activity())  # the counts on the tabs and in the side panel
        rows = [(j, r) for j, r in results
                if all(w in f"{j['title']} {j['company']}".lower() for w in words)
                and place in j["location"].lower()]
        if view == "pending":
            rows = [x for x in rows if x[0]["uid"] not in saved and (x[1]["score"] or 0) >= report.PENDING_MIN]
        elif view == "gap":
            rows = [x for x in rows if x[0]["uid"] not in saved and x[1]["score"] is not None
                    and x[1]["score"] < report.PENDING_MIN]
        elif view == "tracked":
            rows = [x for x in rows if x[0]["uid"] in saved]
        if mode:
            rows = [x for x in rows if jobmeta.card_facts(x[0])["mode"].lower() == mode]
        if min_score:
            rows = [x for x in rows if x[1]["score"] is not None and x[1]["score"] >= min_score]
        rows.sort(key=lambda x: (x[1]["score"] is not None, x[1]["score"] or 0, x[0]["posted"]), reverse=True)
        return render_template("jobs.html", rows=rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE], total=len(rows),
                               page=page, more=len(rows) > page * PAGE_SIZE, q=q, place=place, saved=saved,
                               has_skills=bool(my_skills()), view=view, mode=mode, min_score=min_score, rep=rep,
                               now=report.today(), here=request.full_path.rstrip("?"), pending_min=report.PENDING_MIN)

    @app.get("/dashboard")
    @login_required
    def dashboard():
        rep = report.build(all_results(), my_tracked(), my_activity())
        return render_template("dashboard.html", rep=rep, has_skills=bool(my_skills()), now=rep["date"],
                               follow_days=report.STALE_DAYS, pending_min=report.PENDING_MIN)

    @app.get("/jobs/<int:job_id>")
    @login_required
    def job(job_id):
        row = db().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone() or abort(404)
        result = analyse(row, my_skills())
        saved = db().execute("SELECT status FROM tracked WHERE user_id=? AND uid=?",
                             (g.user["id"], row["uid"])).fetchone()
        groups = by_category(result["missing_required"] + result["missing_nice"]) if is_pro() else {}
        return render_template("job.html", job=row, r=result, groups=groups, status=saved["status"] if saved else "")

    @app.post("/jobs/<int:job_id>/track")
    @login_required
    def track(job_id):
        row = db().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone() or abort(404)
        saved = set_status(row, request.form.get("status", ""))
        if saved and app.config["DEMO_MODE"] and request.form.get("demo_apply"):
            flash("Demo application recorded as Applied. Nothing was sent to the employer.")
        back = request.form.get("next", "")
        # only come back to a page of this site
        return redirect(back if back.startswith("/") and not back.startswith("//") and "\\" not in back
                        else url_for("job", job_id=job_id))

    def set_status(row, status):
        key = (g.user["id"], row["uid"])
        applied_before = db().execute("SELECT 1 FROM activity WHERE user_id=? AND uid=? AND new_status='Applied'",
                                      key).fetchone()
        exists = db().execute("SELECT status FROM tracked WHERE user_id=? AND uid=?", key).fetchone()
        if not status:
            db().execute("DELETE FROM tracked WHERE user_id=? AND uid=?", key)
            if exists:
                database.log_activity(db(), g.user["id"], row, exists["status"], "")
        elif status not in STATUSES:
            abort(400)
        elif exists:
            db().execute("UPDATE tracked SET status=?, updated=CURRENT_TIMESTAMP WHERE user_id=? AND uid=?",
                         (status, *key))
            if exists["status"] != status:
                database.log_activity(db(), g.user["id"], row, exists["status"], status)
        else:
            count = db().execute("SELECT COUNT(*) FROM tracked WHERE user_id=?", (g.user["id"],)).fetchone()[0]
            if not is_pro() and count >= FREE_TRACK_LIMIT:
                flash(f"The free plan tracks {FREE_TRACK_LIMIT} jobs. Remove one, or see Pro.")
                return False
            db().execute("INSERT INTO tracked(user_id,uid,title,company,location,url,status) VALUES(?,?,?,?,?,?,?)",
                         (*key, row["title"], row["company"], row["location"], row["url"], status))
            database.log_activity(db(), g.user["id"], row, "", status)
        db().commit()
        if status == "Applied" and not applied_before:
            send_backup(row)  # once per job
        return True

    def my_tracked():
        return db().execute("SELECT * FROM tracked WHERE user_id=? ORDER BY updated DESC", (g.user["id"],)).fetchall()

    def my_activity():
        return db().execute("SELECT * FROM activity WHERE user_id=? ORDER BY at DESC", (g.user["id"],)).fetchall()

    @app.route("/tracker", methods=["GET", "POST"])
    @login_required
    def tracker():
        if request.method == "POST":
            row = db().execute("SELECT * FROM tracked WHERE user_id=? AND uid=?",
                               (g.user["id"], request.form.get("uid", ""))).fetchone() or abort(404)
            set_status(row, request.form.get("status", ""))
            return redirect(url_for("tracker"))
        return render_template("tracker.html", items=my_tracked(), limit=FREE_TRACK_LIMIT)

    @app.get("/tracker.xlsx")
    @login_required
    def export():
        if not is_pro():
            return redirect(url_for("plans"))
        wb = Workbook()
        ws = wb.active
        ws.append(["Job Title", "Company", "Location", "Status", "Updated", "Link"])
        for t in my_tracked():
            ws.append([t["title"], t["company"], t["location"], t["status"], t["updated"][:10], t["url"]])
            for cell in ws[ws.max_row]:
                cell.data_type = "s"  # job text must never run as a formula
        for col, width in zip("ABCDEF", (40, 28, 24, 14, 12, 60)):
            ws.column_dimensions[col].width = width
        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        return send_file(out, as_attachment=True, download_name="job-tracker.xlsx")

    @app.get("/gap")
    @login_required
    def gap():
        """Worked out on each visit, so it always matches the newest jobs and skills."""
        report_ = gap_report(all_results(), report.PENDING_MIN) if my_skills() else None
        page = max(1, request.args.get("page", 1, type=int))
        rows = report_["jobs"][(page - 1) * PAGE_SIZE:page * PAGE_SIZE] if report_ else []
        advice = {j["id"]: by_category(r["missing_required"] + r["missing_nice"]) for j, r in rows} if is_pro() else {}
        seen = db().execute("SELECT MAX(seen) FROM jobs").fetchone()[0]
        return render_template("gap.html", gaps=report_, rows=rows, advice=advice, page=page,
                               more=bool(report_) and report_["total"] > page * PAGE_SIZE,
                               updated=report.local_day(seen), now=report.today(), min_score=report.PENDING_MIN)

    @app.get("/plans")
    def plans():
        return render_template("plans.html", limit=FREE_TRACK_LIMIT)

    @app.route("/subscribe", methods=["GET", "POST"])
    @login_required
    def subscribe():
        """Pretend checkout for the demo: no payment, no card details."""
        if not app.config["DEMO_MODE"]:
            abort(404)
        if request.method == "POST":
            plan = "free" if request.form.get("action") == "cancel" else "pro"
            db().execute("UPDATE users SET plan=? WHERE id=?", (plan, g.user["id"]))
            db().commit()
            flash("Payment complete (demo). You are now on Pro. Nothing was charged." if plan == "pro"
                  else "You are back on the Free plan.")
            return redirect(url_for("subscribe"))
        return render_template("subscribe.html")

    @app.get("/privacy")
    def privacy():
        return render_template("privacy.html", notice=notice_html())

    @app.route("/account", methods=["GET", "POST"])
    @login_required
    def account():
        if request.method == "POST":
            guest = app.config["DEMO_MODE"] and g.user["email"].startswith("guest-")
            if not guest and (limited(5) or not check_password_hash(g.user["password"],
                                                                    request.form.get("password", "")[:128])):
                flash("Wrong password. Nothing was deleted.")
            else:
                db().execute("DELETE FROM users WHERE id=?", (g.user["id"],))
                db().commit()
                session.clear()
                flash("Your account and data were deleted.")
                return redirect(url_for("register"))
        return render_template("account.html", mail_ready=mailer.configured(app.config))

    # ---- operator tasks, protected by TASK_TOKEN ----
    def task_auth():
        token = os.environ.get("TASK_TOKEN", "")
        sent = request.headers.get("Authorization", "")
        if len(token) < 20 or not hmac.compare_digest(sent.encode(), f"Bearer {token}".encode()):
            abort(404)

    def run_fetch():
        if app.config["DEMO_MODE"]:
            return {"fetched": 0, "errors": ["demo mode: real jobs are off"]}
        days = app.config["MAX_AGE_DAYS"]
        titles = [r[0] for r in db().execute(
            "SELECT lower(title) t FROM users WHERE title<>'' GROUP BY t ORDER BY COUNT(*) DESC LIMIT 20")]
        found, errors = fetch_all(list(dict.fromkeys(titles + DEFAULT_QUERIES)), days)
        database.save_jobs(db(), found, days)
        return {"fetched": len(found), "errors": errors}

    @app.post("/tasks/fetch")
    def task_fetch():
        task_auth()
        return run_fetch()

    @app.post("/tasks/set-plan")
    def task_set_plan():
        task_auth()
        plan = request.form.get("plan")
        if plan not in ("free", "pro"):
            abort(400)
        cur = db().execute("UPDATE users SET plan=? WHERE email=?", (plan, request.form.get("email", "").lower()))
        db().commit()
        return {"updated": cur.rowcount}

    app.extensions["fetch_jobs"] = run_fetch

    @app.cli.command("fetch-jobs")
    def fetch_cmd():
        print(run_fetch())

    @app.cli.command("seed-demo")
    def seed_cmd():
        """Fictional jobs for local testing only."""
        from .demo import demo_jobs
        database.save_jobs(db(), demo_jobs(), app.config["MAX_AGE_DAYS"])
        print("Demo jobs added.")

    return app
