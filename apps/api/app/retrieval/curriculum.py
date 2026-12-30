"""Small, exact lookups over the filtered snapshot's semester tables."""
from dataclasses import dataclass
import re
from typing import NamedTuple

from .course_tables import PROGRAMMES
from .sections import ADMISSION_YEAR, _position, _words, branch_text

_CODE = re.compile(r"(?:\d\d)?[A-Z]{2,5}\d{4,6}")
_NUMBER = r"(?:\d{1,2}(?:st|nd|rd|th)?|first|second|third|fourth|fifth|sixth|seventh|eighth)"
_SEM = re.compile(rf"\b(?:({_NUMBER})\s*sem(?:ester)?|sem(?:ester)?\s*[-:]?\s*({_NUMBER}))\b", re.I)
_ORDINALS = "first second third fourth fifth sixth seventh eighth".split()
# Only take over single-purpose requests. Unknown words (including policy
# conditions or a second question) leave the ordinary retrieval path intact.
_FRAME = set("""which what when where in of the a an does do is are was will be i we my have study
    learn take taught offered listed scheduled fall falls belong belongs to under for on from as per
    please show give me tell list all subjects subject courses course classes papers names name code
    codes semester sem curriculum syllabus program programme branch btech""".split())


class Course(NamedTuple):
    slot: int
    code: str
    title: str


@dataclass(frozen=True)
class Semester:
    branch: str
    year: str
    number: int
    courses: tuple[Course, ...]
    chunks: tuple[str, ...]


@dataclass(frozen=True)
class Lookup:
    tables: tuple[Semester, ...]
    listing: bool
    clarification: str = ""

    @property
    def chunks(self):
        return [key for table in self.tables for key in table.chunks]


def _table(branch, year, number, rows):
    """Restore row order across split pages and overlapping chunks."""
    entries, chunks = {}, []
    last = 0
    for row in sorted(rows, key=_position):
        lines = row["embedding_text"].splitlines()[1:]
        if not lines or re.match(r"\s*(?:Summer\b|Semester wise\b)", lines[0], re.I):
            break
        added = False
        for line in lines:
            cells = [s.strip() for s in line.split("|") if s.strip()]
            if not cells or "|" not in line:
                continue
            if cells[0].isdigit() and len(cells) >= 4:
                idx = int(cells.pop(0))
                if cells[0] == str(idx):  # repeated columns in older merged cells
                    cells.pop(0)
                code = cells.pop(0) if all(_CODE.fullmatch(v) for v in cells[0].split()) else ""
                if cells[0] == code:
                    cells.pop(0)
                title = cells[0]
                if title.isdigit() or idx > last + 1:
                    return None
                if idx in entries:
                    if entries[idx].code == code and title in entries[idx].title:
                        continue
                    return None
                # Superimposed digits in a PDF can merge two identifiers.
                # Keep the title but never publish or match a malformed code.
                if re.search(r"\d{5}", code):
                    code = ""
                entries[idx] = Course(idx, code, title)
                last = idx
            elif len(cells) >= 2 and _CODE.fullmatch(cells[0]) and last:
                # Unnumbered alternatives share the preceding 'Any one' cell.
                entries[cells[0]] = Course(last, cells[0], cells[1])
            elif len(cells) == 1 and last and re.fullmatch(r"[A-Za-z ]+", cells[0]):
                _, code, name = entries[last]
                if cells[0] not in name:
                    entries[last] = Course(last, code, name + " " + cells[0])
            else:
                continue
            added = True
        if added:
            chunks.append(row["chunk_id"])
    if entries:
        return Semester(branch, year, number, tuple(entries.values()), tuple(chunks))


def semester_tables(rows, branches=(), years=()):
    groups = {}
    for row in rows:
        doc = row["metadata"]
        match = re.fullmatch(r"bt-([a-z-]+)-(20\d\d)", doc["document_id"])
        if not match or doc["document_type"] != "curriculum":
            continue
        if (branches and match[1] not in branches) or (years and match[2] not in years):
            continue
        heading = re.match(r"^Semester (\d+)\n", row["embedding_text"])
        if heading:
            groups.setdefault((*match.groups(), int(heading[1])), []).append(row)
    for key, parts in sorted(groups.items()):
        first = min(parts, key=_position)["embedding_text"].splitlines()
        if len(first) < 2 or not re.search(r"Course.*\bL\b.*\bT\b.*\bP\b.*\bC\b", first[1]):
            continue
        table = _table(*key, parts)
        if table:
            yield table


