"""Synthetic regression tests for page provenance and both chunking strategies."""
import hashlib
import json

import pymupdf
import pytest
from pydantic import ValidationError

from scripts.documents import ROOT, load_manifest
from scripts.preprocess_documents import verify_source
from scripts.preprocessing import native
from scripts.preprocessing.chunking import fixed_chunks, structured_chunks
from scripts.preprocessing.cleaning import clean_document, normalize
from scripts.preprocessing.models import CleanedPage, Config, ExtractedPage, Segment
from scripts.preprocessing.tables import calendar_rows, table_segments
from scripts.preprocessing.tokenization import count, offsets

DOC = load_manifest()[0]
HASH = "a"*64
BOX = (10, 30, 180, 50)


def page(n, text, status="ready", **kwargs):
    return CleanedPage(document_id=DOC.document_id, sha256=HASH, page=n, status=status,
                       segments=[Segment(text=text, bbox=BOX, **kwargs)], warnings=[])


def test_native_pdf_physical_number():
    with pymupdf.open() as pdf:
        pdf.new_page()
        p = pdf.new_page()
        p.insert_text((30, 60), "R.1.1 MA1000 must not exceed 75% on 05/08/2026.")
        record = native.extract_page(p, DOC, HASH, {}, {}, 300, "test", lambda: [], {})
    assert record.page == 2 and record.status == "ready"
    assert record.segments[0].text == record.native_text.strip()
    assert record.segments[0].bbox[0] == 30


def test_mock_ocr_cannot_publish_unreviewed_text(monkeypatch):
    def fake(*args, **kwargs):
        return Segment(text="suspect 73%", bbox=BOX, method="tesseract", ready=False), {"word_count":2}
    monkeypatch.setattr(native, "recognize", fake)
    with pymupdf.open() as pdf:
        p = pdf.new_page()
        r = native.extract_page(p,DOC,HASH,{"ocr_candidate":True},{},300,"test",lambda:[],{})
        assert r.status == "review" and r.ocr
        clean = clean_document([r])
        assert not list(fixed_chunks(DOC,HASH,clean,Config()))
        assert not list(structured_chunks(DOC,HASH,clean,Config(),[]))


def test_confirmed_photo_and_blank_are_accounted_for(monkeypatch):
    monkeypatch.setattr(native, "recognize", lambda *a: pytest.fail("Unexpected OCR"))
    with pymupdf.open() as pdf:
        p = pdf.new_page()
        for diag,note,expected in [({},{"photograph_pages":[1]},"photo"),({"blank_candidate":True},{},"blank")]:
            assert native.extract_page(p,DOC,HASH,diag,note,300,"test",lambda:[],{}).status == expected


def test_ocr_release_requires_both_hashes(monkeypatch):
    text = "Must not exceed 85%. Unreviewed remainder."
    def fake(*args, **kwargs):
        return Segment(text=text, bbox=BOX, method="tesseract", ready=False), {"word_count": 7}

    monkeypatch.setattr(native, "recognize", fake)
    approval = {"sha256": HASH, "ocr_sha256": hashlib.sha256(text.encode()).hexdigest(),
                "start": 0, "end": len("Must not exceed 85%.")}
    with pymupdf.open() as pdf:
        p = pdf.new_page()
        for digest in (HASH, "b"*64):
            r = native.extract_page(p, DOC, digest, {"ocr_candidate": True}, {}, 300, "test",
                                    lambda: [], {f"{DOC.document_id}/1": approval})
            if digest == HASH:
                assert r.status == "ready" and r.segments[0].text == "Must not exceed 85%."
            else:
                assert r.status == "review" and not r.segments[0].ready


def test_margin_frequency_and_meaning():
    text = "R.1.2  MA1000 must not drop below 75% on 05/08/2026. x ≤ y"
    pages = [ExtractedPage(document=DOC, sha256=HASH, page=i, height=800, native_text=text,
              segments=[Segment(text="Institute",bbox=(0,2,90,10)),
                        Segment(text=text,bbox=BOX),Segment(text=f"Page {i}",bbox=(0,760,20,780)),
                        Segment(text="Institute",bbox=(10,300,100,318))]) for i in (1,2,3)]
    # Put the substantive repeated regulation in the page body.
    for p in pages:
        p.segments[1].bbox = (20,150,400,200)
    cleaned = clean_document(pages)
    assert [s.text for s in cleaned[0].segments] == [text.replace("  "," "), "Institute"]
    assert normalize("pre-\nrequisite\n\nnega\u00ad\ntion") == "pre-\nrequisite\n\nnegation"


