from odm.runtime.health import run_health_checks


def test_health_check_has_core_items():
    checks = {item.name: item for item in run_health_checks()}

    for name in (
        "data_root",
        "data_root_writable",
        "sqlite",
        "tls_ca_bundle",
        "python",
        "version",
    ):
        assert name in checks
