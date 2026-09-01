from pathlib import Path


def test_systemd_service_has_required_hardening() -> None:
    text = Path("packaging/flow-wear-gateway.service").read_text()
    for line in (
        "User=flow-wear-gateway",
        "Group=flow-wear",
        "Restart=on-failure",
        "NoNewPrivileges=true",
        "ProtectSystem=strict",
    ):
        assert line in text

