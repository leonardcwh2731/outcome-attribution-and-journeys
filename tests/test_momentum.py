from datetime import date, datetime

from outcome_attribution.audit import audit
from outcome_attribution.momentum import MomentumLog

W1 = datetime(2026, 3, 9, 18)
W2 = datetime(2026, 3, 16, 18)


def test_reply_without_outreach_is_refused():
    log = MomentumLog()
    assert not log.record("c1", "replied", date(2026, 3, 3), W1)
    assert log.record("c1", "reached_out", date(2026, 3, 2), W1)
    assert log.record("c1", "replied", date(2026, 3, 3), W1)


def test_duplicate_events_are_ignored():
    log = MomentumLog()
    assert log.record("c1", "reached_out", date(2026, 3, 2), W1)
    assert not log.record("c1", "reached_out", date(2026, 3, 2), W2)


def test_arrows_count_new_contacts_not_follow_ups():
    log = MomentumLog()
    log.record("c1", "reached_out", date(2026, 3, 2), W1)
    log.report(W1)
    log.record("c1", "reached_out", date(2026, 3, 12), W2)  # a second touch
    log.record("c2", "reached_out", date(2026, 3, 12), W2)
    rep = log.report(W2)
    assert rep.totals["reached_out"] == 2 and rep.arrows["reached_out"] == 1
    assert rep.names["reached_out"] == ["c2"]


def test_audit_clean_when_reports_reconcile():
    log = MomentumLog()
    log.record("c1", "reached_out", date(2026, 3, 2), W1)
    log.report(W1)
    log.record("c2", "reached_out", date(2026, 3, 10), W2)
    log.report(W2)
    assert audit(log) == []


def test_audit_reports_backdated_insert_and_changes_nothing():
    log = MomentumLog()
    log.record("c1", "reached_out", date(2026, 3, 2), W1)
    log.report(W1)
    log.db.execute("INSERT INTO momentum_event (contact_pk, tile, event_day, detected_at, "
                   "source) VALUES ('c9','replied','2026-03-03','2026-03-04T00:00:00','x')")
    before = log.db.execute("SELECT COUNT(*) FROM momentum_event").fetchone()
    codes = {f.code for f in audit(log)}
    assert codes == {"history_changed", "orphan_outcome"}
    assert log.db.execute("SELECT COUNT(*) FROM momentum_event").fetchone() == before
    assert log.reports()[0].totals["replied"] == 0


def test_audit_catches_conservation_break():
    log = MomentumLog()
    log.record("c1", "reached_out", date(2026, 3, 2), W1)
    log.report(W1)
    log.db.execute("UPDATE momentum_report SET arrows='{\"reached_out\": 3}' WHERE id=1")
    log.record("c2", "reached_out", date(2026, 3, 10), W2)
    log.report(W2)
    log.db.execute("UPDATE momentum_report SET arrows='{\"reached_out\": 5}' WHERE id=2")
    assert "conservation" in {f.code for f in audit(log)}
