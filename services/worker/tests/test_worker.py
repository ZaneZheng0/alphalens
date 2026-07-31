from datetime import UTC

from alphalens_worker import build_heartbeat


def test_worker_heartbeat_is_utc_and_idle() -> None:
    heartbeat = build_heartbeat()

    assert heartbeat.service == "worker"
    assert heartbeat.status == "idle"
    assert heartbeat.emitted_at.tzinfo == UTC
