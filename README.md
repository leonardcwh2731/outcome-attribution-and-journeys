# Outcome attribution and journeys: show which suggested contacts led to replies, meetings and deals, with numbers that reconcile

> Part of Relationship Digest, a system I built and run in production for B2B creative agencies. See the [hub repo](https://github.com/leonardcwh2731/relationship-digest).

## The problem
Agency founders got a daily list of dormant contacts to reconnect with, but could not see which
of those suggestions turned into replies, meetings, proposals and closed deals. A naive mailbox
search made it worse: it counted people merely copied on a thread, unsent drafts, out-of-office
replies and conversations that were already live, so the wins looked bigger than they were.
A single "replied" label also hid how each relationship actually unfolded.

## What this does
- **Attributes** each suggested contact to an ordered stage (suggested, reached out, replied,
  meeting, referral, proposal, closed) using strict mailbox and calendar evidence.
- **Credits** the first reply to the outreach step that earned it: initial, follow-up 1 or 2.
- **Corrects** inflated stored outcomes with a QC pass that can only lower a stage.
- **Maps** each conversation into ordered phases with one LLM call per thread, and keeps the
  operator's manual edits when new mail arrives.
- **Reports** momentum from an append-only event log, then audits that every number reconciles
  before a client sees it.

## How it works
```mermaid
flowchart LR
    M[(Mailbox +<br/>calendar)] --> E[Strict evidence<br/>To line, no drafts,<br/>no auto-replies,<br/>already-talking gate]
    E --> Q[QC<br/>down-only]
    E --> R[Reply-stage<br/>credit]
    E --> J[Journey<br/>1 LLM call/thread<br/>append-only]
    R --> S[Stage<br/>upgrade-only]
    J --> S
    S --> L[(Append-only<br/>event log)]
    L --> T[Totals + arrows]
    T --> A[Audit<br/>reports, never rewrites]
```

1. **Evidence.** Outreach counts only if the client sent a real message with the contact on the
   To line. Drafts never count. A reply must come from the contact after our send and must not
   be an auto-reply or bounce. A calendar meeting counts if it is with the contact, booked after
   the suggestion, not cancelled and not a big group call. If the contact had written to the
   client in the 45 days before the suggestion, it is an existing conversation, not a
   reconnection.
2. **QC** re-checks stored outcomes against that evidence and lowers any it cannot support.
3. **Reply stage.** The first reply goes to the latest send on or before it, so the three
   follow-up buckets add up to the number of people who replied.
4. **Journey.** The thread goes to the LLM in one prompt; code enforces the structure (known
   phases, one box per real event, start on the first reply). Calendar meetings are merged in.
   Refreshes only append; the last box says who we are waiting on.
5. **Momentum.** Events go into an append-only log. A report shows totals and arrows since the
   last report; the audit checks `previous total + arrow == new total` and that history has
   not changed.

More in [docs/architecture.md](docs/architecture.md).

## Results in production
Running for every client of Relationship Digest. Outcome numbers in weekly and monthly client
reports come from this process. It removed false wins caused by Cc'd threads, unsent drafts,
auto-replies and already-live conversations, and operator edits to journeys are no longer lost
on refresh. Client-level figures are kept private.

## Run it in 2 minutes
```bash
pip install -e . && python examples/run_demo.py
```
No API keys needed: the mailbox, calendar and LLM are mocked with synthetic fixtures
(`scripts/make_sample_data.py` regenerates them). Output on the sample data:

```text

== 1. Naive mailbox search vs strict evidence (as of week 5) =============
contact              scenario              naive        strict
David Shaw           replied_initial       Replied      Replied
William Heath        replied_follow_up_1   Replied      Replied
Curtis Walker        replied_follow_up_2   Replied      Replied
Carolyn Hawkins      cc_only               Reached out  Suggested  <- over-counted
Kayla Potter         draft_only            Reached out  Suggested  <- over-counted
Brenda Allen         out_of_office         Replied      Reached out  <- over-counted
Christina Rodriguez  bounced               Reached out  Reached out
Lisa Cole            meeting               Meeting      Meeting
Lisa Jennings        proposal_won          Meeting      Meeting
Erin Clark           referral              Replied      Replied
John Whitney         proposal_lost         Replied      Replied
Sarah Trujillo       already_talking       Replied      Suggested  <- over-counted
Yvonne Palmer        standing_meeting      Meeting      Reached out  <- over-counted
Charles Peterson     silent                Suggested    Suggested
Contacts counted as replied or better: naive 10, strict 7

== 2. QC pass on stored outcomes (only lowers, never raises) =============
Carolyn Hawkins      Reached out -> Suggested   no message sent by the client with the contact on To
Kayla Potter         Reached out -> Suggested   no message sent by the client with the contact on To
Brenda Allen             Replied -> Reached out no genuine reply (auto-replies and bounces excluded)
Sarah Trujillo           Replied -> Suggested   already in a live conversation when suggested
Yvonne Palmer            Meeting -> Reached out no genuine reply (auto-replies and bounces excluded)

== 3. Week 1 scan and client report ======================================
  Reached out  10  (+10)
  Replied       5  (+5)
  Meetings      2  (+2)

Operator edits one box on Lisa Jennings's journey: 'Shared a 30-45k range for the spring launch film.'

== 4. Week 5 scan: stages, reply credit, momentum arrows =================
contact              stage       reply credited to  notes
David Shaw           Replied     Initial
William Heath        Replied     Follow-up 1
Curtis Walker        Replied     Follow-up 2
Carolyn Hawkins      Suggested   -
Kayla Potter         Suggested   -
Brenda Allen         Reached out -
Christina Rodriguez  Reached out -                  bounced
Lisa Cole            Meeting     Initial
Lisa Jennings        Closed      Initial
Erin Clark           Referral    Initial
John Whitney         Proposal    Initial
Sarah Trujillo       Suggested   -                  live conversation on 2026-02-10: not a reconnection
Yvonne Palmer        Reached out -
Charles Peterson     Suggested   -

Client report, week 5:
  Reached out  10  (no change)
  Replied       7  (+2)
  Meetings      2  (no change)
LLM calls this scan: 5 (one per contact with new mail)

== 5. Journey for Lisa Jennings (operator edit kept, new phases appended) 
  Replied to outreach      contact 2026-03-04               Funny you ask, we have a brief coming. Can you share a ballpark.
  Shared a rough estimate  client  2026-03-05               Shared a 30-45k range for the spring launch film.  [edited by operator]
  In-person meeting        mutual  2026-03-08               Meeting held (from the calendar).
  Sent a proposal          client  2026-03-14               Proposal attached for the spring launch, quote attached as well.
  Asked for a discount     contact 2026-03-17               Looks good, but the budget is tight. Any discount possible.
  Sent a revised proposal  client  2026-03-18               Revised proposal attached with a lighter edit package.
  Closed won               contact 2026-03-22               We're in. Let's do it and kick off next month.

== 6. Momentum audit =====================================================
  clean: every report reconciles

A bad backfill now inserts a backdated event straight into the table...
  [error] history_changed: replied at 2026-03-12: client saw 5, log now says 6
  [error] history_changed: replied at 2026-04-06: client saw 7, log now says 8
  [error] orphan_outcome: contact-14 has a replied event but no reached-out event
The audit reports. It does not touch the log or the numbers a client already saw.
```

## Design decisions
- **Strict evidence over mailbox search**: under-count rather than over-count, because a fake
  win costs client trust. [More](docs/decisions.md#1-strict-evidence-over-mailbox-search)
- **Whole-thread classification, append-only refresh**: one LLM call with full context avoids
  duplicate phases; operator edits are never overwritten.
  [More](docs/decisions.md#3-whole-thread-classification-in-one-call)
- **Event log plus audit**: totals and arrows count the same rows, and the audit reports
  problems instead of quietly fixing a number a client already read.
  [More](docs/decisions.md#5-an-event-log-not-a-re-derivation)

## What I'd do next
- Attribute meetings booked straight from a scheduling link, with no prior email.
- Add a confidence score per journey phase so low-confidence phases are shown for review.
- Let the audit open a ticket with the exact rows behind each finding.

## Stack
Python 3.9+, SQLite, Gmail and Calendar APIs (mocked here), Anthropic Claude (optional; a
deterministic mock is the default), pytest, ruff.
