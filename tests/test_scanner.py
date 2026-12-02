from datetime import datetime

from conftest import event, mailbox, reply, send

from outcome_attribution.llm import MockLLM
from outcome_attribution.models import Contact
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


def test_referral_is_credited_to_the_referee_once(contact):
    other = Contact("c-2", "Lee Example", ("lee@initech.example.com",), contact.suggested_on)
    referral = "Looping in sam@acme.example.com, she owns this."
    msgs = [send(1), reply(2, body=referral),
            send(1, to="lee@initech.example.com", hour=11),
            reply(3, sender="lee@initech.example.com", body="Hi!"),
            reply(4, sender="lee@initech.example.com", body=referral)]
    scanner = OutcomeScanner(mailbox(msgs), MockLLM(), MomentumLog())
    states = scanner.scan_all([contact, other], {}, NOW)
    assert states[contact.pk].stage == Stage.REPLIED  # the referrer keeps its own stage
    referred = [pk for pk, st in states.items() if st.stage == Stage.REFERRAL]
    assert referred == ["referee:sam@acme.example.com"]
