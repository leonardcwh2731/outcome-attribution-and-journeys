"""Generate the synthetic mailbox, calendar and contacts in data/sample/.

Every person is made up (Faker, fixed seed) and every address is @example.com. Each contact
follows one scenario that exercises a specific attribution rule.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from faker import Faker

OUT = Path(__file__).resolve().parents[1] / "data" / "sample"
CLIENT = "founder@studio.example.com"
COMPANIES = ("acme", "globex", "initech", "hooli", "vandelay", "pied-piper", "soylent",
             "umbrella", "wonka", "tyrell", "cyberdyne", "oceanic", "massive", "contoso")
SUGGESTED = datetime(2026, 3, 2, 9, 0)  # every contact was suggested this morning

fake = Faker()
Faker.seed(2026)

# Each scenario: list of steps (day offset, hour, kind, text). Kinds:
#   send      client -> contact on To          cc     client -> someone else, contact on Cc
#   draft     unsent draft to contact          reply  contact -> client
#   ooo       auto-reply from contact          bounce mail server bounce naming contact
#   prior     contact -> client BEFORE suggestion
#   meet      calendar event (created day, start day offset in text, online flag)
#   standing  recurring meeting created long before the suggestion
SCENARIOS = {
    "replied_initial": [
        (1, 10, "send", "It has been a while. Would love to hear what you are working on."),
        (3, 15, "reply", "Great to hear from you! Things are busy here, a new launch."),
        (4, 9, "send", "Congrats on the launch. Happy to share a few ideas any time."),
    ],
    "replied_follow_up_1": [
        (1, 10, "send", "Saw the news about your team. How are things going?"),
        (15, 10, "send", "Following up in case this got buried."),
        (17, 11, "reply", "Sorry, I was travelling. Yes, let's reconnect soon."),
    ],
    "replied_follow_up_2": [
        (1, 10, "send", "Quick hello after a long time."),
        (15, 10, "send", "Bumping this up."),
        (29, 10, "send", "Last nudge from me, hope all is well."),
        (30, 16, "reply", "Thanks for the persistence, good timing actually."),
    ],
    "cc_only": [
        (2, 11, "cc", "Looping a few people on this industry update."),
    ],
    "draft_only": [
        (2, 11, "draft", "Hi, it has been ages. Coffee soon?"),
    ],
    "out_of_office": [
        (1, 10, "send", "Hope the year is off to a good start."),
        (1, 10, "ooo", "I am away until the 20th with limited access to email."),
    ],
    "bounced": [
        (1, 10, "send", "Long time no talk. Are you still with the team?"),
        (1, 10, "bounce", "Delivery failed: the address was not found."),
    ],
    "meeting": [
        (1, 10, "send", "Would be great to catch up on what you are planning this year."),
        (2, 14, "reply", "Yes! Could we grab time next week?"),
        (3, 9, "meet", "8|online"),
    ],
    "proposal_won": [
        (1, 10, "send", "Your new campaign looks great. Any video needs this spring?"),
        (2, 12, "reply", "Funny you ask, we have a brief coming. Can you share a ballpark?"),
        (3, 10, "send", "Rough range is 30 to 45k depending on scope."),
        (4, 9, "meet", "6|offline"),
        (12, 10, "send", "Proposal attached for the spring launch, quote attached as well."),
        (15, 11, "reply", "Looks good, but the budget is tight. Any discount possible?"),
        (16, 10, "send", "Revised proposal attached with a lighter edit package."),
        (20, 13, "reply", "We're in. Let's do it and kick off next month."),
    ],
    "referral": [
        (1, 10, "send", "Thinking of you, how is the new role?"),
        (4, 9, "reply", "Loving it! Not my budget, but you should talk to my colleague."),
        (4, 10, "reply", "Looping in REFEREE, who runs brand partnerships there."),
    ],
    "proposal_lost": [
        (1, 10, "send", "Any projects on the horizon this quarter?"),
        (2, 10, "reply", "Possibly, we are scoping a product film."),
        (5, 10, "send", "Proposal attached based on what you described."),
        (19, 10, "reply", "Thanks, we decided to go with another vendor this time."),
    ],
    "already_talking": [
        (-20, 10, "prior", "Following up on the invoice from last month."),
        (1, 10, "send", "Circling back on the project we discussed."),
        (2, 11, "reply", "Yes, still on track, will confirm Friday."),
    ],
    "standing_meeting": [
        (1, 10, "send", "Hope all is well, would love to reconnect."),
        (5, 9, "standing", "Monthly industry roundtable"),
    ],
    "silent": [],
}

# Messages that arrive after the first report, to show arrows and append-only journeys.
LATE = {
    "replied_initial": [(25, 9, "reply", "Could we grab time next week to talk about a project?")],
}


def _addr(name: str, company: str = "") -> str:
    first, last = name.lower().split()[:2]
    return f"{first}.{last}@{company or 'other'}.example.com"


def build() -> dict:
    """Build the fixture payload."""
    messages, events, contacts = [], [], []
    for i, (scenario, steps) in enumerate(SCENARIOS.items(), start=1):
        name = f"{fake.first_name()} {fake.last_name()}"
        email = _addr(name, COMPANIES[i - 1])
        pk = f"contact-{i:02d}"
        contacts.append({"pk": pk, "name": name, "emails": [email], "scenario": scenario,
                         "suggested_on": SUGGESTED.date().isoformat()})
        thread = f"t-{i:02d}"
        for j, (day, hour, kind, text) in enumerate(steps + LATE.get(scenario, [])):
            when = (SUGGESTED + timedelta(days=day)).replace(hour=hour)
            mid = f"m-{i:02d}-{j:02d}"
            if kind in ("meet", "standing"):
                events.append(_event(mid, kind, text, email, when))
                continue
            if "REFEREE" in text:
                referee = f"{fake.first_name()} {fake.last_name()}"
                text = text.replace("REFEREE", _addr(referee, "partner-co"))
            messages.append(_message(mid, thread, kind, text, email, when))
    return {"client_email": CLIENT, "messages": messages, "events": events}, contacts


def _message(mid: str, thread: str, kind: str, text: str, email: str, when: datetime) -> dict:
    msg = {"id": mid, "thread_id": thread, "subject": "Catching up", "body": text,
           "sent_at": when.isoformat(), "from": CLIENT, "to": [email], "cc": []}
    if kind in ("reply", "prior", "ooo"):
        msg.update({"from": email, "to": [CLIENT], "subject": "Re: Catching up"})
    if kind == "ooo":
        msg.update({"subject": "Automatic reply: Catching up",
                    "headers": {"Auto-Submitted": "auto-replied"}})
    if kind == "draft":
        msg["labels"] = ["DRAFT"]
    if kind == "cc":
        other = _addr(f"{fake.first_name()} {fake.last_name()}")
        msg.update({"to": [other], "cc": [email], "subject": "Industry update"})
    if kind == "bounce":
        msg.update({"from": "mailer-daemon@studio.example.com", "to": [CLIENT],
                    "subject": "Delivery Status Notification",
                    "body": f"{text} Recipient: {email}"})
    return msg


def _event(eid: str, kind: str, text: str, email: str, created: datetime) -> dict:
    if kind == "standing":
        return {"id": eid, "title": text, "attendees": [CLIENT, email],
                "created_at": (SUGGESTED - timedelta(days=90)).isoformat(),
                "start": created.isoformat(), "online": True}
    offset, mode = text.split("|")
    start = (SUGGESTED + timedelta(days=int(offset))).replace(hour=15)
    return {"id": eid, "title": "Catch up", "attendees": [CLIENT, email],
            "created_at": created.isoformat(), "start": start.isoformat(),
            "online": mode == "online"}


def main() -> None:
    """Write mailbox.json and contacts.json."""
    OUT.mkdir(parents=True, exist_ok=True)
    mailbox, contacts = build()
    (OUT / "mailbox.json").write_text(json.dumps(mailbox, indent=2) + "\n")
    (OUT / "contacts.json").write_text(json.dumps(contacts, indent=2) + "\n")
    print(f"wrote {len(mailbox['messages'])} messages, {len(mailbox['events'])} events, "
          f"{len(contacts)} contacts to {OUT}")


if __name__ == "__main__":
    main()
