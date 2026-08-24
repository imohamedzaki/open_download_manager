from odm.runtime.crash_handler import write_crash_report


def test_crash_report_created(monkeypatch, tmp_path):
    import odm.runtime.crash_handler as crash_handler

    monkeypatch.setattr(
        crash_handler,
        "crash_root",
        lambda: tmp_path,
    )

    try:
        raise RuntimeError("phase12-test")
    except RuntimeError as exc:
        report = write_crash_report(
            type(exc),
            exc,
            exc.__traceback__,
        )

    assert report.exists()
    content = report.read_text(encoding="utf-8")
    assert "phase12-test" in content
