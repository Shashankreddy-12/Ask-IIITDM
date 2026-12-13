"""Run from the repository root with python -m scripts.preprocess_documents."""
import argparse
import hashlib
import json
import math
import statistics
import sys
import tempfile
import time
import platform
from collections import Counter
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path

import pdfplumber
import pymupdf

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import documents as docs
from scripts.preprocessing import ocr
from scripts.preprocessing.chunking import fixed_chunks, structured_chunks
from scripts.preprocessing.cleaning import clean_document
from scripts.preprocessing.models import Config, ExtractedPage
from scripts.preprocessing.native import extract_page
from scripts.preprocessing.tokenization import DIGEST, REVISION, tokenizer


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_source(path, expected):
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing or unsafe source file: {path.name}")
    if docs.sha256(path) != expected:
        raise ValueError(f"Source hash changed: {path.name}. Re-audit before preprocessing.")


def distribution(chunks):
    sizes = sorted(c.token_count for c in chunks)
    return dict(count=len(sizes), minimum=min(sizes, default=0), maximum=max(sizes, default=0),
                mean=round(statistics.mean(sizes), 2) if sizes else 0,
                median=statistics.median(sizes) if sizes else 0,
                p95=sizes[math.ceil(.95*len(sizes))-1] if sizes else 0,
                duplicate_ids=len(chunks)-len({c.chunk_id for c in chunks}),
                under_20=sum(size < 20 for size in sizes),
                empty=sum(not c.embedding_text.strip() for c in chunks),
                violations=sum(c.token_count>512 for c in chunks),
                usable_pages=len({(c.document.document_id,n) for c in chunks for n in c.pages}),
                usable_documents=len({c.document.document_id for c in chunks}))


