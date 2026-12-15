"""Small facts shown on a job card, read from the ad text. Nothing here calls a service."""
import math
import re
from datetime import date

SALARY = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?k?(?:\s*(?:-|–|to)\s*\$?\s?\d[\d,]*(?:\.\d+)?k?)?"
                    r"(?:\s*(?:/|per)\s*(?:yr|year|hour|hr))?", re.I)
LEVELS = [("Intern", r"\b(intern|internship|co-?op)\b"),
          ("Junior", r"\b(junior|jr\.?|entry[ -]level|new grad(uate)?)\b"),
          ("Senior", r"\b(senior|sr\.?|lead|principal|staff|manager)\b")]
TYPES = [("Internship", r"\b(intern|internship|co-?op)\b"), ("Part-time", r"part[ -]time"),
         ("Contract", r"\bcontract\b"), ("Full-time", r"full[ -]time")]
CIRCUM = 2 * math.pi * 45  # donut radius 45 in a 100 x 100 box


def _first(options, text):
    return next((label for label, pat in options if re.search(pat, text, re.I)), "")


def card_facts(job):
    """Work mode, job type, level and pay, left blank when the ad does not say."""
    title, place, desc = job["title"] or "", job["location"] or "", job["description"] or ""
    mode = ("Remote" if re.search(r"remote", f"{place} {title}", re.I)
            else "Hybrid" if re.search(r"hybrid", desc, re.I)
            else "On-site" if re.search(r"on-?site|in[- ]office|in[- ]person", desc, re.I) else "")
    pay = SALARY.search(desc)
    return {"mode": mode, "type": _first(TYPES, f"{title} {desc}"), "level": _first(LEVELS, title),
            "pay": pay.group(0).strip() if pay else ""}


def age_label(posted, today):
    try:
        days = (today - date.fromisoformat(posted[:10])).days
    except (TypeError, ValueError):
        return ""
    return "Posted today" if days <= 0 else "Yesterday" if days == 1 else f"{days} days ago"


def initials(company):
    words = [w for w in re.findall(r"[A-Za-z0-9]+", company or "") if w.lower() not in ("fictional", "imaginary", "sample", "example", "demo", "test", "placeholder", "make", "believe")]
    words = words or re.findall(r"[A-Za-z0-9]+", company or "") or ["?"]
    return "".join(w[0] for w in words[:2]).upper()


def logo_class(company):
    return f"logo-{sum(map(ord, company or '?')) % 8}"


def tier(score):
    """(label, css class) for the dark match panel."""
    if score is None:
        return "NOT SCORED", "none"
    if score >= 80:
        return "STRONG MATCH", "strong"
    if score >= 60:
        return "GOOD MATCH", "good"
    if score >= 40:
        return "FAIR MATCH", "fair"
    return "LOW MATCH", "low"


def donut(score):
    """Length of the filled arc of the donut."""
    return round(CIRCUM * (score or 0) / 100, 1), round(CIRCUM, 1)
