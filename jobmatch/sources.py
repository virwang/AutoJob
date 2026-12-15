"""Job sources: Adzuna (all fields) and public employer boards (full job text)."""
import html
import os
import re
from datetime import datetime, timedelta, timezone

import requests

DEFAULT_QUERIES = ["software developer", "data analyst", "administrative assistant", "customer service",
                   "accounting clerk", "marketing coordinator", "warehouse", "retail"]


def clean(text):
    text = html.unescape(text or "")
    text = re.sub(r"</(p|li|div|h\d)>|<br\s*/?>", "\n", text, flags=re.I)
    return re.sub(r"\n\s*\n+", "\n", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()[:30_000]


def _get(url, **params):
    r = requests.get(url, params=params, timeout=20)
    r.raise_for_status()
    return r.json()


def adzuna(query, days):
    data = _get("https://api.adzuna.com/v1/api/jobs/ca/search/1",
                app_id=os.environ["ADZUNA_APP_ID"], app_key=os.environ["ADZUNA_APP_KEY"],
                what=query, max_days_old=days, results_per_page=50, sort_by="date")
    for j in data.get("results", []):
        yield dict(uid=f"adzuna:{j['id']}", source="adzuna", title=clean(j.get("title")),
                   company=(j.get("company") or {}).get("display_name", ""),
                   location=(j.get("location") or {}).get("display_name", ""),
                   description=clean(j.get("description")), url=j.get("redirect_url", ""),
                   posted=(j.get("created") or "")[:10], partial=1)


def greenhouse(board):
    data = _get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", content="true")
    for j in data.get("jobs", []):
        yield dict(uid=f"greenhouse:{board}:{j['id']}", source="greenhouse", title=j.get("title", ""),
                   company=j.get("company_name") or board.title(),
                   location=(j.get("location") or {}).get("name", ""),
                   description=clean(j.get("content")), url=j.get("absolute_url", ""),
                   posted=(j.get("first_published") or j.get("updated_at") or "")[:10], partial=0)


def lever(board):
    for j in _get(f"https://api.lever.co/v0/postings/{board}", mode="json"):
        extra = " ".join(f"{x.get('text', '')}\n{x.get('content', '')}" for x in j.get("lists", []))
        posted = datetime.fromtimestamp(j.get("createdAt", 0) / 1000, timezone.utc).date().isoformat()
        yield dict(uid=f"lever:{board}:{j['id']}", source="lever", title=j.get("text", ""),
                   company=board.title(), location=(j.get("categories") or {}).get("location", ""),
                   description=clean(f"{j.get('descriptionPlain', '')}\n{extra}\n{j.get('additionalPlain', '')}"),
                   url=j.get("hostedUrl", ""), posted=posted, partial=0)


# Canada only. Province codes are case-sensitive, so the word "on" does not count.
PROVINCE_CODE = re.compile(r",\s*(ON|BC|AB|QC|MB|NS|NB|SK|PE|YT|NU)\b")
FOREIGN = re.compile(
    r",\s*(AL|AK|AZ|AR|CO|CT|DE|FL|GA|HI|IA|ID|IL|IN|KS|KY|LA|MA|MD|ME|MI|MN|MO|MS|MT|NC|ND|NE|NH|NJ|NM|NV|NY|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VA|VT|WA|WI|WV|WY|DC|UK|US)\b"
    r"|(?i:united states|\busa\b|u\.s\.|united kingdom|england|belgium|australia|germany|france|india|ireland|netherlands"
    r"|california|washington|new york|texas|ontario, ca\b)")
PLACE = re.compile(
    r"\b(ontario|quebec|québec|british columbia|alberta|manitoba|saskatchewan|nova scotia|new brunswick|newfoundland"
    r"|prince edward island|yukon|nunavut|toronto|vancouver|montr[eé]al|ottawa|calgary|edmonton|winnipeg|mississauga"
    r"|brampton|markham|waterloo|kitchener|halifax|saskatoon)\b", re.I)


def in_canada(location):
    """True if any one of the listed places is in Canada."""
    for part in re.split(r"[;|/]|\bor\b", location or ""):
        if re.search(r"\bcanada\b", part, re.I) or PROVINCE_CODE.search(part):
            return True
        if PLACE.search(part) and not FOREIGN.search(part):
            return True
    return False


def fetch_all(queries, days):
    """Return (jobs, errors). One failing source never stops the others."""
    jobs, errors = [], []
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    tasks = []
    if os.environ.get("ADZUNA_APP_ID"):
        tasks += [("adzuna " + q, lambda q=q: adzuna(q, days)) for q in queries]
    for env, fn in (("GREENHOUSE_BOARDS", greenhouse), ("LEVER_BOARDS", lever)):
        for board in filter(None, (b.strip() for b in os.environ.get(env, "").split(","))):
            tasks.append((f"{fn.__name__} {board}", lambda b=board, f=fn: (
                j for j in f(b) if in_canada(j["location"]))))
    for label, task in tasks:
        try:
            jobs += [j for j in task() if j["posted"] >= cutoff and j["url"].startswith(("https://", "http://"))]
        except Exception as e:  # never log the URL: it holds the API key
            errors.append(f"{label}: {type(e).__name__}")
    return jobs, errors