def run(ids, strategy, cfg, dpi, replace):
    started = time.perf_counter()
    manifest = docs.load_manifest()
    if ids:
        unknown = set(ids) - {d.document_id for d in manifest}
        if unknown:
            raise ValueError(f"Unknown document IDs {sorted(unknown)}")
        manifest = [d for d in manifest if d.document_id in ids]
    if not 100 <= dpi <= 600:
        raise ValueError("Use a DPI between 100 and 600")
    out = docs.REPORTS
    if ids or strategy != "both":
        signature = json.dumps([sorted(ids or []),strategy,cfg.model_dump(),dpi]).encode()
        out = out / "preprocessing_runs" / hashlib.sha256(signature).hexdigest()[:16]
    out.mkdir(parents=True, exist_ok=True)
    if (out / "preprocessing_report.json").exists() and not replace:
        raise ValueError(f"Output exists at {out}. Use --reprocess to replace it.")
    audits = {d["document_id"]:d for d in read_json(docs.REPORTS/"dataset_audit.json")["documents"]}
    diagnostics = {}
    for line in (docs.REPORTS/"page_audit.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        diagnostics[row["document_id"],row["page_number"]] = row
    notes = read_json(docs.ROOT/"data/inspection_notes.json")
    reviews = read_json(docs.ROOT/"data/preprocessing_reviews.json")
    for d in manifest:
        verify_source(docs.RAW/d.filename, audits[d.document_id]["sha256"])
    tokenizer()
    engine = ocr.setup()
    report = dict(config=cfg.model_dump(), dpi=dpi, strategy=strategy, tokenizer_revision=REVISION,
                  tokenizer_sha256=DIGEST, engine=engine, versions={n:version(n) for n in
                  ("PyMuPDF","pdfplumber","Pillow","pytesseract","tokenizers","pydantic")},
                  documents={}, issues=[], notices=[], started_at=docs.utc_now())
    report["python"] = platform.python_version()
    report["evidence_sha256"] = {p.name:docs.sha256(p) for p in (
        docs.MANIFEST, docs.REPORTS/"dataset_audit.json", docs.REPORTS/"page_audit.jsonl",
        docs.ROOT/"data/inspection_notes.json", docs.ROOT/"data/preprocessing_reviews.json")}
    chunks = {"fixed":[], "structured":[]}
    names = [s for s in chunks if strategy in ("both",s)]
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        with ExitStack() as stack:
            writers = {n:stack.enter_context((stage/f"{n}.jsonl").open("w",encoding="utf-8",newline="\n"))
                       for n in ["extracted_pages","cleaned_pages"] + ["chunks_"+s for s in names]}
            for d in manifest:
                begin = time.perf_counter()
                digest = audits[d.document_id]["sha256"]
                note = notes.get(d.document_id,{})
                if note and note.get("sha256") != digest:
                    report["notices"].append(f"Stale visual notes ignored for {d.document_id}")
                    note = {}
                pages = []
                path = docs.RAW/d.filename
                with pymupdf.open(path) as pdf, pdfplumber.open(path) as fallback_pdf:
                    if len(pdf) != audits[d.document_id]["page_count"]:
                        raise ValueError("Audit page count mismatch")
                    for n,page in enumerate(pdf,1):
                        diag = diagnostics[d.document_id,n]
                        try:
                            record = extract_page(page,d,digest,diag,note,dpi,engine,
                                                  lambda: fallback_pdf.pages[n-1].find_tables(), reviews)
                        except Exception as exc:
                            record = ExtractedPage(document=d,sha256=digest,page=n,height=page.rect.height,
                                status="failed",segments=[],native_text=page.get_text(),
                                warnings=[f"{type(exc).__name__}: {str(exc)[:200]}"])
                        pages.append(record)
                        writers["extracted_pages"].write(record.model_dump_json()+"\n")
                clean = clean_document(pages)
                for p in clean:
                    writers["cleaned_pages"].write(p.model_dump_json()+"\n")
                for name in names:
                    output = (fixed_chunks(d,digest,clean,cfg,report["issues"]) if name == "fixed"
                              else structured_chunks(d,digest,clean,cfg,report["issues"]))
                    for chunk in output:
                        chunks[name].append(chunk)
                        writers["chunks_"+name].write(chunk.model_dump_json()+"\n")
                report["documents"][d.document_id] = dict(sha256=digest,pages=len(pages),
                    statuses=dict(Counter(p.status for p in clean)),
                    extracted=sum(bool(p.native_text.strip() or any(s.text.strip() for s in p.segments))
                                  for p in pages),
                    ocr_attempted=[p.page for p in pages if p.ocr],
                    ocr_succeeded=[p.page for p in pages if any(o["word_count"] for o in p.ocr)],
                    tables=sum(s.kind=="table" for p in pages for s in p.segments),
                    methods=dict(Counter("+".join(sorted({s.method for s in p.segments})) or p.status for p in pages)),
                    review=[dict(page=p.page,status=p.status,warnings=p.warnings) for p in clean
                            if p.status!="ready" or p.warnings],
                    seconds=round(time.perf_counter()-begin,2))
                print(d.document_id, report["documents"][d.document_id]["statuses"],flush=True)
        report["chunks"] = {s:distribution(chunks[s]) for s in names}
        report["output_sha256"] = {p.name:docs.sha256(p) for p in stage.glob("*.jsonl")}
        report["seconds"] = round(time.perf_counter()-started,2)
        docs.write_json(stage/"preprocessing_report.json",report)
        for name in [*writers,"preprocessing_report"]:
            filename = name+(".json" if name=="preprocessing_report" else ".jsonl")
            (stage/filename).replace(out/filename)
    print(out,report["chunks"],flush=True)
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--document-id", nargs="+")
    parser.add_argument("--strategy",choices=("both","fixed","structured"),default="both")
    parser.add_argument("--chunk-size",type=int,default=400)
    parser.add_argument("--overlap",type=int,default=50)
    parser.add_argument("--dpi",type=int,default=300)
    parser.add_argument("--reprocess",action="store_true")
    a=parser.parse_args()
    run(a.document_id,a.strategy,Config(size=a.chunk_size,overlap=a.overlap),a.dpi,a.reprocess)


if __name__=="__main__":
    main()
