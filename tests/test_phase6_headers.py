from odm.core.request_headers import persistent_headers, sanitize_request_headers

def test_sensitive_headers_are_not_persisted():
    headers={"Cookie":"sid=secret","Authorization":"Bearer token","Referer":"https://example.com/","Range":"bytes=1-2"}
    sanitized=sanitize_request_headers(headers)
    assert "Range" not in sanitized
    persisted=persistent_headers(headers)
    assert "Cookie" not in persisted
    assert "Authorization" not in persisted
    assert persisted["Referer"] == "https://example.com/"
