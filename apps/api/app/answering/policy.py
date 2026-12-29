"""Read structured eligibility conditions and compare incompatible policy scopes."""
import re

from ..policy import policy_clauses, policy_topic
from .coverage import Decision
from .evidence import curriculum_totals


def _minor(query, text):
    q = re.sub(r"\bml\b", "machine learning", query.lower())
    q = re.sub(r"\biot\b", "internet of things", q)
    rows = re.findall(r"(?m)^\d+\. \| ([^|]+) \| (\w+) \| ([\w, ]+) \| \d+\s*$", text)
    matches = []
    # Match longer names first so "VLSI System Design" does not also
    # select the separate Design minor. Accept a leading acronym on its own.
    for name, owner, departments in sorted(rows, key=lambda row: -len(row[0])):
        aliases = [name]
        if name.split()[0].isupper():
            aliases.append(name.split()[0])
        pattern = r"\b(?:" + "|".join(re.escape(a.lower()) for a in aliases) + r")\b"
        if re.search(pattern, q):
            matches.append((name, owner, departments))
            q = re.sub(pattern, "", q)
    if len(matches) != 1:
        return None
    name, owner, departments = matches[0]
    group = "SIDI" if owner == "SIDI" else "Engg Depts"
    rule = re.search(rf"Minor offered by {group}: (Enrollment .*?disciplinary actions\.)",
                     " ".join(text.split()))
    if not rule:
        return None
    criteria = rule[1].replace("greater than equal to", "of at least")
    return f"{owner} offers the {name} minor for students in {departments}. {criteria}"


def policy_lookup(query, admitted, selected):
    topic = policy_topic(query)
    if topic not in {"minor", "grades", "honours", "progress", "medical", "lectures"}:
        return None
    totals = curriculum_totals(query, admitted, selected) if topic == "lectures" else {}
    if topic == "lectures" and len(totals) != 1:
        return None
    lines, quotes = [], {}
    candidates = [(sid, item.document.document_id, item.embedding_text) for sid, item in admitted.items()]
    for sid, excerpt in policy_clauses(query, candidates):
        if not any(key.split(":")[0] == sid and value == excerpt for key, value in selected.items()):
            continue
        doc = admitted[sid].document
        text = " ".join(excerpt.split())
        fact = None
        if topic == "lectures":
            ref, value = next(iter(totals.items()))
            if selected[ref] == excerpt:
                fact = f"The curriculum totals {value} credits."
            elif lecture := re.fullmatch(r"(\d+) Expert lectures to be attended from Sem (\d+) to Sem (\d+)", text, re.I):
                fact = f"Attend {lecture[1]} expert lectures from semester {lecture[2]} through semester {lecture[3]}."
        elif topic == "minor":
            fact = _minor(query, excerpt)
        elif topic == "grades":
            if "E:- Failure due to insufficient attendance in course (To repeat the course)" in text:
                fact = "E means failure for insufficient attendance and requires repeating the course."
            elif (points := re.search(r"\bE \| (\d+) \|", text)) and "Pass (E to S)" in text:
                fact = f"E is a passing grade worth {points[1]} grade points."
        elif topic == "honours":
            threshold = re.search(r"CGPA of ([\d.]+) and above at the end of (\d+) semesters", text)
            if threshold:
                fact = f"The CGPA threshold after {threshold[2]} semesters is {threshold[1]}."
            elif "should not have any history of backlog at the time of registration" in text:
                fact = "Any history of backlog rules out Honours registration, even if the course was later cleared."
        elif topic == "progress":
            minimum = re.search(r"not less than (\d+) credits in the first semester,? and (\d+) credits at the end of the second semester", text)
            if minimum:
                fact = f"The minimum is {minimum[1]} credits in semester one and {minimum[2]} by the end of semester two."
                balance = re.search(r"\b(\d+(?:\.\d+)?) (?:earned )?credits (?:after|by the end of) "
                                    r"(?:two semesters|(?:the )?second semester|semester 2)\b", query, re.I)
                if balance and not re.search(r"\b(?:under|over|than|about|least|most|below|above)\s+$",
                                            query[:balance.start()], re.I):
                    comparison = "meets" if float(balance[1]) >= int(minimum[2]) else "falls short of"
                    fact += f" Your stated total {comparison} this second-semester minimum."
        elif topic == "medical":
            clock = re.search(r"within (\w+) days from (the date of recovery|the last day of the leave period)", text, re.I)
            if clock:
                fact = f"The {'E6 notice' if 'E6' in text else 'application workflow'} counts {clock[1].lower()} days from {clock[2]}."
        if not fact:
            continue
        label = doc.title
        if doc.document_type == "faq" and doc.curriculum_year:
            label = f"{doc.programme} FAQ ({doc.curriculum_year})"
        if doc.document_type == "ordinance":
            label = "Historical " + label
        lines.append(f"{label}: {fact} [{sid}]")
        quotes.setdefault(sid, []).append(excerpt)
    if not lines or (topic in {"honours", "lectures"} and len(lines) != 2):
        return None
    if topic == "minor":
        lines.append("Which department are you in, and do you meet the listed academic and disciplinary conditions?")
    if topic == "grades" and len(quotes) > 1:
        lines.append("Which programme and admission year apply to you?")
    if topic in {"grades", "progress"}:
        lines.append("Confirm the rule for your admission batch with Academic Affairs before relying on it.")
    if topic == "medical":
        lines.append("If your leave and recovery dates differ, confirm the deadline with the Office of Examinations.")
    return Decision("answered", "\n\n".join(lines), tuple(quotes)), quotes


def policy_fallback(query, admitted):
    """Show only bounded verified clauses when synthesis of a policy fails."""
    topic = policy_topic(query)
    if topic not in {"project", "registration", "nptel", "duty", "lectures", "makeup"}:
        return None
    candidates = [(sid, item.document.document_id, item.embedding_text) for sid, item in admitted.items()]
    lines, quotes = [], {}
    for sid, quote in policy_clauses(query, candidates):
        doc = admitted[sid].document
        if doc.document_type == "ordinance" and topic != "makeup":
            continue
        label = "Historical excerpt from " if doc.document_type == "ordinance" else ""
        lines.append(f'{label}{doc.title} [{sid}]\n“{" ".join(quote.split())}”')
        quotes.setdefault(sid, []).append(quote)
    if not quotes:
        return None
    if topic == "makeup":
        if len(lines) != 2:
            return None
        lines.append("I can't determine your individual outcome. Check the documentation requirement with the Examination Cell.")
        return "answered", "answer", "\n\n".join(lines), list(quotes), quotes
    lines.append({
        "nptel": "I couldn't verify a semester-specific list of available courses.",
        "registration": "I couldn't verify the amount of the late fine.",
        "project": "I couldn't verify a list of participating companies.",
    }.get(topic, "I can verify only the information quoted above."))
    return "answered", "answer", "\n\n".join(lines), list(quotes), quotes