def test_table_rows_and_headers():
    segments=table_segments([["Semester 1",None,None],["Course Code","Course Name","C"],
                             ["MA1000","Calculus","4"],["PH1000","Physics","3"]],BOX,"pymupdf_table")
    assert len(segments)==1
    assert segments[0].text.splitlines()==["MA1000 | Calculus | 4","PH1000 | Physics | 3"]
    assert segments[0].header=="Course Code | Course Name | C" and segments[0].section=="Semester 1"


def test_calendar_rejects_unrecognized_layout():
    with pytest.raises(ValueError,match="calendar"):
        calendar_rows([["Year","Month"],["2026","Feb"]],BOX,[])


def test_calendar_keeps_date_inside_month_columns():
    rows = [
        ["", *[x for m in ("Jan", "Feb", "Mar", "Apr", "May", "Jun")
               for x in (m + "-26", None, None)]],
        ["", *(["Date", "", "Days"] * 6)],
        ["Thu", "1", "Registration", "", "5", "Class", "", *(["", "", ""] * 4)],
    ]
    warnings = []
    events = calendar_rows(rows, BOX, warnings)
    assert [s.text for s in events] == ["2026-01-01 | Thu | Registration", "2026-02-05 | Thu | Class"]
    assert not warnings


def test_bge_special_tokens_and_no_truncation():
    assert count("hello world")==4 and offsets("Hello, world!")[1]==(5,6)
    assert count(" credit"*600)==602


@pytest.mark.parametrize("size,overlap",[(0,0),(513,1),(50,50),(10,20),(8,-1)])
def test_invalid_config(size,overlap):
    with pytest.raises(ValidationError):
        Config(size=size,overlap=overlap)


def test_fixed_windows_preserve_overlap_and_tail():
    text=" ".join(["credit"]*23)
    cfg=Config(size=12,overlap=3)
    chunks=list(fixed_chunks(DOC,HASH,[page(1,text)],cfg))
    assert [c.token_count for c in chunks]==[12,12,11]
    assert chunks[-1].sources[-1].end==len(text)
    for a,b in zip(chunks,chunks[1:]):
        assert count(text[b.sources[0].start:a.sources[-1].end])-2==3
    for c in chunks:
        s=c.sources[0]
        assert text[s.start:s.end]==c.embedding_text


@pytest.mark.parametrize("strategy",["fixed","structured"])
def test_short_long_determinism_and_provenance(strategy):
    content=[page(1,"Admission rule."),page(2,"A student must not withdraw. "*180)]
    cfg=Config(size=45,overlap=4)
    def run():
        return list(fixed_chunks(DOC,HASH,content,cfg) if strategy=="fixed" else
                    structured_chunks(DOC,HASH,content,cfg,[]))
    chunks=run()
    assert chunks==run() and len(chunks)>1
    assert len({c.chunk_id for c in chunks})==len(chunks)
    assert all(c.embedding_text.strip() and c.token_count==count(c.embedding_text)<=45 for c in chunks)
    for c in chunks:
        assert sorted({s.page for s in c.sources})==c.pages
        assert all(content[s.page-1].segments[s.segment].text[s.start:s.end] in c.embedding_text for s in c.sources)
    if strategy=="fixed":
        assert chunks[0].pages==[1,2]


def test_structure_keeps_clauses_and_context():
    chunks=list(structured_chunks(DOC,HASH,[page(17,"O.2 Admission rule."),
                         page(18,"O.3 Duration is 8 semesters.")],Config(),[]))
    assert [c.section_path for c in chunks]==[["O.2"],["O.3"]]
    assert chunks[-1].pages==[18]


def test_complete_table_rows_repeated_header():
    rows=[" | ".join([f"CS{i}","course name","4"]) for i in range(20)]
    p=page(1,"\n".join(rows),kind="table",header="Code | Name | C",section="Semester 1")
    chunks=list(structured_chunks(DOC,HASH,[p],Config(size=45,overlap=0),[]))
    assert len(chunks)>1
    assert all(c.embedding_text.startswith("Semester 1\nCode | Name | C") for c in chunks)
    assert [p.segments[0].text[s.start:s.end] for c in chunks for s in c.sources]==rows


def test_quarantine_breaks_windows():
    pages=[page(1,"ready"),page(2,"unreliable",status="review"),page(3,""),page(4,"ready again")]
    for chunks in [fixed_chunks(DOC,HASH,pages,Config()),structured_chunks(DOC,HASH,pages,Config(),[])]:
        assert [c.pages for c in chunks]==[[1],[4]]


def test_source_integrity(tmp_path):
    p=tmp_path/"source.pdf"
    with pytest.raises(ValueError,match="Missing"):
        verify_source(p,HASH)
    p.write_bytes(b"source")
    verify_source(p,hashlib.sha256(b"source").hexdigest())
    with pytest.raises(ValueError,match="changed"):
        verify_source(p,HASH)


