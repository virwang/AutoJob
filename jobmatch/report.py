"""The daily report: counts for pending, tracker, gap, applied and what changed today."""
import os
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from .matching import gap_report

APPLIED = ("Applied", "Interview", "Offer", "Rejected", "No Response")  # a job counts as applied from here on
PENDING_MIN = 60  # an untracked job at or above this score waits for your decision
STALE_DAYS = 7


def zone():
    """The clock the report uses. Set APP_TZ to change it. Falls back to UTC if the zone is unknown."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(os.environ.get("APP_TZ", "America/Toronto"))
    except Exception:
        return timezone.utc


def today():
    return datetime.now(zone()).date()


def local_day(stamp):
    """SQLite stores UTC. Turn 'YYYY-MM-DD HH:MM:SS' into the date on the report clock."""
    try:
        return datetime.strptime(stamp[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone(zone()).date()
    except (TypeError, ValueError):
        return None


def day_name(day, now):
    gap = (now - day).days
    return "Today" if gap == 0 else "Yesterday" if gap == 1 else day.strftime("%b %d")


def bucket(results, tracked_uids):
    """Split every job you have not tracked into pending, gap and unscored. No job is in two lists."""
    pending, gap, unscored = [], [], []
    for job, r in results:
        if job["uid"] in tracked_uids:
            continue
        if r["score"] is None:
            unscored.append((job, r))
        elif r["score"] >= PENDING_MIN:
            pending.append((job, r))
        else:
            gap.append((job, r))
    key = lambda x: (x[1]["score"] or 0, x[0]["posted"])
    pending.sort(key=key, reverse=True)
    gap.sort(key=key, reverse=True)
    return pending, gap, unscored


def build(results, tracked, activity, now=None):
    now = now or today()
    tracked_uids = {t["uid"] for t in tracked}
    pending, gap, unscored = bucket(results, tracked_uids)
    status = Counter(t["status"] for t in tracked)
    applied = sum(status[s] for s in APPLIED)
    events = [(local_day(a["at"]), a) for a in activity]
    events = [(d, a) for d, a in events if d]
    todays = [a for d, a in events if d == now]
    applied_today = sum(1 for a in todays if a["new_status"] == "Applied")
    posted_today = [(j, r) for j, r in results if (j["posted"] or "")[:10] == now.isoformat()]
    stale_cut = now - timedelta(days=STALE_DAYS)
    stale = [t for t in tracked if t["status"] == "Applied" and (local_day(t["updated"]) or now) <= stale_cut]

    days = []
    for back in range(6, -1, -1):
        d = now - timedelta(days=back)
        days.append({"day": d, "label": d.strftime("%a"), "today": back == 0,
                     "posted": sum(1 for j, _ in results if (j["posted"] or "")[:10] == d.isoformat()),
                     "applied": sum(1 for x, a in events if x == d and a["new_status"] == "Applied")})
    top = max([1] + [max(x["posted"], x["applied"]) for x in days])
    for x in days:  # bar heights for the chart, in a 100 high box
        x["posted_h"], x["applied_h"] = round(100 * x["posted"] / top), round(100 * x["applied"] / top)

    feed = sorted(events, key=lambda e: e[1]["at"], reverse=True)[:8]
    gaps = gap_report(results, PENDING_MIN)  # the same numbers as the Gap page
    return {
        "date": now, "total_jobs": len(results),
        "new_today": len(posted_today), "new_matches_today": sum(1 for _, r in posted_today if (r["score"] or 0) >= PENDING_MIN),
        "pending": pending, "gap": gap, "unscored": unscored,
        "tracked": len(tracked), "status": status, "statuses_order": ["Saved", "Applied", "Interview", "Offer", "Rejected", "No Response", "Withdrawn"],
        "applied": applied, "applied_today": applied_today, "updates_today": len(todays),
        "interviews": status["Interview"], "offers": status["Offer"],
        "interview_rate": round(100 * (status["Interview"] + status["Offer"]) / applied) if applied else None,
        "stale": stale, "days": days,
        "feed": [{"when": day_name(d, now), "job": a, "text": describe(a)} for d, a in feed],
        "skills": [(s["name"], s["n"]) for s in gaps["skills"][:10]], "skills_from": gaps["total"],
    }


def describe(a):
    old, new = a["old_status"], a["new_status"]
    if not new:
        return "Removed from tracker"
    if not old:
        return f"Added as {new}"
    return f"{old} → {new}"
