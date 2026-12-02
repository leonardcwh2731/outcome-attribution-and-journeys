# Architecture

```mermaid
flowchart TD
    MB[(Gmail API<br/>read-only)] --> EV
    CAL[(Google Calendar API<br/>read-only)] --> EV
    C[Suggested contacts] --> EV
    EV["evidence.gather_evidence<br/>To-line sends,<br/>genuine replies,<br/>attributable<br/>meetings,<br/>already-talking gate"]
    EV --> QC["qc.run_qc<br/>lower unsupported<br/>stored stages"]
    EV --> RS["reply_stage<br/>credit first reply<br/>to<br/>initial / follow-up<br/>1 / 2"]
    EV --> TH["thread of sends +<br/>replies"]
    TH -->|new mail only| LLM["journey.classify_thread<br/>ONE Claude Sonnet<br/>call per thread"]
    LLM --> RULES["code rules: known<br/>keys,<br/>open on reply, one<br/>box per phase"]
    RULES --> MERGE["merge calendar<br/>meetings<br/>append-only merge<br/>with stored chart<br/>trailing state: who<br/>we wait on"]
    MERGE --> ST["stage_from_evidence<br/>+ deal flags<br/>upgrade-only"]
    RS --> ST
    ST --> LOG[("momentum_event<br/>append-only log<br/>Supabase Postgres in<br/>prod,<br/>SQLite here")]
    LOG --> REP["report: totals +<br/>arrows<br/>since the last<br/>report"]
    ST --> REF["referrals credited<br/>to the referred<br/>person"]
    REP --> AUD["audit: conservation,<br/>history changed,<br/>orphans<br/>reports, never<br/>rewrites"]
```

## Data flow

1. **Evidence.** `evidence.gather_evidence` reads every message and event that involves one
   contact and keeps only what the strict rules accept:
   - a **send** is a message from the client, not a draft, with the contact on the **To**
     line (Cc and Bcc never count);
   - a **reply** is a message from the contact, after our first send, that is not a bounce,
     not an auto-reply and not a draft;
   - a **meeting** is a calendar event with the contact, created on or after the suggestion
     and not cancelled. If the contact never replied, a call with guests from 2 or more other
     organisations is someone else's group call and does not count;
   - the **already-talking gate** fires if the contact wrote to the client in the 45 days
     before the suggestion. Nothing after that is credited.

   The 45-day window, the 2-organisation group gate, the auto-reply subject markers and the
   bounce senders are the production values.
2. **QC** (`qc.run_qc`) runs before a scan. It recomputes the strict ceiling for each stored
   outcome and only ever lowers it. Upgrades are the scan's job.
3. **Reply stage** (`reply_stage.credit_first_reply`) labels sends in order and credits the
   first genuine reply to the latest send on or before it. Each contact lands in exactly one
   of initial, follow-up 1 or follow-up 2.
4. **Journey** (`journey.classifier`). Only when the thread has a message we have not seen,
   the whole thread goes to the LLM in one prompt. Code then enforces the rules: known phase
   keys, the chart opens on the first reply, repeats fold into one box, "ended" only last.
   Calendar meetings the emails never mention are inserted at their date. If a chart already
   exists, new boxes are appended after it; stored boxes, including operator edits, are kept
   as they are. The last box says who we are waiting on.
5. **Stage** (`scanner.stage_from_evidence`). The evidence ladder (reached out, replied,
   meeting) plus deal flags from the journey (proposal, closed). A referral is credited to the
   person referred: the journey box carries the referee's address (kept only if it appears
   verbatim in the contact's message), and `scan_all` puts that person in the Referrals stage,
   keyed by email so they are counted once. The referrer keeps their own stage. Combined with the
   stored stage through `stages.upgrade`, so a scan never lowers a stage.
6. **Momentum** (`momentum.MomentumLog`). Each reached-out, replied and meeting event is
   appended with the day it happened and the time it was detected. A reply or meeting is
   refused unless that contact already has a reached-out event. A report shows totals of
   distinct contacts known at report time and arrows for contacts first seen since the last
   report.
7. **Audit** (`audit.audit`). Re-checks every stored report against the log and returns
   findings. It never edits the log or a report.

## Storage

SQLite (in memory) for the momentum log and reports here. In production the log is an
append-only table in Supabase Postgres with a unique index, written through
`adapters/supabase_momentum.py`. The scan runs nightly as a scheduled job on DigitalOcean
App Platform (`scripts/nightly_scan.py`).

## External services

| Interface | Mock | Real |
|---|---|---|
| `evidence.Mailbox` | `mailbox.FixtureMailbox` (JSON fixtures) | `adapters/google_workspace.py`: Gmail API + Google Calendar API, read-only scopes |
| `llm.LLMClient` | `llm.MockLLM` (keyword rules) | `adapters/claude_sonnet.py`: Anthropic Messages API, Claude Sonnet |
| momentum store | `momentum.MomentumLog` (SQLite) | `adapters/supabase_momentum.py`: Supabase PostgREST |

The mock is always the default. Real adapters are used only when `OUTCOME_ATTRIBUTION_LIVE=1`
and their keys are set, and tests block the network.
