"""Tests for the ``job.new`` event consumer's task fan-out."""

from unittest.mock import MagicMock

from workers import consume_events


class _FakeCelery:
    def __init__(self) -> None:
        self.sent: list[tuple[str, list[str]]] = []

    def send_task(self, name: str, args=None, kwargs=None) -> None:
        self.sent.append((name, list(args or [])))


def test_new_job_event_enqueues_match_quality_and_jd_parse(monkeypatch):
    """One ``job.new`` event drives three per-job tasks, including the JD parse.

    JD parsing used to run only when the API asked for it, which left every
    scraped job without ``parsed_jd``: it had no skills and no years of
    experience, so an alert rule filtering on experience matched everything.
    """
    fake = _FakeCelery()
    monkeypatch.setattr(consume_events, "celery_app", fake)
    message = MagicMock()

    consume_events._handle({"job_id": "abc-123"}, message)

    assert [name for name, _ in fake.sent] == [
        "workers.tasks.match.match_job",
        "workers.tasks.quality.assess_quality",
        "workers.tasks.jd_parse.parse_jd_task",
    ]
    assert all(args == ["abc-123"] for _, args in fake.sent)
    message.ack.assert_called_once()


def test_event_without_job_id_is_acked_without_dispatch(monkeypatch):
    fake = _FakeCelery()
    monkeypatch.setattr(consume_events, "celery_app", fake)
    message = MagicMock()

    consume_events._handle({"source_id": "no-job-here"}, message)

    assert fake.sent == []
    message.ack.assert_called_once()
