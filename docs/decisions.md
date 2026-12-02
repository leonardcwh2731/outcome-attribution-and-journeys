# Design decisions

## 1. Strict evidence over mailbox search
A mailbox search like `from:x OR to:x` matches Cc, drafts, auto-replies and bounces. It is
cheap and it over-counts, and an over-count is the worst error here because the client reads
it as a win. The rules require the client's real To line, exclude drafts and automated mail,
and require a calendar event to be new and small.
**Trade-off:** some real wins are missed (a reply sent from an address we do not hold, a
reconnection that happened by phone). We accept under-counting: a missing win can be added
later, a fake one damages trust.

## 2. Upgrade-only scans, down-only QC
The scan may only add progress and QC may only remove it. Keeping the two directions in two
places makes each easy to reason about and prevents one bad run from both inflating and
deflating the same contact.
**Trade-off:** a genuinely wrong upgrade waits for the next QC run to be corrected.

## 3. Whole-thread classification in one call
Classifying message by message, each against only the last box, drifted: duplicate meeting
boxes for one lunch, the same proposal three times, an "ended" box in the middle. One prompt
over the whole thread gives the model the context to say "this is one event". Code still
enforces the structural rules (known keys, open on the reply, one box per real event).
**Trade-off:** longer prompts and a stronger model. Mitigated by calling only when new mail
arrived, so a quiet contact costs nothing.

## 4. Append-only refresh, explicit rebuild
After a chart exists the operator owns it. Automatic refreshes only append boxes newer than
the last stored one. A full rebuild is a separate, deliberate action (not in this demo).
**Trade-off:** if the model improves, old charts do not benefit automatically.

## 5. An event log, not a re-derivation
Arrows ("+2 replied since last report") used to be re-derived from date columns at report
time, and the arrow and the total came from two different calculations that could disagree.
Now every event is appended once, when detected, and both the total and the arrow count rows
in the same table. The audit checks `previous total + arrow == new total` and that past
reports still match the log.
**Trade-off:** the audit only reports. A human decides the fix, because a client may already
have read the number.

## 6. Replies and meetings need our outreach first
A reply or meeting with no client send before it is not attributed, both in the stage model
and in the momentum log. Otherwise a contact who simply wrote in would count as a win for
the suggestion.
**Trade-off:** a meeting the contact booked straight from a calendar link, with no email from
the client, is not counted in this version. Production's stage scan does credit such a one-to-one
booking (within 30 days of the last outreach when there was no reply); its event log still
requires an outreach event first.

## 7. A referral belongs to the person referred
When a contact introduces the client to someone else, the referred person sits in the
Referrals stage and the contact who made the introduction keeps their own stage. Crediting
the referrer made one introduction look like a deal stage for the wrong person, and two
contacts introducing the same person counted twice. Referees are keyed by email, so each
person is counted once, and the address must appear verbatim in the contact's message.
**Trade-off:** a referral made by name only, with no address in the mail, is not credited
here until the address is known. Production counts that person as soon as the referral is found
and fills in the address later.
