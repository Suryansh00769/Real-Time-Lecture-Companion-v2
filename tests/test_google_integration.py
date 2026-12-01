import pytest

from app.services.google_integration import (
    GoogleIntegrationError,
    extract_drive_file_id,
    extract_drive_resource_key,
)


def test_extract_drive_file_id_supports_share_and_query_links():
    assert (
        extract_drive_file_id(
            "https://drive.google.com/file/d/abcdefghijk12345/view?usp=sharing"
        )
        == "abcdefghijk12345"
    )
    assert (
        extract_drive_file_id(
            "https://drive.google.com/open?id=abcdefghijk12345"
        )
        == "abcdefghijk12345"
    )


def test_extract_drive_file_id_rejects_malformed_drive_links():
    with pytest.raises(GoogleIntegrationError, match="single video file"):
        extract_drive_file_id("https://drive.google.com/drive/folders/abcdefghijk")


def test_extract_drive_resource_key_from_shared_drive_link():
    assert (
        extract_drive_resource_key(
            "https://drive.google.com/file/d/abcdefghijk12345/view"
            "?resourcekey=0-abc_xyz"
        )
        == "0-abc_xyz"
    )


def test_extract_drive_file_id_does_not_accept_lookalike_hosts():
    assert extract_drive_file_id("https://drive.google.com.attacker.test/file/d/abc") is None
