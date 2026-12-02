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
  meeting, referral, proposal, closed) using strict Gmail and Google Calendar evidence.
- **Credits** a referral to the person who was referred, counted once, not to the contact who
  made the introduction.
- **Credits** the first reply to the outreach step that earned it: initial, follow-up 1 or 2.
- **Corrects** inflated stored outcomes with a QC pass that can only lower a stage.
- **Maps** each conversation into ordered phases with one LLM call per thread, and keeps the
  operator's manual edits when new mail arrives.
- **Reports** momentum from an append-only event log, then audits that every number reconciles
  before a client sees it.

## How it works
```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart LR
    M[("Read Gmail<br/>and Google<br/>Calendar")] --> E["Keep only<br/>real proof"]
    E --> Q["Lower stages<br/>proof can't<br/>support"]
    E --> R["Credit reply<br/>to the right<br/>follow-up"]
    E --> J["Map the<br/>journey<br/>(Claude)"]
    R --> S["Move stage<br/>up only"]
    J --> S
    J --> F["Credit the<br/>referred<br/>person"]
    S --> L[("Add to the<br/>event log<br/>(Supabase)")]
    L --> T["Totals and<br/>arrows"]
    T --> A["Audit only,<br/>never<br/>rewrite"]
```

1. **Keep only real proof** (Gmail and Google Calendar, read-only access). Outreach counts only if the client sent a real message with the contact on the
   To line. Drafts never count. A reply must come from the contact after our send and must not
   be an auto-reply or bounce. A calendar meeting counts if it is with the contact, booked after
   the suggestion and not cancelled; if the contact never replied, a call with guests from two
   or more other organisations is someone else's group call and does not count. If the contact had written to the
   client in the 45 days before the suggestion, it is an existing conversation, not a
   reconnection.
2. **Lower stages proof can't support.** Stored outcomes are re-checked against that proof and
   any it cannot support are lowered.
3. **Credit reply to the right follow-up.** The first reply goes to the latest send on or
   before it, so each credited replier sits in exactly one of the three buckets. A reply that
   comes before any recorded send is left uncredited.
4. **Map the journey.** The thread goes to Claude in one prompt; code enforces the structure (known
   phases, one box per real event, start on the first reply). Calendar meetings are merged in.
   Refreshes only append; the last box says who we are waiting on. A referral box carries the
   referred person's address, which must appear word for word in the mail; that person goes into the
   Referrals stage.
5. **Move stage up only, then add to the event log.** A scan never lowers a stage. Events go
   into a log that is only ever added to (a Supabase table in production, a local database
   here). The whole scan runs nightly as a scheduled job on DigitalOcean.
6. **Totals and arrows, then audit.** A report shows totals and arrows since the last report;
   the audit checks that the previous total plus the arrow equals the new total and that
   history has not changed. It reports problems and never rewrites a number.

More in [docs/architecture.md](docs/architecture.md).

## Where this repo simplifies production

- **Stages.** Production tracks more stages (first and second follow-up and bounced as their
  own stages). This repo keeps seven.
- **Replies and meetings.** Production's stage scan counts a genuine reply on or after the
  suggestion date, and also credits a one-to-one calendar meeting booked after the suggestion
  with no client email (if the contact never replied, it must be booked soon after the last
  outreach). The event log still refuses a reply or meeting without an
  outreach event. This repo requires a client send for both.
- **Referrals.** Production finds referrals with a separate Claude Sonnet pass over new mail
  (every name, address and quote checked word for word against the mail), not a journey box.
  Only people who could buy or commission work count, and a referred person is counted even
  before their address is found. This repo keys referrals by an address in a journey box.
- **Journey rules.** Production states "one box per real event" and "ended only last" in the
  prompt; code keeps only known phases, merges calendar meetings and adds the waiting box.
  This repo checks all of them in code.