def _scope(text):
    text = re.sub(r"\bb[. -]*tech\s+me\b", "BTech ME", branch_text(text), flags=re.I)
    branches = set()
    for branch, pattern in PROGRAMMES.items():
        text, count = re.subn(pattern, " ", text, flags=0 if branch == "me" else re.I)
        if count:
            branches.add(branch)
    branches.update(s.lower() for s in re.findall(r"\b(?:SM|DE)\b", text, re.I))
    text = re.sub(r"\b(?:SM|DE)\b", " ", text, flags=re.I)
    years = set(re.findall(r"\b20\d\d\b", text))
    text = re.sub(r"\b20\d\d\b", " ", text)
    text = re.sub(r"\bb[. -]*tech\b", "btech", text, flags=re.I)
    return branches, years, set(_words(text).split())


def _matches(course, words, table):
    # A course title may itself contain a branch or semester label.
    for name in (_words(course.title), *course.code.lower().split()):
        if not name:
            continue
        start = words.lower().find(f" {name} ")
        if start >= 0:
            rest = words[:start] + words[start + len(name) + 1:]
            branches, years, terms = _scope(rest)
            if (terms <= _FRAME and terms.intersection({"semester", "sem"})
                    and (not branches or branches == {table.branch})
                    and (not years or years == {table.year})):
                return True
    return False


def curriculum_lookup(query, rows, top_k=7):
    """Route a list by numbered semester, or a reverse lookup by full title/code."""
    if not re.search(r"\bsem(?:ester)?\b", query, re.I) and not _SEM.search(query):
        return None
    query, admissions = ADMISSION_YEAR.subn(" ", query)
    if admissions > 1:
        return None  # Comparing cohorts is not a single table lookup.
    numbers = list(_SEM.finditer(query))
    listing = bool(numbers and re.search(r"\b(?:courses|subjects|classes|papers|syllabus)\b", query, re.I))
    tables = []
    if listing:
        branches, years, terms = _scope(_SEM.sub(" ", query))
        if len(numbers) != 1 or len(branches) > 1 or len(years) > 1 or not terms <= _FRAME:
            return None
        ordinal = (numbers[0][1] or numbers[0][2]).lower()
        number = _ORDINALS.index(ordinal) + 1 if ordinal in _ORDINALS else int(re.match(r"\d+", ordinal)[0])
        tables = [t for t in semester_tables(rows, branches, years) if t.number == number]
    else:
        words = " " + " ".join(re.findall(r"[A-Za-z0-9]+", branch_text(query))) + " "
        for table in semester_tables(rows):
            matches = tuple(course for course in table.courses if _matches(course, words, table))
            if matches:
                tables.append(Semester(table.branch, table.year, table.number, matches, table.chunks))
    if not tables:
        return None
    if admissions and not re.search(r"\b20\d\d\b", query):
        branches = {t.branch for t in tables}
        if len(branches) > 1:
            return Lookup((), listing, "Which B.Tech branch and curriculum year should I use? "
                          "I can't verify the curriculum from the admission batch alone.")
        editions = sorted({t.year for t in tables})
        branch = tables[0].branch.upper()
        prompt = (f"Do you mean the {editions[0]} B.Tech {branch} curriculum?" if len(editions) == 1 else
                  f"Which B.Tech {branch} curriculum should I use, {' or '.join(editions)}?")
        return Lookup((), listing, "I can't verify the curriculum from the admission batch alone. "
                      f"{prompt} "
                      "Edit your question and replace the batch with the curriculum year.")
    if listing and len({t.branch for t in tables}) > 1:
        return Lookup((), True, f"Which B.Tech branch and curriculum year should I use for Semester {number}?")
    if listing and len(tables) > 1:
        editions = " or ".join(t.year for t in tables)
        return Lookup((), True, f"Which B.Tech {tables[0].branch.upper()} curriculum should I use "
                                f"for Semester {number}, {editions}?")
    if not listing and (len({t.number for t in tables}) > 1 or
                        (len(tables) > 1 and sum(len(t.chunks) for t in tables) > top_k)):
        return Lookup((), False, "Which B.Tech branch and curriculum year should I check for this course?")
    return Lookup(tuple(tables), listing)
