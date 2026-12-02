# Changelog

Lessons from running this in production, anonymised.

## 2026-10-24: Referrals credited to the person referred
The contact who made an introduction used to sit in the Referrals stage. Now the referred
person does, keyed by email so they are counted once, and the referrer keeps their own stage.

## 2026-11-19: Already-talking gate
A contact who had written to the client weeks before being suggested later replied and met,
and both showed up as wins of the suggestion. Added a gate: if the contact wrote in the 45
days before the suggestion, nothing after it is credited.

## 2026-09-14: Momentum from an event log, then an audit
Arrows were re-derived from date columns at report time and sometimes disagreed with the
totals beside them. From 2026-08-19 events are appended at detection and both totals and
arrows count the same rows; a reply or meeting is refused unless the contact already has an
outreach event. On 2026-09-14 an audit was added: previous total plus arrow must equal the new
total and past reports must still match the log. It never rewrites a number (it may only fill
a missing send time or tile from an independent record), because a corrected number the client
already read is worse than a flagged one.

## 2026-07-23: Journey refresh became append-only
An automatic refresh re-classified the whole thread and replaced the chart, silently wiping
the operator's manual edits. Automatic refreshes now only append new phases; a full rebuild
is a separate action that asks for confirmation.

## 2026-10-06: Group calls are not reconnections
A contact who never replied but was on a group call with guests from several other
organisations had been credited with a meeting. When there is no reply, a call with guests
from two or more other organisations no longer counts.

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