- **Event log.** Writers only add rows, but production's nightly scan also removes rows the
  outcome evidence no longer supports. The audit fills at most two missing fields from an
  independent record (a send's time, a missing tile) and never changes a number.

## Results in production
Running nightly for every active client of Relationship Digest. Outcome numbers in weekly and monthly client
reports come from this process. It removed false wins caused by Cc'd threads, unsent drafts,
auto-replies and already-live conversations, and operator edits to journeys are no longer lost
on refresh. Client-level figures are kept private.

## Run it in 2 minutes
```bash
pip install -e . && python examples/run_demo.py
```
No API keys needed: Gmail, Google Calendar, Claude and Supabase are replaced by mocks and
synthetic fixtures (`scripts/make_sample_data.py` regenerates them). Real adapters live in
`src/outcome_attribution/adapters/` and switch on only with `OUTCOME_ATTRIBUTION_LIVE=1` plus
the keys in `.env.example`; `scripts/nightly_scan.py` is the scheduled-job entry point. Output on the sample data:

```text

== 1. Naive mailbox search vs strict evidence (as of week 5) =============
contact              scenario              naive        strict
David Shaw           replied_initial       Replied      Replied
William Heath        replied_follow_up_1   Replied      Replied
Curtis Walker        replied_follow_up_2   Replied      Replied
Carolyn Hawkins      cc_only               Reached out  Suggested  <- over-counted
Jessica Tate         draft_only            Reached out  Suggested  <- over-counted
Karen Willis         out_of_office         Replied      Reached out  <- over-counted
John Mendez          bounced               Reached out  Reached out
Daniel Montoya       meeting               Meeting      Meeting
Shannon Briggs       proposal_won          Meeting      Meeting
Gina Shelton         referral              Replied      Replied
Tina Noble           proposal_lost         Replied      Replied
Linda Key            already_talking       Replied      Suggested  <- over-counted
William Jones        standing_meeting      Meeting      Reached out  <- over-counted
Matthew Grant        silent                Suggested    Suggested
Contacts counted as replied or better: naive 10, strict 7

== 2. QC pass on stored outcomes (only lowers, never raises) =============
Carolyn Hawkins      Reached out -> Suggested   no message sent by the client with the contact on To
Jessica Tate         Reached out -> Suggested   no message sent by the client with the contact on To
Karen Willis             Replied -> Reached out no genuine reply (auto-replies and bounces excluded)
Linda Key                Replied -> Suggested   already in a live conversation when suggested
William Jones            Meeting -> Reached out no genuine reply (auto-replies and bounces excluded)

== 3. Week 1 scan and client report ======================================
  Reached out  10  (+10)
  Replied       5  (+5)
  Meetings      2  (+2)

Operator edits one box on Shannon Briggs's journey: 'Shared a 30-45k range for the spring launch film.'

== 4. Week 5 scan: stages, reply credit, momentum arrows =================
contact              stage       reply credited to  notes
David Shaw           Replied     Initial
William Heath        Replied     Follow-up 1
Curtis Walker        Replied     Follow-up 2
Carolyn Hawkins      Suggested   -
Jessica Tate         Suggested   -
Karen Willis         Reached out -
John Mendez          Reached out -                  bounced
Daniel Montoya       Meeting     Initial
Shannon Briggs       Closed      Initial
Gina Shelton         Replied     Initial
Tina Noble           Proposal    Initial
Linda Key            Suggested   -                  live conversation on 2026-02-10: not a reconnection
William Jones        Reached out -
Matthew Grant        Suggested   -

Referrals (credited to the person referred, counted once):
  jason.king@partner-co.example.com       Referral  referred by contact-10 on 2026-03-06

Client report, week 5:
  Reached out  10  (no change)
  Replied       7  (+2)
  Meetings      2  (no change)
LLM calls this scan: 5 (one per contact with new mail)

== 5. Journey for Shannon Briggs (operator edit kept, new phases appended) 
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
- Add a confidence score per journey phase so low-confidence phases are shown for review.
- Let the audit open a ticket with the exact rows behind each finding.

## Stack
Python 3.9+, Gmail API and Google Calendar API (Google OAuth, verified for restricted scopes; read-only Gmail and Calendar), Anthropic Claude Sonnet
(journey classification), Supabase Postgres (append-only momentum log; SQLite in this repo),
DigitalOcean App Platform scheduled job (nightly scan), pytest, ruff, GitHub Actions.
Mocks are the default, so the demo and tests need no keys and no network.
