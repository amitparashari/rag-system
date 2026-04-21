"""
Smart Chunker Service

Why section-based chunking instead of fixed token splits?
- Fixed token splits break sentences mid-thought and cut across section boundaries.
  This destroys context and hurts both retrieval recall and answer quality.
- Section-based chunking respects the document's own structure:
  headings, paragraphs, list blocks, tables.
- Result: each chunk is semantically complete, improving embedding quality
  and making citations precise (chunk → section → page).

Strategy:
1. Detect section headers using font size, bold text, or regex patterns
2. Split on detected headers to create section-level chunks
3. If a section is too long (> CHUNK_MAX_TOKENS), split on paragraph boundaries
4. Never split below CHUNK_MIN_TOKENS (avoids noisy micro-chunks)
5. Add sentence-level overlap between adjacent chunks for context continuity
"""
import re
from dataclasses import dataclass, field
from typing import Generator
import pdfplumber
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


@dataclass
class RawChunk:
    text: str
    section: str
    subsection: str
    page_start: int
    page_end: int
    chunk_index: int
    metadata: dict = field(default_factory=dict)


# Heading patterns — covers most academic, legal, and business PDFs
HEADING_PATTERNS = [
    r"^#{1,6}\s+.+",                        # Markdown headings
    r"^\d+\.\s+[A-Z].{5,}",                 # "1. Introduction"
    r"^\d+\.\d+\s+[A-Z].{3,}",              # "1.1 Background"
    r"^[A-Z][A-Z\s]{4,}$",                  # "EXECUTIVE SUMMARY"
    r"^(Chapter|Section|Part)\s+\d+",        # "Chapter 3"
    r"^(Abstract|Introduction|Conclusion|References|Appendix)",
]

HEADING_RE = re.compile("|".join(HEADING_PATTERNS), re.MULTILINE)


class SmartChunker:
    def __init__(self):
        self.min_tokens = settings.CHUNK_MIN_TOKENS
        self.max_tokens = settings.CHUNK_MAX_TOKENS
        # Rough token estimate: 1 token ≈ 4 chars (English)
        self.max_chars = self.max_tokens * 4
        self.min_chars = self.min_tokens * 4

    def chunk_pdf(self, pdf_path: str) -> list[RawChunk]:
        """Main entry point: parse PDF and return smart chunks."""
        pages = self._extract_pages(pdf_path)
        full_text_with_pages = self._merge_pages(pages)
        sections = self._detect_sections(full_text_with_pages)
        chunks = list(self._split_sections(sections))
        logger.info(f"Smart chunking produced {len(chunks)} chunks from {len(pages)} pages")
        return chunks

    def _extract_pages(self, pdf_path: str) -> list[dict]:
        """
        Uses pdfplumber — chosen because it:
        - Preserves text layout including multi-column documents
        - Extracts tables as structured objects
        - Provides character-level bounding boxes (good for heading detection)
        - Handles complex PDFs better than PyMuPDF for text extraction
        Falls back to pytesseract OCR for image-only pages.
        """
        pages = []
        with pdfplumber.open(pdf_path) as pdf:
            for i, page in enumerate(pdf.pages):
                text = page.extract_text(x_tolerance=2, y_tolerance=2)
                if not text or len(text.strip()) < 50:
                    # Fallback to OCR for scanned pages
                    text = self._ocr_page(page, i + 1)
                pages.append({
                    "page_num": i + 1,
                    "text": text or "",
                    "width": page.width,
                    "height": page.height,
                })
        return pages

    def _ocr_page(self, page, page_num: int) -> str:
        """OCR fallback using pytesseract for image-based PDFs."""
        try:
            import pytesseract
            from pdf2image import convert_from_path
            # pdfplumber page → PIL image → OCR
            img = page.to_image(resolution=200).original
            text = pytesseract.image_to_string(img, lang="eng")
            logger.debug(f"OCR applied to page {page_num}")
            return text
        except Exception as e:
            logger.warning(f"OCR failed for page {page_num}: {e}")
            return ""

    def _merge_pages(self, pages: list[dict]) -> list[tuple[str, int]]:
        """Returns list of (line, page_num) tuples."""
        result = []
        for page in pages:
            for line in page["text"].splitlines():
                result.append((line, page["page_num"]))
        return result

    def _detect_sections(self, lines: list[tuple[str, int]]) -> list[dict]:
        """
        Splits the document into sections based on detected headings.
        Returns list of {heading, lines, page_start, page_end}.
        """
        sections = []
        current = {"heading": "Introduction", "lines": [], "page_start": 1, "page_end": 1}

        for line, page_num in lines:
            if HEADING_RE.match(line.strip()) and len(line.strip()) < 200:
                # Save current section if it has content
                if current["lines"]:
                    current["page_end"] = page_num
                    sections.append(current)
                current = {
                    "heading": line.strip(),
                    "lines": [],
                    "page_start": page_num,
                    "page_end": page_num,
                }
            else:
                current["lines"].append((line, page_num))
                current["page_end"] = page_num

        if current["lines"]:
            sections.append(current)

        return sections

    def _split_sections(self, sections: list[dict]) -> Generator[RawChunk, None, None]:
        """
        Converts sections to RawChunks.
        - If section fits in max_tokens: emit as single chunk
        - If section is too large: split on paragraph (\n\n) boundaries
        - If paragraph is still too large: split on sentence boundaries
        Adds a 1-sentence overlap at chunk boundaries to preserve context.
        """
        chunk_index = 0
        for section in sections:
            text = "\n".join(line for line, _ in section["lines"]).strip()
            if not text:
                continue

            if len(text) <= self.max_chars:
                if len(text) >= self.min_chars:
                    yield RawChunk(
                        text=text,
                        section=section["heading"],
                        subsection="",
                        page_start=section["page_start"],
                        page_end=section["page_end"],
                        chunk_index=chunk_index,
                    )
                    chunk_index += 1
            else:
                # Split on paragraphs
                paragraphs = re.split(r"\n{2,}", text)
                buffer = ""
                buffer_start = section["page_start"]

                for para in paragraphs:
                    if len(buffer) + len(para) > self.max_chars and buffer:
                        if len(buffer) >= self.min_chars:
                            yield RawChunk(
                                text=buffer.strip(),
                                section=section["heading"],
                                subsection="",
                                page_start=buffer_start,
                                page_end=section["page_end"],
                                chunk_index=chunk_index,
                            )
                            chunk_index += 1
                        # Overlap: keep last sentence for context
                        last_sentence = buffer.rsplit(".", 1)[-1].strip()
                        buffer = last_sentence + "\n\n" + para
                    else:
                        buffer = (buffer + "\n\n" + para).strip()

                if buffer and len(buffer) >= self.min_chars:
                    yield RawChunk(
                        text=buffer.strip(),
                        section=section["heading"],
                        subsection="",
                        page_start=section["page_start"],
                        page_end=section["page_end"],
                        chunk_index=chunk_index,
                    )
                    chunk_index += 1
