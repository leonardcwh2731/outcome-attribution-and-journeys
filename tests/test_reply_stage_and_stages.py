from conftest import reply, send

from outcome_attribution.reply_stage import (
    FOLLOW_UP_1,
    FOLLOW_UP_2,
    INITIAL,
    credit_first_reply,
)
from outcome_attribution.stages import Stage, upgrade


def test_reply_credited_to_latest_send_before_it():
    sends = [send(1), send(15), send(29)]
    assert credit_first_reply(sends, [reply(3)]) == INITIAL
    assert credit_first_reply(sends, [reply(17)]) == FOLLOW_UP_1
    assert credit_first_reply(sends, [reply(30)]) == FOLLOW_UP_2


def test_only_the_first_reply_is_credited():
    sends = [send(1), send(15)]
    assert credit_first_reply(sends, [reply(20), reply(3)]) == INITIAL


def test_same_day_reply_after_send_belongs_to_that_send():
    sends = [send(1), send(15, hour=9)]
    assert credit_first_reply(sends, [reply(15, hour=11)]) == FOLLOW_UP_1


def test_extra_sends_stay_in_last_stage():
    sends = [send(1), send(15), send(29), send(40)]
    assert credit_first_reply(sends, [reply(41)]) == FOLLOW_UP_2


def test_no_replies_means_no_credit():
    assert credit_first_reply([send(1)], []) is None


def test_upgrade_never_lowers():
    assert upgrade(Stage.MEETING, Stage.REPLIED) == Stage.MEETING
    assert upgrade(Stage.REPLIED, Stage.PROPOSAL) == Stage.PROPOSAL


def test_stage_order_matches_the_funnel():
    order = [Stage.SUGGESTED, Stage.REACHED_OUT, Stage.REPLIED, Stage.MEETING,
             Stage.REFERRAL, Stage.PROPOSAL, Stage.CLOSED]
    assert order == sorted(order)
