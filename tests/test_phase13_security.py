from odm.security.redaction import redact_headers, redact_url


def test_sensitive_headers_are_redacted():
    result = redact_headers(
        {
            "Authorization": "Basic abc",
            "Cookie": "session=secret",
            "User-Agent": "ODM",
        }
    )

    assert result["Authorization"] == "<redacted>"
    assert result["Cookie"] == "<redacted>"
    assert result["User-Agent"] == "ODM"


def test_url_credentials_redacted():
    value = redact_url(
        "https://user:secret@example.com/file.zip"
    )

    assert "secret" not in value
    assert "user" not in value
    assert "example.com" in value