def test_visual_cells_require_pdf_hash_and_keep_columns(monkeypatch):
    def mock_ocr(*args):
        return Segment(text="unreviewed merged stream", bbox=BOX, ready=False,
                       method="tesseract"), {"word_count": 3}

    monkeypatch.setattr(native, "recognize", mock_ocr)
    registry = {f"{DOC.document_id}/1": {
        "sha256": HASH,
        "verified_regions": [{"region": [.1, .2, .9, .4], "section": "Procedure",
                              "columns": ["Number", "Action", "Remarks"],
                              "cells": ["1", "Report", ""], "unit": "procedure-1", "pages": [1]}],
    }}
    with pymupdf.open() as pdf:
        p = pdf.new_page()
        approval = native.extract_page(p, DOC, HASH, {"ocr_candidate": True}, {}, 300,
                                       "test", lambda: [], registry)
        stale = native.extract_page(p, DOC, "b"*64, {"ocr_candidate": True}, {}, 300,
                                    "test", lambda: [], registry)
    assert approval.segments[0].text == "1 | Report | "
    assert approval.segments[0].header == "Number | Action | Remarks"
    assert approval.segments[0].method == "visual_review"
    assert stale.status == "review" and not stale.segments
    assert approval.ocr[0]["word_count"] == 3


@pytest.mark.parametrize("strategy", [fixed_chunks, structured_chunks])
def test_reviewed_sanction_requires_both_ready_pages(strategy):
    first = page(3, "5 | Repeat offence | Option (b): The student shall be denied the",
                 kind="table", method="visual_review", section="Sanctions",
                 header="Number | Offence | Action", review_units=("sanction-5",),
                 required_pages=(3, 4))
    continuation = page(4, "opportunity for one subsequent round.",
                        method="visual_review", review_units=("sanction-5",),
                        required_pages=(3, 4))
    result = list(strategy(DOC, HASH, [first, continuation], Config(), []))
    assert len(result) == 1 and result[0].pages == [3, 4]
    assert [s.page for s in result[0].sources] == [3, 4]
    assert "one subsequent round." in result[0].embedding_text
    for unavailable in ([], [continuation.model_copy(update={"status": "review"})]):
        issues = []
        assert not list(strategy(DOC, HASH, [first, *unavailable], Config(), issues))
        assert "missing or remains quarantined" in issues[0]["reason"]


def test_long_syllabus_cells_split_without_losing_source_text():
    value = ("Lab work and assessment details. (P8) " * 110).strip()
    content = ("Course Code | 25CS3000 | Course Title | Computer Networks\n"
               "Contents of the course (Hours) | " + value)
    issues = []
    chunks = list(structured_chunks(DOC, HASH, [page(30, content, kind="table")], Config(), issues))
    split = [c for c in chunks if c.section_path == ["25CS3000 | Computer Networks"]]
    assert len(split) > 1 and issues[0]["status"] == "recovered"
    assert all(c.token_count <= 400 and "Contents of the course (Hours)" in c.embedding_text
               for c in split)
    ranges = [c.sources[0] for c in split]
    assert "".join(content[s.start:s.end] for s in ranges).strip() == content.splitlines()[1]


def test_short_heading_attaches_to_explanation_and_keeps_source():
    p = page(1, "REGULATIONS", kind="heading")
    p.segments.extend([Segment(text="R.1.1 Every student must register for the semester.", bbox=BOX),
                       Segment(text="R.1.2 Approval is required.", bbox=BOX)])
    results = list(structured_chunks(DOC, HASH, [p], Config(), []))
    assert len(results) == 2
    assert [s.segment for s in results[0].sources] == [0, 1]
    assert "REGULATIONS" in results[0].embedding_text
    assert "Approval is required." in results[1].embedding_text


def test_short_heading_cannot_attach_across_a_quarantined_page():
    pages = [page(1, "SECTION TITLE", kind="heading"), page(2, "unreviewed", status="review"),
             page(3, "Independent reviewed text.")]
    chunks = list(structured_chunks(DOC, HASH, pages, Config(), []))
    assert [c.pages for c in chunks] == [[3]]


def test_reviewed_native_region_replaces_only_its_own_text():
    registry = {f"{DOC.document_id}/1": {
        "sha256": HASH,
        "verified_regions": [{"region": [0, 0, 1, .2], "section": "R.20.1 Letter Grades",
                              "columns": ["Grade", "Points"], "cells": ["W", "0"],
                              "unit": "grades", "pages": [1]}],
    }}
    with pymupdf.open() as pdf:
        p = pdf.new_page()
        p.insert_text((30, 70), "W 8 misaligned")
        p.insert_text((30, 350), "Independent policy text.")
        record = native.extract_page(p, DOC, HASH, {}, {}, 300, "test", lambda: [], registry)
    assert "W 8 misaligned" in record.native_text
    assert [s.text for s in record.segments] == ["W | 0", "Independent policy text."]


