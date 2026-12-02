import json
from datetime import date

from outcome_attribution.journey.classifier import (
    ThreadMessage,
    append_only_merge,
    apply_trailing_state,
    classify_thread,
    merge_meeting,
)
from outcome_attribution.journey.taxonomy import Box, deal_flags, referees
from outcome_attribution.llm import MockLLM, extract_last_json


class FixedLLM:
    """Returns a canned reply and counts calls."""

    def __init__(self, reply: str) -> None:
        self.reply, self.calls = reply, 0

    def complete(self, prompt: str) -> str:
        self.calls += 1
        return self.reply


def msgs(*rows):
    return [ThreadMessage(f"m{i}", date(2026, 3, d), actor, text)
            for i, (d, actor, text) in enumerate(rows)]


THREAD = msgs(
    (2, "client", "Long time no talk."),
    (3, "contact", "Great to hear from you!"),
    (4, "contact", "Could we grab time next week?"),
    (5, "client", "Does Tuesday work? Calendar invite sent."),
    (12, "client", "Proposal attached for the launch film."),
    (15, "contact", "The budget is tight, any discount?"),
)


def test_whole_thread_is_one_llm_call():
    llm = MockLLM()
    classify_thread(THREAD, llm)
    assert llm.calls == 1


def test_path_opens_on_first_reply_and_folds_repeats():
    boxes = classify_thread(THREAD, MockLLM())
    assert [b.key for b in boxes] == ["reply", "scheduling", "sent_proposal",
                                      "asks_for_discount"]
    assert boxes[1].at == "2026-03-04" and boxes[1].at_end == "2026-03-05"


def test_code_enforces_rules_the_model_breaks():
    bad = json.dumps({"phases": [
        {"key": "sent_proposal", "start": 0, "end": 0, "summary": "before any reply"},
        {"key": "made_up_key", "start": 2, "end": 2},
        {"key": "conversation_ended", "start": 2, "end": 2},
        {"key": "meeting_held", "start": 3, "end": 3},
        {"key": "meeting_held", "start": 5, "end": 5},
        {"key": "asks_for_discount", "start": 9, "end": 9},
    ]})
    boxes = classify_thread(THREAD, FixedLLM(bad))
    keys = [b.key for b in boxes]
    assert keys[0] == "reply"
    assert "made_up_key" not in keys and "conversation_ended" not in keys
    assert keys.count("meeting_held") == 1


def test_last_json_object_wins_when_model_reconsiders():
    text = '{"phases": [{"key": "a"}]}\nWait, let me reconsider.\n{"phases": [{"key": "b"}]}'
    assert extract_last_json(text) == {"phases": [{"key": "b"}]}
    assert extract_last_json("no json here") is None


def test_calendar_meeting_is_merged_in_order():
    boxes = [Box("reply", "2026-03-03"), Box("sent_proposal", "2026-03-12")]
    merged = merge_meeting(boxes, date(2026, 3, 8), online=False)
    assert [b.key for b in merged] == ["reply", "offline_meeting", "sent_proposal"]
    assert merge_meeting(merged, date(2026, 3, 9), online=True) == merged


def test_trailing_state_names_who_we_wait_on():
    today = date(2026, 3, 20)
    client_last = apply_trailing_state([Box("reply", "2026-03-03"),
                                        Box("sent_proposal", "2026-03-10")], today)
    assert client_last[-1].key == "pend_contact_reply"
    contact_last = apply_trailing_state([Box("reply", "2026-03-03")], today)
    assert contact_last[-1].key == "pend_client_reply"
    won = apply_trailing_state([Box("reply", "2026-03-03"), Box("deal_won", "2026-03-15")],
                               today)
    assert won[-1].key == "deal_won"


def test_operator_follow_up_later_is_kept():
    boxes = [Box("reply", "2026-03-03"), Box("follow_up_later", "2026-03-05")]
    assert apply_trailing_state(boxes, date(2026, 3, 20))[-1].key == "follow_up_later"


def test_refresh_is_append_only():
    stored = [Box("reply", "2026-03-03", summary="Operator wording", edited=True),
              Box("pend_client_reply", "2026-03-03")]
    rebuilt = [Box("reply", "2026-03-03", summary="Model wording"),
               Box("scheduling", "2026-03-01"),
               Box("sent_proposal", "2026-03-12")]
    merged = append_only_merge(stored, rebuilt, date(2026, 3, 20))
    assert merged[0].summary == "Operator wording" and merged[0].edited
    assert [b.key for b in merged] == ["reply", "sent_proposal", "pend_contact_reply"]


def test_deleted_box_does_not_come_back():
    stored = [Box("reply", "2026-03-03"), Box("sent_proposal", "2026-03-12")]
    rebuilt = [Box("reply", "2026-03-03"), Box("scheduling", "2026-03-05"),
               Box("sent_proposal", "2026-03-12")]
    merged = append_only_merge(stored, rebuilt, date(2026, 3, 20))
    assert "scheduling" not in [b.key for b in merged]


def test_deal_flags_never_credit_the_referrer():
    flags = deal_flags([Box("reply", "d"), Box("refer_external", "d"), Box("deal_won", "d")])
    assert flags == {"proposal": True, "closed": True}


REFERRAL = msgs((2, "client", "Hello again."),
                (3, "contact", "Good to hear from you."),
                (3, "contact", "Not my area, looping in sam@acme.example.com who runs it."))


def test_referee_is_read_from_the_message():
    boxes = classify_thread(REFERRAL, MockLLM())
    assert referees(boxes) == [("sam@acme.example.com", "2026-03-03")]


def test_invented_referee_address_is_dropped():
    reply = json.dumps({"phases": [{"key": "refer_external", "start": 2, "end": 2,
                                    "referee": "ghost@nowhere.example.com"}]})
    boxes = classify_thread(REFERRAL, FixedLLM(reply))
    assert referees(boxes) == []
