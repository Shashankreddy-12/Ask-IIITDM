from typing import Literal

from pydantic import BaseModel, Field, model_validator

from scripts.documents import Document

Box = tuple[float, float, float, float]
Quality = Literal["ready", "review", "blank", "photo", "excluded", "failed"]


class Segment(BaseModel):
    text: str
    bbox: Box
    kind: Literal["prose", "heading", "table"] = "prose"
    method: str = "native"
    section: str | None = None
    header: str | None = None
    ready: bool = True
    review_units: tuple[str, ...] = ()
    required_pages: tuple[int, ...] = ()


class ExtractedPage(BaseModel):
    document: Document
    sha256: str
    page: int = Field(ge=1)
    height: float
    native_text: str
    segments: list[Segment]
    status: Quality = "ready"
    warnings: list[str] = Field(default_factory=list)
    ocr: list[dict] = Field(default_factory=list)


class CleanedPage(BaseModel):
    document_id: str
    sha256: str
    page: int = Field(ge=1)
    status: Quality
    warnings: list[str]
    segments: list[Segment]


class Config(BaseModel, frozen=True):
    size: int = Field(default=400, ge=3, le=512)
    overlap: int = Field(default=50, ge=0)

    @model_validator(mode="after")
    def check_overlap(self):
        if self.overlap >= self.size:
            raise ValueError("Overlap must be smaller than chunk size")
        return self


class Span(BaseModel):
    page: int = Field(ge=1)
    segment: int = Field(ge=0)
    start: int = Field(ge=0)
    end: int

    @model_validator(mode="after")
    def nonempty(self):
        if self.end <= self.start:
            raise ValueError("Empty source span")
        return self


class Chunk(BaseModel):
    chunk_id: str
    document: Document
    sha256: str
    page_start: int
    page_end: int
    pages: list[int]
    section_path: list[str]
    sources: list[Span] = Field(min_length=1)
    embedding_text: str = Field(min_length=1)
    token_count: int = Field(ge=1, le=512)
    methods: list[str]
    strategy: Literal["fixed", "structured"]
    config: Config
    warnings: list[str]
    review_status: Literal["retrieval_ready"] = "retrieval_ready"

    @model_validator(mode="after")
    def verify_page_span(self):
        pages = sorted({source.page for source in self.sources})
        if self.pages != pages or (self.page_start, self.page_end) != (pages[0], pages[-1]):
            raise ValueError("Chunk pages disagree with its source spans")
        return self
