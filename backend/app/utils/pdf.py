"""PDF utility helpers."""
import logging
logger = logging.getLogger(__name__)

def extract_metadata_from_pdf(pdf_path: str) -> dict:
    """Extract basic metadata from PDF using pdfplumber."""
    try:
        import pdfplumber
        with pdfplumber.open(pdf_path) as pdf:
            meta = pdf.metadata or {}
            return {
                "title": meta.get("Title") or meta.get("title"),
                "author": meta.get("Author") or meta.get("author"),
                "page_count": len(pdf.pages),
                "document_type": "document",
            }
    except Exception as e:
        logger.warning(f"Metadata extraction failed: {e}")
        return {"page_count": 0, "document_type": "document"}
