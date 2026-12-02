"""End-to-end demo on synthetic fixtures. No API keys needed.

Walks one client's 14 suggested contacts through: the naive detector vs the strict rules,
the QC pass, two weekly scans with journeys, a client report with arrows, and the audit.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from outcome_attribution.audit import audit
from outcome_attribution.evidence import gather_evidence
from outcome_attribution.llm import MockLLM
from outcome_attribution.mailbox import FixtureMailbox, load_contacts
from outcome_attribution.momentum import MomentumLog
from outcome_attribution.naive import naive_stage
from outcome_attribution.qc import run_qc, strict_ceiling
from outcome_attribution.reply_stage import STAGE_LABELS
from outcome_attribution.scanner import OutcomeScanner
from outcome_attribution.stages import Stage

DATA = Path(__file__).resolve().parents[1] / "data" / "sample"
WEEK_1 = datetime(2026, 3, 12, 18, 0)
WEEK_5 = datetime(2026, 4, 6, 18, 0)


def heading(text: str) -> None:
    print(f"\n== {text} " + "=" * max(0, 70 - len(text)))


def main() -> None:
    mailbox = FixtureMailbox.load(DATA)
    contacts = load_contacts(DATA)
    scenario = {c["pk"]: c["scenario"] for c in json.loads((DATA / "contacts.json").read_text())}
    name = {c.pk: c.name for c in contacts}

    heading("1. Naive mailbox search vs strict evidence (as of week 5)")
    final = mailbox.at(WEEK_5)
    print(f"{'contact':<21}{'scenario':<22}{'naive':<13}strict")
    naive_total = strict_total = 0
    for c in contacts:
        n = naive_stage(final, c)
        s = strict_ceiling(gather_evidence(final, c))
        naive_total += n >= Stage.REPLIED
        strict_total += s >= Stage.REPLIED
        flag = "" if n == s else "  <- over-counted"
        print(f"{name[c.pk]:<21}{scenario[c.pk]:<22}{n.label:<13}{s.label}{flag}")
    print(f"Contacts counted as replied or better: naive {naive_total}, strict {strict_total}")

    heading("2. QC pass on stored outcomes (only lowers, never raises)")
    week1 = mailbox.at(WEEK_1)
    stored = {c.pk: naive_stage(week1, c) for c in contacts}
    for fix in run_qc(week1, contacts, stored):
        print(f"{name[fix.contact_pk]:<21}{fix.was.label:>11} -> {fix.now.label:<12}{fix.reason}")

    llm = MockLLM()
    log = MomentumLog()
    states: dict = {}

    heading("3. Week 1 scan and client report")
    OutcomeScanner(week1, llm, log).scan_all(contacts, states, WEEK_1)
    for line in log.report(WEEK_1).lines():
        print("  " + line)

    won = next(c.pk for c in contacts if scenario[c.pk] == "proposal_won")
    box = next(b for b in states[won].journey if b.key == "shared_estimate")
    box.summary, box.edited = "Shared a 30-45k range for the spring launch film.", True
    print(f"\nOperator edits one box on {name[won]}'s journey: '{box.summary}'")

    heading("4. Week 5 scan: stages, reply credit, momentum arrows")
    calls_before = llm.calls
    OutcomeScanner(final, llm, log).scan_all(contacts, states, WEEK_5)
    print(f"{'contact':<21}{'stage':<12}{'reply credited to':<19}notes")
    for c in contacts:
        st = states[c.pk]
        credit = STAGE_LABELS.get(st.reply_stage or "", "-")
        line = f"{name[c.pk]:<21}{st.stage.label:<12}{credit:<19}{'; '.join(st.notes)}"
        print(line.rstrip())
    print("\nReferrals (credited to the person referred, counted once):")
    for pk, st in states.items():
        if pk.startswith("referee:"):
            print(f"  {pk[len('referee:'):]:<40}{st.stage.label:<10}{'; '.join(st.notes)}")
    rep = log.report(WEEK_5)
    print("\nClient report, week 5:")
    for line in rep.lines():
        print("  " + line)
    print(f"LLM calls this scan: {llm.calls - calls_before} (one per contact with new mail)")

    heading(f"5. Journey for {name[won]} (operator edit kept, new phases appended)")
    for b in states[won].journey:
        span = b.at + (f" to {b.at_end}" if b.at_end else "")
        mark = "  [edited by operator]" if b.edited else ""
        print(f"  {b.label:<25}{b.actor:<8}{span:<25}{b.summary}{mark}")

    heading("6. Momentum audit")
    findings = audit(log)
    print("  clean: every report reconciles" if not findings else findings)
    print("\nA bad backfill now inserts a backdated event straight into the table...")
    log.db.execute(
        "INSERT INTO momentum_event (contact_pk, tile, event_day, detected_at, source) "
        "VALUES ('contact-14', 'replied', '2026-03-05', '2026-03-05T12:00:00', 'backfill')")
    for f in audit(log):
        print(f"  [{f.severity}] {f.code}: {f.message}")
    print("The audit reports. It does not touch the log or the numbers a client already saw.")


if __name__ == "__main__":
    main()
