# Changelog

Lessons from running this in production, anonymised.

## 2026-11-19: Already-talking gate
A contact who had written to the client weeks before being suggested later replied and met,
and both showed up as wins of the suggestion. Added a gate: if the contact wrote in the 45
days before the suggestion, nothing after it is credited.

## 2026-09-14: Momentum audit
Every number on the momentum tiles is now re-checked before a client sees it: previous total
plus arrow must equal the new total, and past reports must still match the log. The audit
reports problems and never rewrites the log, because a corrected number the client already
read is worse than a flagged one.

## 2026-08-19: Momentum from an event log
Arrows were re-derived from date columns at report time and sometimes disagreed with the
totals beside them. Events are now appended at detection and both totals and arrows count the
same rows. A reply or meeting is refused unless the contact already has an outreach event.

## 2026-07-22: Journey refresh became append-only
An automatic refresh re-classified the whole thread and replaced the chart, silently wiping
the operator's manual edits. Automatic refreshes now only append new phases; a full rebuild
is a separate action that asks for confirmation.

## 2026-07-22: Calendar meetings in the journey
The journey was built from email only, so a meeting booked in the calendar with no email
about it vanished from the chart. Attributable calendar meetings are now inserted as boxes
at their date.

## 2026-07-20: Reply-stage attribution
The system knew the client sent up to three emails but not which one the contact answered.
The first reply is now credited to the latest send on or before it, so each contact counts
in exactly one of initial, follow-up 1 or follow-up 2.

## 2026-06-24: Real To line only, drafts never count
One contact merely Cc'd on someone else's thread was credited as outreach, and a half-written
draft that was never sent was credited too. Outreach now requires a sent message from the
client with the contact on the real To line.
