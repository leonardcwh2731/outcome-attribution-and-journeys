"""Entry point for the nightly scheduled job (a DigitalOcean App Platform job in production).

Default: runs on the synthetic fixtures with the mock LLM. With OUTCOME_ATTRIBUTION_LIVE=1 it
uses the real Gmail/Calendar, Claude Sonnet and Supabase adapters (env vars in .env.example).
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from outcome_attribution.audit import audit
from outcome_attribution.llm import default_llm
from outcome_attribution.mailbox import FixtureMailbox, load_contacts
from outcome_attribution.momentum import MomentumLog
from outcome_attribution.qc import run_qc
from outcome_attribution.scanner import OutcomeScanner

DATA = Path(__file__).resolve().parents[1] / "data" / "sample"


def main() -> None:
    """QC first, then scan, then report and audit."""
    live = os.environ.get("OUTCOME_ATTRIBUTION_LIVE") == "1"
    contacts = load_contacts(DATA)
    now = datetime.utcnow() if live else datetime(2026, 4, 6, 18)
    if live:
        from outcome_attribution.adapters.google_workspace import GoogleWorkspaceMailbox

        mailbox = GoogleWorkspaceMailbox(os.environ["CLIENT_EMAIL"])
    else:
        mailbox = FixtureMailbox.load(DATA).at(now)
    log = MomentumLog()
    run_qc(mailbox, contacts, {})
    states = OutcomeScanner(mailbox, default_llm(), log).scan_all(contacts, {}, now)
    report = log.report(now)
    if live:
        from outcome_attribution.adapters.supabase_momentum import SupabaseMomentumStore

        store = SupabaseMomentumStore(mailbox.client_email)
        for pk, tile, day, detected, source in log.db.execute(
                "SELECT contact_pk, tile, event_day, detected_at, source FROM momentum_event"):
            store.append(pk, tile, datetime.fromisoformat(day).date(),
                         datetime.fromisoformat(detected), source)
    print(f"scanned {len(states)} contacts; " + "; ".join(report.lines()))
    print(f"audit findings: {len(audit(log))}")


if __name__ == "__main__":
    main()
