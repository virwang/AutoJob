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


def trend(results, top=10):
    """Skills most often missing across a user's best matches."""
    best = sorted((r for r in results if r["score"] is not None), key=lambda r: -r["score"])[:30]
    count = Counter(s for r in best for s in r["missing_required"] + r["missing_nice"])
    return count.most_common(top), len(best)
