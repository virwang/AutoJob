"""Keyword match score and gap analysis. No AI service, so it costs nothing."""
import re
from collections import Counter

from .skills import SKILLS, find_skills

MIN_SKILLS = 3  # below this the ad says too little to give an honest score
NICE = re.compile(r"(nice[ -]to[ -]have|preferred qualifications|bonus points|considered an asset|would be an asset)", re.I)
FLAGS = {
    "Citizenship or PR asked": r"(canadian citizen|permanent resident|permanent residency)",
    "Security clearance": r"(security clearance|reliability status|secret clearance)",
    "Professional licence": r"(p\.eng|registered nurse|\bcpa designation|licensed practical nurse)",
    "Driving needed": r"(driver'?s licen[cs]e|own vehicle|g2? licen[cs]e)",
    "Work permit / sponsorship wording": r"(no sponsorship|unable to sponsor|work permit|legally (entitled|eligible) to work)",
}


def job_skills(title, description):
    parts = NICE.split(description or "", maxsplit=1)
    required = find_skills(f"{title}\n{parts[0]}")
    nice = find_skills(parts[2]) - required if len(parts) > 2 else set()
    return required, nice


def analyse(job, user_skills):
    required, nice = job_skills(job["title"], job["description"])
    have = set(user_skills)
    total = len(required) + 0.5 * len(nice)
    score = None
    if len(required) + len(nice) >= MIN_SKILLS:
        score = round(100 * (len(required & have) + 0.5 * len(nice & have)) / total)
    text = (job["description"] or "").lower()
    return {
        "score": score,
        "matched": sorted((required | nice) & have),
        "missing_required": sorted(required - have),
        "missing_nice": sorted(nice - have),
        "flags": [label for label, pat in FLAGS.items() if re.search(pat, text)],
    }


def by_category(names):
    groups = {}
    for name in names:
        groups.setdefault(SKILLS[name][0], []).append(name)
    return groups


def gap_report(results, min_score):
    """Gaps across every job that scores min_score or more: the jobs, and what they most often ask for."""
    matches = sorted((x for x in results if x[1]["score"] is not None and x[1]["score"] >= min_score),
                     key=lambda x: (x[1]["score"], x[0]["posted"] or ""), reverse=True)
    required = Counter(s for _, r in matches for s in r["missing_required"])
    nice = Counter(s for _, r in matches for s in r["missing_nice"])
    total = required + nice
    skills = [{"name": s, "n": n, "required": required[s], "nice": nice[s], "pct": round(100 * n / len(matches))}
              for s, n in sorted(total.items(), key=lambda x: (-x[1], -required[x[0]], x[0]))]
    # a job counts once per category, however many skills of that category it is missing
    groups = Counter(c for _, r in matches for c in by_category(r["missing_required"] + r["missing_nice"]))
    categories = [{"name": c, "n": n, "pct": round(100 * n / len(matches))}
                  for c, n in sorted(groups.items(), key=lambda x: (-x[1], x[0]))]
    return {"jobs": matches, "total": len(matches), "skills": skills, "categories": categories,
            "no_gap": sum(1 for _, r in matches if not r["missing_required"] and not r["missing_nice"])}
