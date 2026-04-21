"""Metadata extractor — pulls title, author, date from PDF headers."""
from app.utils.pdf import extract_metadata_from_pdf

class MetadataExtractor:
    def extract(self, pdf_path: str) -> dict:
        return extract_metadata_from_pdf(pdf_path)
