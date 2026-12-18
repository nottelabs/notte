import ntpath
import re
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from notte_core.raw_file import get_file_ext, get_filename, sanitize_download_filename


@pytest.mark.parametrize(
    "url,expected_extension",
    [
        # Basic cases
        (
            "https://www.tnpublicnotice.com/(S(dio1rlet3opfjtthf1nrr12p))/PDFDocument.aspx?SID=dio1rlet3opfjtthf1nrr12p3691222&FileName=0764-131844.PDF",
            "pdf",
        ),
        ("https://example.com/file.pdf", "pdf"),
        ("https://example.com/image.png", "png"),
        ("https://example.com/document.docx", "docx"),
        # URLs with query parameters
        ("https://example.com/file.pdf?version=1&format=print", "pdf"),
        ("https://example.com/image.png?width=800&height=600", "png"),
        ("https://example.com/document.docx?download=true", "docx"),
        # URLs with fragments
        ("https://example.com/file.pdf#page=5", "pdf"),
        ("https://example.com/image.png#section1", "png"),
        # URLs with both query and fragment
        ("https://example.com/file.pdf?version=1#page=5", "pdf"),
        ("https://example.com/image.png?width=800#section1", "png"),
        # URLs without extension
        ("https://example.com/file", None),
        ("https://example.com/file?query=value", None),
        ("https://example.com/file#fragment", None),
        # Text files are now recognised (downloadable raw files).
        ("https://example.com/file.txt", "txt"),
        # HTML pages are not raw files.
        ("https://example.com/file.html", None),
        # Edge cases
        (None, None),
        ("", None),
        ("https://example.com/file.", None),
        ("https://example.com/.pdf", "pdf"),
    ],
)
def test_get_file_ext(url: str | None, expected_extension: str | None) -> None:
    """Test get_file_ext function with various URL formats."""
    result = get_file_ext(None, url)
    assert result == expected_extension, f"Expected {expected_extension}, got {result} for URL {url}"


@pytest.mark.parametrize(
    "headers,url,expected_filename_pattern",
    [
        # Test with content-disposition header
        (
            {"content-disposition": 'attachment; filename="document.pdf"'},
            "https://example.com/download",
            r"^2023_02_13_23_31_30-document\.pdf$",
        ),
        # Test with content-disposition and forward slash - takes basename
        (
            {"content-disposition": 'attachment; filename="folder/file.txt"'},
            "https://example.com/download",
            r"^2023_02_13_23_31_30-file\.txt$",
        ),
        # Test with content-disposition and backslash traversal
        (
            {"content-disposition": r'attachment; filename="..\..\evil.txt"'},
            "https://example.com/download",
            r"^2023_02_13_23_31_30-evil\.txt$",
        ),
        # Test with a quoted parameter following filename - stops at closing quote
        (
            {"content-disposition": 'attachment; filename="a.pdf"; x="b"'},
            "https://example.com/download",
            r"^2023_02_13_23_31_30-a\.pdf$",
        ),
        # Test with escaped quotes inside filename and a following quoted parameter
        (
            {"content-disposition": r'attachment; filename="Budget \"Final\".pdf"; x="b"'},
            "https://example.com/download",
            r"^2023_02_13_23_31_30-Budget _Final_\.pdf$",
        ),
        # Test with dot-only traversal filename - falls back to URL
        (
            {"content-disposition": r'attachment; filename="..\.."', "content-type": "application/pdf"},
            "https://docs.example.com/report",
            r"^2023_02_13_23_31_30-docs\.example\.com\.pdf$",
        ),
        # Test with filename*= encoding - should fall back to URL
        (
            {"content-disposition": "attachment; filename*=UTF-8''na%C3%AFve%20file.txt"},
            "https://downloads.example.com/file",
            r"^2023_02_13_23_31_30-downloads\.example\.com$",
        ),
        # Test with both filename and filename*= - should use filename
        (
            {"content-disposition": 'attachment; filename="simple.txt"; filename*=UTF-8encoded%20file.txt'},
            "https://example.com/download",
            r"^2023_02_13_23_31_30-simple\.txt$",
        ),
        # Test with only filename*= (no regular filename) - should fall back to URL
        (
            {"content-disposition": "attachment; filename*=ISO-8859-1'en'%A3%20rates"},
            "https://files.example.org/data",
            r"^2023_02_13_23_31_30-files\.example\.org$",
        ),
        # Test filename*= with content-type - should fall back to URL + extension
        (
            {"content-disposition": "attachment; filename*=UTF-8''document%2Epdf", "content-type": "application/pdf"},
            "https://docs.example.com/report",
            r"^2023_02_13_23_31_30-docs\.example\.com\.pdf$",
        ),
        # Test without content-disposition, with hostname and content-type
        (
            {"content-type": "image/jpeg"},
            "https://images.example.com/photo",
            r"^2023_02_13_23_31_30-images\.example\.com\.jpg$",
        ),
        # Test with content-disposition containing special characters
        (
            {"content-disposition": 'inline; filename="report (final).xlsx"'},
            "https://example.com/reports",
            r"^2023_02_13_23_31_30-report \(final\)\.xlsx$",
        ),
        # Test IPv6 URL fallback preserves inferred extension without colons
        (
            {"content-type": "application/pdf"},
            "https://[2001:db8::1]/report.pdf",
            r"^2023_02_13_23_31_30-file\.pdf$",
        ),
        # Test with PNG content type
        (
            {"content-type": "image/png"},
            "https://cdn.example.com/assets",
            r"^2023_02_13_23_31_30-cdn\.example\.com\.png$",
        ),
    ],
)
@patch("notte_core.raw_file.dt.datetime")
def test_get_filename_patterns(
    mock_datetime: MagicMock, headers: dict[str, Any], url: str, expected_filename_pattern: str
) -> None:
    # Mock dt.datetime.now() to return a consistent timestamp
    mock_now = mock_datetime.now.return_value
    mock_now.strftime.return_value = "2023_02_13_23_31_30"

    result = get_filename(headers, url)

    # Check that the result matches the expected pattern
    assert re.match(expected_filename_pattern, result), f"Expected pattern {expected_filename_pattern}, got {result}"

    # Verify timestamp is included
    assert result.startswith("2023_02_13_23_31_30-")


