from conftest import event, mailbox, reply, send

from outcome_attribution.qc import run_qc
from outcome_attribution.stages import Stage


def test_qc_lowers_unsupported_claims(contact):
    stored = {contact.pk: Stage.MEETING}
    fixes = run_qc(mailbox([send(1), reply(2)]), [contact], stored)
    assert stored[contact.pk] == Stage.REPLIED
    assert fixes[0].was == Stage.MEETING and fixes[0].now == Stage.REPLIED


def test_qc_never_raises(contact):
    stored = {contact.pk: Stage.REACHED_OUT}
    fixes = run_qc(mailbox([send(1), reply(2)], [event(3, 8)]), [contact], stored)
    assert fixes == [] and stored[contact.pk] == Stage.REACHED_OUT


def test_qc_leaves_journey_stages_alone_when_contact_replied(contact):
    stored = {contact.pk: Stage.CLOSED}
    assert run_qc(mailbox([send(1), reply(2)]), [contact], stored) == []
    assert stored[contact.pk] == Stage.CLOSED


def test_qc_drops_journey_stage_without_any_reply(contact):
    stored = {contact.pk: Stage.PROPOSAL}
    run_qc(mailbox([send(1, cc=[])]), [contact], stored)
    assert stored[contact.pk] == Stage.REACHED_OUT
