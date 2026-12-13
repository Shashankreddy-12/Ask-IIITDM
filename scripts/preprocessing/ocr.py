"""Render upright English pages or a PDF-space region. Keep the TSV word evidence."""
import hashlib
import json
import os
import shutil
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean
from tempfile import NamedTemporaryFile

import pymupdf
import pytesseract
from PIL import Image, ImageOps

from scripts.documents import REPORTS
from .models import Segment


def setup() -> str:
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    executable = os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")
    portable = Path(sys.prefix) / "ocr-tools/engine"
    if not executable and (portable / "Library/bin/tesseract.exe").is_file():
        executable = str(portable / "Library/bin/tesseract.exe")
        os.environ.setdefault("TESSDATA_PREFIX", str(portable / "share/tessdata"))
    if not executable:
        executable = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    pytesseract.pytesseract.tesseract_cmd = executable
    version = str(pytesseract.get_tesseract_version())
    if "eng" not in pytesseract.get_languages():
        raise RuntimeError("Install Tesseract English language data")
    return version


def recognize(page: pymupdf.Page, dpi: int, version: str, clip=None, lang="eng") -> tuple[Segment, dict]:
    box = pymupdf.Rect(clip or page.rect)
    pix = page.get_pixmap(dpi=dpi, clip=box, colorspace=pymupdf.csGRAY, alpha=False)
    image = ImageOps.autocontrast(Image.frombytes("L", (pix.width, pix.height), pix.samples))
    # Raster identity allows genuinely identical pages across curricula to share OCR work.
    signature = f"{image.size}:{version}:{dpi}:{lang}:psm3:v1".encode()
    key = hashlib.sha256(signature + image.tobytes()).hexdigest()
    cache = REPORTS / "ocr_cache"
    cache.mkdir(exist_ok=True)
    path = cache / f"{key}.json"
    if path.exists():
        words = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = pytesseract.image_to_data(image, lang=lang, config="--psm 3",
                                         output_type=pytesseract.Output.DICT, timeout=100)
        words = [
            {k: data[k][i] for k in ("text", "conf", "left", "top", "width", "height",
                                      "block_num", "par_num", "line_num")}
            for i, word in enumerate(data["text"]) if word.strip()
        ]
        with NamedTemporaryFile(dir=cache, suffix=".tmp", mode="w", encoding="utf-8",
                                delete=False) as stream:
            json.dump(words, stream)
            temp = Path(stream.name)
        temp.replace(path)
    lines = defaultdict(list)
    for word in words:
        lines[(word["block_num"], word["par_num"], word["line_num"])].append(word["text"])
    value = "\n".join(" ".join(line) for line in lines.values())
    detail = dict(dpi=dpi, bbox=tuple(box), raster_key=key, word_count=len(words), language=lang,
                  confidence=round(mean(float(w["conf"]) for w in words), 2) if words else None,
                  words=words, rotation=page.rotation, text=value)
    return Segment(text=value, bbox=tuple(box), method="tesseract", ready=False), detail