@pytest.mark.parametrize(
    "raw_name,expected",
    [
        ("report.pdf", "report.pdf"),
        ("report (final).xlsx", "report (final).xlsx"),
        (".env", ".env"),
        ("folder/file.txt", "file.txt"),
        (r"folder\file.txt", "file.txt"),
        ("../../../evil.txt", "evil.txt"),
        (r"..\..\..\evil.txt", "evil.txt"),
        (r"a/b\..\c\evil.txt", "evil.txt"),
        (r"C:\Windows\evil.txt", "evil.txt"),
        ("C:evil.txt", "evil.txt"),
        (r"a\C:evil.txt", "evil.txt"),
        (r"a\ C:evil.txt", "evil.txt"),
        (r"\\server\share\evil.txt", "evil.txt"),
        ("evil\x00.txt", "evil.txt"),
        ("foo\r\n..\\..\\evil.txt", "evil.txt"),
        ("", None),
        ("   ", None),
        (".", None),
        ("..", None),
        ("../..", None),
        (r"..\..", None),
        (".. ", None),
        ("...", None),
        ("/", None),
        ("\\", None),
        ("C:", None),
        ("ab:c.txt", None),
        ("..:stream", None),
    ],
)
def test_sanitize_download_filename(raw_name: str, expected: str | None) -> None:
    assert sanitize_download_filename(raw_name) == expected


@pytest.mark.parametrize(
    "headers,url",
    [
        ({"content-disposition": r'attachment; filename="..\..\..\evil.txt"'}, "https://attacker.test/raw"),
        ({"content-disposition": 'attachment; filename="C:evil.txt"'}, "https://attacker.test/raw"),
        ({"content-disposition": r'attachment; filename="a\ C:evil.txt"'}, "https://attacker.test/raw"),
        ({}, r"http://..\..\evil/raw"),
    ],
)
def test_get_filename_stays_inside_windows_download_dir(headers: dict[str, str], url: str) -> None:
    download_dir = r"C:\Users\victim\.notte\downloads"
    filename = get_filename(headers, url)

    assert "/" not in filename
    assert "\\" not in filename
    resolved = ntpath.normpath(ntpath.join(download_dir, filename))
    assert ntpath.commonpath([download_dir, resolved]) == download_dir
    assert resolved != download_dir
