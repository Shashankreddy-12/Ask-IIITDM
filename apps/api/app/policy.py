"""Find contiguous policy clauses in the filtered snapshot, preserving their scope."""
import re

from .retrieval.course_tables import PROGRAMMES

# Each entry names the source family and the boundaries of a complete provision.
# Patterns run within a single chunk. Never stitch different notices together.
CLAUSES = {
    "grades": [
        ("faq-", r"What is the passing grade.*?E:-.*?\(To repeat the course\)"),
        ("btech-ordinance", r"Letter Grades.*?Pass \(E to S\).*?Semester\)"),
        ("dd-ordinance", r"Letter Grades.*?Pass \(E to S\).*?Semester\)"),
    ],
    "minor": [
        ("faq-", r"1\. \| Machine Learning \|.*?4\. \| Design \|.*?no history of backlog and disciplinary actions\..*?relevant\s+courses with no history of backlog and disciplinary actions\."),
    ],
    "honours": [
        ("faq-", r"What is Honors\?.*?end of 4 semesters.*?register for B\.Tech \(hons\)\."),
        ("faq-", r"Am I eligible to register for Hons\?\s*No, a student should not have any history of backlog.*?registration\."),
    ],
    "conduct": [
        ("academic-misconduct", r"The student shall be permitted to continue writing.*?final decision on the case\."),
        ("academic-misconduct", r"Possession of unauthorized.*?ADC shall recommend.*?Evidence strength.*?proof\)\."),
    ],
    "combined": [("faq-", r"My CGPA is [\d.]+ and above.*?both Honors and Minors\?.*?cannot register for Honors.*?\.")],
    "medical": [
        ("attendance-jan-", r"Students availing medical leave.*?recovery.*?approval\."),
        ("attendance-jan-", r"Medical leave should be applied.*?period\."),
        ("attendance-jul-", r"Students availing medical leave.*?recovery.*?approval\."),
    ],
    "duty": [("attendance-", r"WORKFLOW TO APPLY FOR ON-DUTY.*?prior approval.*?b\. Faculty Advisor")],
    "makeup": [
        ("btech-ordinance", r"R\.18\.1 Students.*?Examination only.*?absence\."),
        ("btech-ordinance", r"R\.18\.2\s+Official permission.*?missed quiz / exam\."),
    ],
    "registration": [
        ("registration-", r"Students with less than.*?parents.*?C10.*?course registration\."),
        ("faq-", r"Late\s+registration/enrolment.*?last date specified for registration\."),
    ],
    "progress": [
        ("faq-", r"A B\.Tech student should earn not less.*?second semester\..*?continue the studies\."),
        ("btech-ordinance", r"R\.8\.1\s+A student should earn not less.*?second semester\..*?continue.*?\."),
    ],
    "nptel": [
        ("faq-", r"cap on the number of credits.*?under NPTEL.*?credits for\s+B\.Tech/DD\."),
        ("faq-", r"During the registration of courses, HOD.*?NPTEL.*?registration portal.*?Faculty Advisor\."),
    ],
    "lectures": [("bt-", r"\d+ Expert lectures to be attended from Sem \d+ to Sem \d+")],
    "project": [("bt-", r"\d+ Credits for the BTP can be earned.*?Industry Internship.*?semester\.")],
}


def policy_topic(query):
    q = query.casefold().replace("‑", "-")
    if re.search(r"\b(?:e grade|grade e)\b", q) and re.search(r"\b(?:pass|fail|meaning|mean)\b", q):
        return "grades"
    if re.search(r"\bminors?\b", q) and re.search(r"\bhon(?:ou?rs|s)\b", q):
        return "combined"
    if re.search(r"\bminor\b", q) and re.search(r"machine learning|\bml\b|internet of things|\biot\b|vlsi|design", q) and re.search(r"sign up|enrol|eligible|join|register|offered|can i (?:do|take)", q):
        return "minor"
    if re.search(r"\bhon(?:ou?rs|s)\b", q) and re.search(r"backlog|fail|supplementary", q):
        return "honours"
    if re.search(r"\b(?:phone|mobile|unauthori[sz]ed|cheat sheet)\b", q) and "exam" in q:
        return "conduct"
    if "medical leave" in q and re.search(r"day|deadline|recover", q) and not re.search("quiz|make.up", q):
        return "medical"
    if re.search(r"\bon[ -]duty\b", q) and not re.search(r"attendance|festival", q):
        return "duty"
    if re.search(r"make[ -]?up", q) and "quiz" in q and "end" in q and re.search(r"b\.?\s*tech", q):
        return "makeup"
    if "registration" in q and "cgpa" in q and re.search(r"fine|late", q):
        return "registration"
    if "credits" in q and re.search(r"two sem|second sem|sem(?:ester)? 2", q) and re.search(r"b\.?\s*tech", q):
        return "progress"
    if "nptel" in q and "credit" in q and "courses" in q and not re.search(r"grade|cgpa|marks|exam|professional", q):
        return "nptel"
    if "expert lecture" in q:
        return "lectures"
    if re.search(r"\b(?:btp|b\.?\s*tech\.? project)\b", q) and re.search(r"intern|route|option|credit", q):
        return "project"


def policy_clauses(query, candidates):
    """Yield at most one contiguous excerpt per rule, preferring hybrid order."""
    topic = policy_topic(query)
    if not topic:
        return
    if topic in {"medical", "duty", "registration"}:
        term = re.search(r"\b(jan|jul)[a-z]*\s*[-‑–]\s*(?:may|nov)[a-z]*\s*(20\d\d)", query, re.I)
        if term:
            candidates = [(k, d, t) for k, d, t in candidates
                          if d.startswith("faq-") or (term[1].lower() in d and d.endswith(term[2]))]
    if topic in {"duty", "registration", "honours", "minor", "combined", "progress", "grades"}:
        years = set(re.findall(r"\b20\d\d\b", query))
        candidates = [(k, d, t) for k, d, t in candidates
                      if not years or not re.search(r"20\d\d$", d) or d[-4:] in years]
        if topic in {"grades", "progress"} and years and "2025" not in years:
            return
    if re.search(r"\bFAQ\b", query, re.I) and not re.search(r"ordinance|compare|conflict", query, re.I):
        candidates = [(k, d, t) for k, d, t in candidates if d.startswith("faq-")]
    if topic in {"lectures", "project"}:
        programmes = [p for p, pattern in PROGRAMMES.items() if re.search(pattern, query, re.I if p != "me" else 0)]
        years = re.findall(r"\b20\d\d\b", query)
        if len(programmes) != 1 or len(years) != 1:
            return
        target = f"bt-{programmes[0]}-{years[0]}"
        candidates = [(k, d, t) for k, d, t in candidates if d == target]
    rules = CLAUSES[topic]
    if topic in {"lectures", "project"} and re.search(r"\b(?:total|graduat\w*|degree)\b", query, re.I):
        rules = [*rules, ("bt-", r"(?m)^Total \| [\d.| ]+$")]
    for prefix, pattern in rules:
        for key, doc, text in candidates:
            if doc.startswith(prefix) and (match := re.search(pattern, text, re.I | re.S)):
                yield key, match[0]
                break

