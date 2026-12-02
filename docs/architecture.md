# Architecture

```mermaid
flowchart TD
    MB[(Client mailbox<br/>read-only)] --> EV
    CAL[(Client calendar<br/>read-only)] --> EV
    C[Suggested contacts] --> EV
    EV[evidence.gather_evidence<br/>To-line sends, genuine replies,<br/>attributable meetings,<br/>already-talking gate]
    EV --> QC[qc.run_qc<br/>lower unsupported stored stages]
    EV --> RS[reply_stage<br/>credit first reply to<br/>initial / follow-up 1 / 2]
    EV --> TH[thread of sends + replies]
    TH -->|new mail only| LLM[journey.classify_thread<br/>ONE LLM call per thread]
    LLM --> RULES[code rules: known keys,<br/>open on reply, one box per phase]
    RULES --> MERGE[merge calendar meetings<br/>append-only merge with stored chart<br/>trailing state: who we wait on]
    MERGE --> ST[stage_from_evidence + deal flags<br/>upgrade-only]
    RS --> ST
    ST --> LOG[(momentum_event<br/>append-only SQLite log)]
    LOG --> REP[report: totals + arrows<br/>since the last report]
    REP --> AUD[audit: conservation,<br/>history changed, orphans<br/>reports, never rewrites]
```

## Data flow

1. **Evidence.** `evidence.gather_evidence` reads every message and event that involves one
   contact and keeps only what the strict rules accept:
   - a **send** is a message from the client, not a draft, with the contact on the **To**
     line (Cc and Bcc never count);
   - a **reply** is a message from the contact, after our first send, that is not a bounce,
     not an auto-reply and not a draft;
   - a **meeting** is a calendar event with the contact, created on or after the suggestion,
     not cancelled, and not a large group call;
   - the **already-talking gate** fires if the contact wrote to the client in the 45 days
     before the suggestion (example value). Nothing after that is credited.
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
   meeting) plus deal flags from the journey (referral, proposal, closed). Combined with the
   stored stage through `stages.upgrade`, so a scan never lowers a stage.
6. **Momentum** (`momentum.MomentumLog`). Each reached-out, replied and meeting event is
   appended with the day it happened and the time it was detected. A reply or meeting is
   refused unless that contact already has a reached-out event. A report shows totals of
   distinct contacts known at report time and arrows for contacts first seen since the last
   report.
7. **Audit** (`audit.audit`). Re-checks every stored report against the log and returns
   findings. It never edits the log or a report.

## Storage

SQLite (in memory by default) for the momentum log and reports. Contact state is a plain
dataclass; in production it lives in Postgres.

## External services

| Interface | Mock | Real |
|---|---|---|
| `evidence.Mailbox` | `mailbox.FixtureMailbox` (JSON fixtures) | Gmail + Calendar, read-only scopes |
| `llm.LLMClient` | `llm.MockLLM` (keyword rules) | `llm.AnthropicLLM` if `ANTHROPIC_API_KEY` is set |
