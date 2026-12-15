"""Turn resume text into dated timeline entries. Rules only, no AI service."""
import re

from .skills import SKILLS, find_skills

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_MONTH = r"(?:jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)(?:uary|ruary|ch|il|ust|ember|ober)?\.?"
_DATE = rf"(?:{_MONTH},?\s*(?:19|20)\d\d|(?:19|20)\d\d\s*年(?:\s*\d{{1,2}}\s*月)?|(?:19|20)\d\d[./-](?:1[0-2]|0?[1-9])(?!\d)|(?:1[0-2]|0?[1-9])/(?:19|20)\d\d|(?:19|20)\d\d)"
_NOW = r"(?:present|current|now|至今|現在)"
RANGE = re.compile(rf"(?<![\w/])(?:expected\s+)?({_DATE})(?:\s*(?:–|—|-|~|～|to\b|至)\s*({_DATE}|{_NOW}))?(?![\d/])", re.I)

HEADINGS = {
    "experience": "Work", "work experience": "Work", "professional experience": "Work", "employment": "Work",
    "employment history": "Work", "工作經歷": "Work", "經歷": "Work",
    "education": "Education", "學歷": "Education",
    "projects": "Project", "community projects": "Project", "selected projects": "Project",
    "key projects": "Project", "technical projects": "Project", "academic projects": "Project", "personal projects": "Project", "專案": "Project",
    "certifications": "Certificate", "certificates": "Certificate", "licenses & certifications": "Certificate", "證照": "Certificate",
    "volunteer": "Volunteer", "volunteer experience": "Volunteer", "volunteering": "Volunteer",
    "activities": "Activity", "awards": "Award", "honors": "Award",
    "summary": None, "profile": None, "objective": None, "skills": None, "technical skills": None,
    "languages": None, "interests": None, "references": None, "contact": None, "摘要": None, "技能": None,
}
BULLET = re.compile(r"^\s*(?:[•●▪‣◦·*]|-\s|–\s|\d{1,2}\.\s)\s*")
CONTACT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\+?\d[\d ().-]{7,}\d|(?:linkedin|github)\.com/\S+", re.I)


def _date(text):
    """'Sep 2025' -> '2025-09', '2019' -> '2019', 'Present' -> 'present'."""
    t = (text or "").strip().lower()
    if not t:
        return ""
    if re.fullmatch(_NOW, t):
        return "present"
    year = re.search(r"(?:19|20)\d\d", t).group()
    rest = t.replace(year, " ", 1)
    number = re.search(r"\d{1,2}", rest)
    month = next((i for i, m in enumerate(MONTHS, 1) if m in rest), int(number.group()) if number else 0)
    return f"{year}-{month:02d}" if 1 <= month <= 12 else year


def _find_range(line):
    """A date range that starts or ends a short line, so years inside sentences are ignored."""
    if len(line) > 130 or BULLET.match(line):
        return None
    for m in RANGE.finditer(line):
        if not m.group(2) and line.endswith((".", "。")):
            continue  # a sentence that happens to end with a year
        before, after = line[:m.start()].strip(" |,(（"), line[m.end():].strip(" |,)）.")
        if not before or not after:
            return m
    return None


def _clean(text, limit):
    t = re.sub(r"[(（]\s*[)）]", "", CONTACT.sub("", text or ""))
    t = re.sub(r"\s{2,}", " ", t).strip(" |,;:–—-\t")
    if t.count("(") + t.count("（") != t.count(")") + t.count("）"):
        t = t.strip("()（） ")  # a bracket left over from a removed date
    return t[:limit]


def parse(text):
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    has_headings = any(l.rstrip(":：").lower() in HEADINGS for l in lines)
    kind = None if has_headings else "Work"
    entries, loose, i = [], [], 0  # loose = [is_bullet, text] lines before the first entry of a section
    current = None
    while i < len(lines):
        line = lines[i]
        key = line.rstrip(":：").lower()
        if key in HEADINGS:
            kind, current, loose = HEADINGS[key], None, []
            i += 1
            continue
        if kind is None:
            i += 1
            continue
        body = current["body"] if current else loose
        match = _find_range(line)
        if match:
            rest = _clean(line[:match.start()] + " " + line[match.end():], 120)
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            org_next = bool(nxt) and not BULLET.match(nxt) and len(nxt) <= 100 and not _find_range(nxt) \
                and nxt.rstrip(":：").lower() not in HEADINGS
            above = []
            if not rest or not org_next:  # title may sit on the line(s) above the date
                while body and not body[-1][0] and len(body[-1][1]) <= 100 and len(above) < (1 if rest else 2):
                    above.insert(0, body.pop()[1])
            if above:
                title, org = above[0], rest or " ".join(above[1:])
                if not org and org_next:
                    org, i = nxt, i + 1
            else:
                title, org = rest, ""
                if org_next:
                    org, i = nxt, i + 1
            start, end = _date(match.group(1)), _date(match.group(2))
            current = {"kind": kind, "title": _clean(title or org, 120), "org": _clean(org if title else "", 160),
                       "start": start, "end": end, "body": []}
            entries.append(current)
        elif BULLET.match(line):
            body.append([True, BULLET.sub("", line)])
        elif body and body[-1][0] and (line[0].islower() or not body[-1][1].rstrip().endswith((".", "!", "?", "。"))):
            body[-1][1] += ("" if body[-1][1].endswith("-") else " ") + line  # wrapped bullet
        else:
            body.append([False, line])
        i += 1
    for e in entries:
        e["details"] = "\n".join(_clean(t, 600) for _, t in e.pop("body"))[:3000]
    return [e for e in entries if e["title"]][:40]


