"""Unit tests for SmartChunker."""
import pytest
from unittest.mock import patch, MagicMock
from app.services.chunker import SmartChunker, HEADING_RE

def test_heading_regex_detects_numbered_heading():
    assert HEADING_RE.match("1. Introduction")

def test_heading_regex_detects_all_caps():
    assert HEADING_RE.match("EXECUTIVE SUMMARY")

def test_heading_regex_ignores_body_text():
    assert not HEADING_RE.match("Revenue increased by 12% year over year.")

def test_chunker_splits_on_headings():
    chunker = SmartChunker()
    lines = [
        ("1. Introduction", 1),
        ("This is the intro text.", 1),
        ("1.1 Background", 2),
        ("Background details here.", 2),
    ]
    sections = chunker._detect_sections(lines)
    assert len(sections) >= 2
    assert sections[0]["heading"] == "1. Introduction"