@pytest.fixture
def ordinance_chunks():
    """Exercise the checked-in reviews without depending on downloaded PDFs."""
    registry = json.loads((ROOT / "data/preprocessing_reviews.json").read_bytes())
    docs = {d.document_id: d for d in load_manifest()}
    result = {}
    for key, last, selected in [
        ("btech-ordinance", 28, {20, 21, 22, 27, 28}),
        ("dd-ordinance", 29, {27, 28, 29}),
    ]:
        digest = registry[f"{key}/{last}"]["sha256"]
        extracted = []
        with pymupdf.open() as pdf:
            for n in range(1, last + 1):
                rendered = pdf.new_page()
                if n in selected:
                    rendered.insert_text((20, 65), "Raw native fragment for exclusion test.")
                    extracted.append(native.extract_page(rendered, docs[key], digest, {}, {},
                                                         300, "test", lambda: [], registry))
        result[key] = (docs[key], digest, clean_document(extracted))
    return result


def test_reviewed_gpa_operators_and_separate_repetition_rules(ordinance_chunks):
    repetition = {}
    for key, (doc, digest, pages) in ordinance_chunks.items():
        chunks = list(structured_chunks(doc, digest, pages, Config(), []))
        gpa = next(c for c in chunks if c.section_path == ["R.25.2 GPA and CGPA"])
        assert "GPA = (∑ᵢ Cᵢ × GP) / (∑ᵢ Cᵢ)" in gpa.embedding_text
        assert "including courses with U and W grades" in gpa.embedding_text
        assert "successfully completed courses, excluding U and W grades" in gpa.embedding_text
        repeat = next(c for c in chunks if c.section_path and "R.24.1" in c.section_path[0])
        assert repeat.pages == ([27] if key == "btech-ordinance" else [28])
        repetition[key] = repeat.embedding_text
    assert "U or W in a core course must repeat" in repetition["btech-ordinance"]
    assert "W in a core course must repeat" in repetition["dd-ordinance"]
    assert "U in a core course or W in an elective may repeat" in repetition["dd-ordinance"]


@pytest.mark.parametrize("strategy", [fixed_chunks, structured_chunks])
def test_ordinance_continuations_and_branch_gate(ordinance_chunks, strategy):
    doc, digest, pages = ordinance_chunks["btech-ordinance"]
    page21 = next(p for p in pages if p.page == 21)
    assert any("Other criterion as above" in s.text and not s.ready for s in page21.segments)
    assert not any("Raw native fragment" in s.text for s in page21.segments)
    chunks = list(strategy(doc, digest, pages, Config(), []))
    assert all("Other criterion as above" not in c.embedding_text for c in chunks)
    assert all("First-semester performance is the basis" not in c.embedding_text for c in chunks)
    degree = next(c for c in chunks if c.section_path and "Degree Conversion" in c.section_path[0])
    assert degree.pages == [20] and "8.5 CGPA" in degree.embedding_text
    credit = next(c for c in chunks if c.section_path == ["R.7.1 Registration Requirement"])
    assert credit.pages == [21, 22]
    assert "21 and 29 credits" in credit.embedding_text
    assert "within three weeks" in credit.embedding_text and "written approval" in credit.embedding_text
    bt_attendance = next(c for c in chunks if c.section_path and "Attendance and Deficiency" in c.section_path[0])
    assert bt_attendance.pages == [27, 28]
    assert all(term in bt_attendance.embedding_text for term in
               ("85%", "following year", "four NSO classes", "two classes"))
    assert any("NSS-specific makeup rate" in warning for warning in bt_attendance.warnings)
    doc, digest, pages = ordinance_chunks["dd-ordinance"]
    chunks = list(strategy(doc, digest, pages, Config(), []))
    dual = next(c for c in chunks if c.section_path and "Attendance and Deficiency" in c.section_path[0])
    assert dual.pages == [28, 29]
    assert "85%" in dual.embedding_text and "two classes" in dual.embedding_text
    assert "following year" not in dual.embedding_text and "four NSO classes" not in dual.embedding_text


def test_stale_review_only_page_cannot_publish_native_or_reviewed_text():
    doc = next(d for d in load_manifest() if d.document_id == "btech-ordinance")
    registry = json.loads((ROOT / "data/preprocessing_reviews.json").read_bytes())
    with pymupdf.open() as pdf:
        for _ in range(21):
            rendered = pdf.new_page()
        rendered.insert_text((35, 100), "Unverified text on changed source.")
        result = native.extract_page(rendered, doc, "b"*64, {}, {}, 300, "test", lambda: [], registry)
    assert result.status == "review" and result.segments == []
