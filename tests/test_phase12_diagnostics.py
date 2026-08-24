from odm.runtime.diagnostics import collect


def test_diagnostics_contains_expected_fields():
    data = collect()

    for key in (
        "version",
        "python",
        "platform",
        "executable",
        "portable_mode",
        "data_root",
        "database",
        "logs",
        "crash_reports",
        "downloads",
        "ffmpeg",
    ):
        assert key in data
