# Architecture

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart TD
    MB[("Read Gmail")] --> EV
    CAL[("Read Google<br/>Calendar")] --> EV
    C["Suggested<br/>contacts"] --> EV
    EV["Keep only<br/>real proof"]
    EV --> QC["Lower stages<br/>proof can't<br/>support"]
    EV --> RS["Credit reply<br/>to the right<br/>follow-up"]
    EV --> TH["Thread of<br/>sends and<br/>replies"]
    TH -->|"new mail<br/>only"| LLM["Read whole<br/>thread once<br/>(Claude)"]
    LLM --> RULES["Apply the<br/>chart rules"]
    RULES --> MERGE["Add meetings<br/>to the chart"]
    MERGE --> ST["Move stage<br/>up only"]
    RS --> ST
    ST --> LOG[("Add to the<br/>event log<br/>(Supabase)")]
    LOG --> REP["Totals and<br/>arrows since<br/>last report"]
    ST --> REF["Credit the<br/>referred<br/>person"]
    REP --> AUD["Audit only,<br/>never<br/>rewrite"]
```

## Data flow

1. **Keep only real proof.** Every message and event that involves one
   contact is read, and only what the strict rules accept is kept:
   - a **send** is a message from the client, not a draft, with the contact on the **To**
     line (Cc and Bcc never count);
   - a **reply** is a message from the contact, after our first send, that is not a bounce,
     not an auto-reply and not a draft;
   - a **meeting** is a calendar event with the contact, created on or after the suggestion
     and not cancelled. If the contact never replied, a call with guests from 2 or more other
     organisations is someone else's group call and does not count;
   - the **already-talking check** fires if the contact wrote to the client in the 45 days
     before the suggestion. Nothing after that is credited.

   The 45-day window, the 2-organisation group rule, the auto-reply subject markers and the
   bounce senders are the production values.
2. **Lower stages proof can't support.** Runs before a scan. It works out the highest stage
   the proof allows for each stored outcome and only ever lowers it. Raising stages is the
   scan's job.
3. **Credit reply to the right follow-up.** Sends are labelled in order and the first real
   reply goes to the latest send on or before it. Each credited contact lands in exactly one of first
   outreach, follow-up 1 or follow-up 2.
4. **Read whole thread once, then apply the chart rules.** Only when the thread has a message
   we have not seen, the whole thread goes to Claude in one prompt. Code then enforces the
   rules: known phases only, the chart opens on the first reply, repeats fold into one box,
   "ended" only last.
5. **Add meetings to the chart.** Calendar meetings the emails never mention are
   inserted at their date. If a chart already exists, new boxes are added after it; stored
   boxes, including hand edits, are kept as they are. The last box says who we are waiting on.
6. **Move stage up only.** The proof ladder (reached out, replied, meeting) plus deal markers
   from the journey (proposal, closed). Combined with the stored stage so a scan never lowers
   a stage.
7. **Credit the referred person.** The journey box carries the referred person's address
   (kept only if it appears word for word in the contact's message), and that person goes into
   the Referrals stage, matched by email so they are counted once. The referrer keeps their
   own stage.
8. **Add to the event log.** Each reached-out, replied and meeting event is added with the day
   it happened and the time it was detected. A reply or meeting is refused unless that contact
   already has a reached-out event.
9. **Totals and arrows since last report.** Totals count distinct contacts known at report
   time; arrows count contacts first seen since the last report.
10. **Audit only, never rewrite.** Re-checks every stored report against the log and
    lists what it finds. It never edits the log or a report.

## Storage

SQLite (in memory) for the momentum log and reports here. In production the log is a table in
Supabase Postgres with a unique index on (client, contact, event type, event day), written
through `adapters/supabase_momentum.py`. Writers only add rows; the production nightly scan also
removes rows the outcome evidence no longer supports. The scan runs nightly as a scheduled job on DigitalOcean
App Platform (`scripts/nightly_scan.py`).

## External services

| Interface | Mock | Real |
|---|---|---|
| `evidence.Mailbox` | `mailbox.FixtureMailbox` (JSON fixtures) | `adapters/google_workspace.py`: Gmail API + Google Calendar API, Google OAuth verified for restricted scopes (read-only) |
| `llm.LLMClient` | `llm.MockLLM` (keyword rules) | `adapters/claude_sonnet.py`: Anthropic Messages API, Claude Sonnet |
| momentum store | `momentum.MomentumLog` (SQLite) | `adapters/supabase_momentum.py`: Supabase PostgREST |

The mock is always the default. Real adapters are used only when `OUTCOME_ATTRIBUTION_LIVE=1`
and their keys are set, and tests block the network.
