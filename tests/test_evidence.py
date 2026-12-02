from conftest import event, mailbox, reply, send

from outcome_attribution.evidence import gather_evidence, is_auto_reply
from outcome_attribution.qc import strict_ceiling
from outcome_attribution.stages import Stage


def test_cc_is_not_outreach(contact):
    msg = send(1, to="someone@other.example.com", cc=["pat@northwind.example.com"])
    ev = gather_evidence(mailbox([msg]), contact)
    assert ev.sends == []
    assert strict_ceiling(ev) == Stage.SUGGESTED


def test_draft_is_not_outreach(contact):
    ev = gather_evidence(mailbox([send(1, labels=["DRAFT"])]), contact)
    assert ev.sends == []


def test_send_to_any_known_address_counts(contact):
    ev = gather_evidence(mailbox([send(1, to="PAT@OLDCO.example.com")]), contact)
    assert len(ev.sends) == 1


def test_auto_reply_header_and_subject_are_not_replies(contact):
    by_header = reply(2, headers={"Auto-Submitted": "auto-replied"})
    by_subject = reply(3, subject="Out of Office: Re: Hello", hour=13)
    ev = gather_evidence(mailbox([send(1), by_header, by_subject]), contact)
    assert ev.replies == []
    assert strict_ceiling(ev) == Stage.REACHED_OUT


def test_auto_submitted_no_is_a_human_message():
    assert not is_auto_reply(reply(2, headers={"Auto-Submitted": "no"}))


def test_bounce_is_flagged_not_a_reply(contact):
    bounce = reply(1, sender="mailer-daemon@example.com", body="failed: pat@northwind.example.com")
    ev = gather_evidence(mailbox([send(1), bounce]), contact)
    assert ev.bounced and ev.replies == []


def test_reply_before_our_send_is_not_credited(contact):
    ev = gather_evidence(mailbox([reply(1, hour=8), send(1, hour=10)]), contact)
    assert ev.replies == []


def test_already_talking_within_window_blocks_reconnection(contact):
    ev = gather_evidence(mailbox([reply(-20), send(1), reply(2)]), contact)
    assert ev.already_talking
    assert strict_ceiling(ev) == Stage.SUGGESTED


def test_contact_who_wrote_long_ago_is_a_real_reconnection(contact):
    ev = gather_evidence(mailbox([reply(-200), send(1), reply(2)]), contact)
    assert not ev.already_talking
    assert strict_ceiling(ev) == Stage.REPLIED


def test_standing_meeting_created_before_suggestion_is_not_attributable(contact):
    ev = gather_evidence(mailbox([send(1)], [event(-60, 5)]), contact)
    assert ev.meetings == []


def test_new_meeting_counts_but_cancelled_does_not(contact):
    good, cancelled = event(3, 8), event(4, 9, cancelled=True)
    ev = gather_evidence(mailbox([send(1), reply(2)], [good, cancelled]), contact)
    assert [e.id for e in ev.meetings] == [good.id]
    assert strict_ceiling(ev) == Stage.MEETING


def group_call():
    guests = ("pat@northwind.example.com", "a@acme.example.com", "b@globex.example.com")
    return event(3, 8, attendees=guests)


def test_group_call_without_a_reply_is_not_a_reconnection(contact):
    ev = gather_evidence(mailbox([send(1)], [group_call()]), contact)
    assert ev.meetings == []


def test_group_call_after_a_reply_still_counts(contact):
    ev = gather_evidence(mailbox([send(1), reply(2)], [group_call()]), contact)
    assert len(ev.meetings) == 1


def test_one_to_one_booking_without_reply_counts(contact):
    ev = gather_evidence(mailbox([send(1)], [event(3, 8)]), contact)
    assert len(ev.meetings) == 1