ABOUT = {"summary", "profile", "objective", "about"}
SPOKEN = re.compile(r"english|french|mandarin|chinese|cantonese|japanese|spanish|korean|german|hindi|punjabi|arabic|中文|英文|日文", re.I)


def parse_personal(text):
    """Name, headline, place, phone, about and spoken languages. Missing parts stay empty."""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    keys = [l.rstrip(":：").lower() for l in lines]
    first = next((i for i, k in enumerate(keys) if k in HEADINGS or k in ABOUT), len(lines))
    top = lines[:min(first, 6)]
    out = dict.fromkeys(("name", "headline", "home", "phone", "about", "languages"), "")
    if top and len(top[0]) <= 60 and not re.search(r"[@\d|]", top[0]):
        out["name"] = top.pop(0)
        if top and len(top[0]) <= 120 and not CONTACT.search(top[0]) and "|" not in top[0]:
            out["headline"] = top.pop(0)
    for line in top:
        phone = re.search(r"\+?\(?\d[\d ().-]{7,}\d", line)
        out["phone"] = out["phone"] or (phone.group() if phone else "")
        rest = re.sub(r"(?i)\b(linkedin|github|portfolio)\b", "|", CONTACT.sub("|", line))
        out["home"] = out["home"] or next(
            (p.strip(" ,()-") for p in re.split(r"[|•·]|\s{2,}", rest) if re.search(r"[^\W\d_]{2}", p)), "")
    section, about, spoken = None, [], []
    for line, key in zip(lines, keys):
        if key in HEADINGS or key in ABOUT:
            section = key
        elif section in ABOUT:
            about.append(line)
        elif section == "languages":
            spoken.append(BULLET.sub("", line))
        elif key.startswith("languages:") and SPOKEN.search(line):
            spoken.append(line.split(":", 1)[1].strip())
    out["about"] = _clean(" ".join(about), 2600)
    out["languages"] = ", ".join(spoken)[:300]
    return out


def valid_date(value, allow_present=False):
    v = (value or "").strip().lower()
    if allow_present and v == "present":
        return v
    return v if re.fullmatch(r"(19|20)\d\d(-(0[1-9]|1[0-2]))?", v) else ""


def label(date):
    if date == "present":
        return "Present"
    if "-" in date:
        year, month = date.split("-")
        return f"{MONTHS[int(month) - 1].title()} {year}"
    return date


def duration(start, end, today):
    end = today.strftime("%Y-%m") if end == "present" else end
    if "-" not in start or "-" not in (end or ""):
        return ""
    (y1, m1), (y2, m2) = (map(int, d.split("-")) for d in (start, end))
    total = (y2 - y1) * 12 + m2 - m1 + 1
    if total < 1:
        return ""
    years, months = divmod(total, 12)
    return " ".join(p for p in (f"{years} yr{'s' * (years > 1)}" if years else "",
                                f"{months} mo{'s' * (months > 1)}" if months else "") if p)


def build_view(rows, today):
    """Newest first, with skills found in each entry."""
    items = []
    for r in sorted(rows, key=lambda r: ("9999" if r["end"] == "present" else r["end"] or r["start"], r["start"]),
                    reverse=True):
        dates = " – ".join(label(d) for d in (r["start"], r["end"]) if d)
        items.append(dict(r, dates=dates, length=duration(r["start"], r["end"], today),
                          skills=sorted(find_skills(f"{r['title']}\n{r['org']}\n{r['details']}"))))
    return items


def skill_summary(skills, items):
    """[(category, [(skill, first year used)])] for the user's skill list."""
    first = {}
    for item in items:
        for s in item["skills"]:
            if item["start"]:
                first[s] = min(first.get(s, "9999"), item["start"][:4])
    groups = {}
    for s in skills:
        groups.setdefault(SKILLS[s][0] if s in SKILLS else "Other", []).append((s, first.get(s, "")))
    return list(groups.items())
