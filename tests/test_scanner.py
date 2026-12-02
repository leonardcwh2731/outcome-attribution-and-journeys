from datetime import datetime

from conftest import event, mailbox, reply, send

from outcome_attribution.llm import MockLLM
from outcome_attribution.momentum import MomentumLog
from outcome_attribution.scanner import ContactState, OutcomeScanner
from outcome_attribution.stages import Stage

NOW = datetime(2026, 4, 1, 18)


def scan(messages, contact, events=(), state=None, llm=None):
    log = MomentumLog()
    scanner = OutcomeScanner(mailbox(messages, list(events)), llm or MockLLM(), log)
    return scanner.scan(contact, state or ContactState(), NOW), log


def test_full_path_to_closed(contact):
    msgs = [send(1), reply(2), send(10, body="Proposal attached."),
            reply(14, body="We're in, let's do it.")]
    state, log = scan(msgs, contact, [event(3, 6)])
    assert state.stage == Stage.CLOSED
    assert [b.key for b in state.journey] == ["reply", "online_meeting", "sent_proposal",
                                              "deal_won"]
    assert log.totals(NOW) == {"reached_out": 1, "replied": 1, "meeting": 1}


def test_scan_never_lowers_a_stored_stage(contact):
    state, _ = scan([send(1)], contact, state=ContactState(stage=Stage.MEETING))
    assert state.stage == Stage.MEETING


def test_already_talking_contact_logs_no_momentum(contact):
    state, log = scan([reply(-10), send(1), reply(2)], contact)
    assert state.stage == Stage.SUGGESTED
    assert log.totals(NOW)["reached_out"] == 0
    assert "not a reconnection" in state.notes[0]


def test_no_new_mail_means_no_llm_call(contact):
    llm = MockLLM()
    msgs = [send(1), reply(2)]
    state, _ = scan(msgs, contact, llm=llm)
    scan(msgs, contact, state=state, llm=llm)
    assert llm.calls == 1


def test_future_meeting_counts_but_is_not_a_box_yet(contact):
    state, log = scan([send(1), reply(2)], contact, [event(3, 60)])
    assert state.stage == Stage.MEETING
    assert all("meeting" not in b.key for b in state.journey)
