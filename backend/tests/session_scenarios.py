"""Grouping scenarios: whole stories run through services/sessions/engine.py.

Each scenario prints a transcript. tests/test_session_scenarios.py compares it, line by line, with the saved one in
tests/scenarios/. A feature that changes any line fails that test until the transcripts are regenerated on purpose:

    bash scripts/update_session_scenarios.sh

and the diff of tests/scenarios/ then shows exactly which behaviour changed. Read a transcript as the story of one
session (or a few), from Wednesday to Saturday, for a session on Saturday 9 January 2027.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from services.sessions.engine import H, World

SAT8 = datetime(2027, 1, 9, 8, 0)


def WED(h, m=0): return datetime(2027, 1, 6, h, m)
def THU(h, m=0): return datetime(2027, 1, 7, h, m)
def FRI(h, m=0): return datetime(2027, 1, 8, h, m)
def SAT(h, m=0): return datetime(2027, 1, 9, h, m)


def people(w, *names, **genders):
    for n in names:
        w.person(n, genders.get(n, ""), {"Ann": 1990, "Ben": 1985, "Cat": 1998, "Dan": 1979}.get(n))


def transcript(title, w, sessions=(), extra=()):
    lines = [f"# {title}", ""]
    lines += [f"{t:%a %H:%M}  {text}" for t, text in w.log]
    last = w.log[-1][0]
    lines.append("")
    for s in sessions:
        lines.append(f"At {last:%a %H:%M}, {s.code}: {s.status(last)}")
    lines += list(extra)
    return "\n".join(lines) + "\n"


def s01_recreational_forms():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat", "Dan", Org="woman", Ann="woman", Ben="man")
    s = w.create(WED(9), "Org", start=SAT8)
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    s.act(WED(12), "Ben", "join", sit_on_top_ok=False, level="star_2")
    s.act(THU(9), "Cat", "join", sit_on_top_ok=True)
    w.tick(FRI(8))
    s.act(FRI(9, 10), "Ann", "going")
    s.act(FRI(10), "Org", "going")
    s.act(FRI(12), "Dan", "join", sit_on_top_ok=True)
    s.act(FRI(20), "Ben", "going")
    s.look(FRI(21), "Ann")
    w.tick(SAT(5))
    s.act(SAT(8, 30), "Ann", "check_in")
    w.tick(SAT(10))
    return transcript("1. A recreational paddle that forms", w, [s])


def s02_timing_edges():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat")
    s = w.create(WED(9), "Org", start=SAT8, minimum=3)
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    s.act(FRI(7, 59), "Ann", "going")
    s.act(FRI(8), "Ann", "going")
    s.act(FRI(9), "Ben", "join", sit_on_top_ok=True)
    s.act(FRI(9, 5), "Ann", "going")
    s.act(FRI(9, 6), "Org", "going")
    s.act(FRI(9, 7), "Ben", "going")
    s.act(SAT(5), "Cat", "join", sit_on_top_ok=True)
    s.act(SAT(5, 1), "Ben", "leave")
    return transcript("2. Timing: no button before the 24-hour mark, too few joined, after the cut-off", w, [s])


def s03_first_goer_leaves():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat")
    s = w.create(WED(9), "Org", start=SAT8)
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    s.act(WED(11), "Ben", "join", sit_on_top_ok=True)
    s.act(FRI(9), "Ann", "going")
    s.act(FRI(9, 30), "Ann", "leave")
    s.act(FRI(10), "Cat", "join", sit_on_top_ok=True)
    s.act(FRI(10, 5), "Org", "reopen")
    s.act(FRI(11), "Org", "going")
    s.act(FRI(13), "Ben", "going")
    w.tick(SAT(5))
    return transcript("3. The first to say I'm going leaves: the lock stays, nobody can fill the place", w, [s])


def s04_removal():
    w = World(); people(w, "Org", "Ann", "Ben", "Eve")
    s = w.create(WED(9), "Org", start=SAT8)
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    s.act(WED(11), "Eve", "join", sit_on_top_ok=True)
    s.act(WED(12), "Org", "remove", "Eve")
    s.act(WED(13), "Eve", "join", sit_on_top_ok=True)
    s.act(WED(14), "Ben", "join", sit_on_top_ok=True)
    s.act(FRI(9), "Ann", "going")
    s.act(FRI(9, 5), "Org", "remove", "Ben")
    s.act(FRI(9, 6), "Org", "going")
    s.look(FRI(10), "Eve")
    w.tick(SAT(5))
    return transcript("4. Removal: silent before the lock, impossible after", w, [s])


def s05_organiser_silent():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat")
    s = w.create(WED(9), "Org", start=SAT8)
    for n, h in (("Ann", 10), ("Ben", 11), ("Cat", 12)):
        s.act(WED(h), n, "join", sit_on_top_ok=True)
    s.act(FRI(9), "Ann", "going")
    s.act(FRI(10), "Ben", "going")
    s.act(FRI(11), "Cat", "going")
    s.look(FRI(12), "Ann")
    s.look(SAT(6), "Ann")
    w.tick(SAT(10))
    return transcript("5. The organiser never answers: the group forms without them", w, [s])


def s06_organiser_out_before_lock():
    w = World(); people(w, "Org", "Ann", "Ben")
    s = w.create(WED(9), "Org", start=SAT8)
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    s.act(WED(11), "Ben", "join", sit_on_top_ok=True)
    s.act(FRI(8, 30), "Org", "out")
    s.act(FRI(9), "Ann", "going")
    return transcript("6. The organiser says I'm out before anyone is going: the session is cancelled, no email", w, [s])


def s07_organiser_out_after_lock():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat")
    s = w.create(WED(9), "Org", start=SAT8)
    for n, h in (("Ann", 10), ("Ben", 11), ("Cat", 12)):
        s.act(WED(h), n, "join", sit_on_top_ok=True)
    s.act(FRI(9), "Ann", "going")
    s.act(FRI(9, 30), "Org", "out")
    s.act(FRI(9, 31), "Org", "cancel")
    s.act(FRI(10), "Ben", "going")
    s.look(FRI(11), "Ben")
    w.tick(SAT(5))
    return transcript("7. The organiser says I'm out after the lock: the group carries on without an organiser", w, [s])


def s08_organiser_cancels_after_lock():
    w = World(); people(w, "Org", "Ann", "Ben")
    s = w.create(WED(9), "Org", start=SAT8)
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    s.act(WED(11), "Ben", "join", sit_on_top_ok=True)
    s.act(FRI(9), "Ann", "going")
    s.act(FRI(9, 30), "Org", "going")
    s.act(FRI(21), "Org", "leave")
    s.act(FRI(21, 1), "Org", "cancel")
    return transcript("8. The organiser cancels after the lock: everyone still in is emailed", w, [s])


def s09_expedition_lead_handover():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat", "Dan")
    s = w.create(WED(9), "Org", start=SAT8, kind="expedition", route="ubin-via-ketam", level_required="star_2",
                 duration=5 * H, minimum=3, level="star_2")
    s.act(WED(10), "Dan", "join", level="star_1")
    s.act(WED(11), "Ann", "join", level="star_3_plus")
    s.act(WED(12), "Ben", "join", level="star_2")
    s.act(WED(13), "Cat", "join", level="star_2")
    s.act(WED(14), "Cat", "check_with_operator")
    s.act(FRI(9), "Ann", "going")
    s.act(FRI(9, 1), "Ann", "lead")
    s.act(FRI(10), "Org", "going")
    s.act(FRI(11), "Ben", "going")
    s.act(FRI(12), "Cat", "going")
    s.act(SAT(6), "Ann", "leave")
    s.act(SAT(7), "Ben", "lead")
    w.tick(SAT(13))
    return transcript("9. Expedition: the level tick, Check with the operator, the Lead leaves and another steps up", w, [s])


def s10_expedition_lead_never_replaced():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat")
    s = w.create(WED(9), "Org", start=SAT8, kind="expedition", route="changi-point", level_required="star_2",
                 duration=4 * H, minimum=3, level="star_2")
    for n, h in (("Ann", 10), ("Ben", 11), ("Cat", 12)):
        s.act(WED(h), n, "join", level="star_2")
    s.act(FRI(9), "Org", "going")
    s.act(FRI(10), "Ann", "going")
    s.act(FRI(11), "Ben", "going")
    s.act(FRI(11, 15), "Cat", "going")
    s.act(FRI(11, 30), "Ann", "lead")
    s.act(SAT(6), "Ann", "out")
    s.look(SAT(6, 5), "Ben")
    w.tick(SAT(8))
    return transcript("10. Expedition: the Lead drops out after the cut-off and nobody steps up", w, [s])


def s11_women_only():
    w = World(); people(w, "Org", "Fay", "Gus", "Hal", "Max", Org="woman", Fay="woman", Gus="man", Max="man")
    bad = w.create(WED(8), "Max", start=SAT8, women_only=True)
    s = w.create(WED(9), "Org", start=SAT8, women_only=True)
    s.act(WED(10), "Fay", "join", sit_on_top_ok=True)
    s.act(WED(11), "Gus", "join", sit_on_top_ok=True)
    s.act(WED(12), "Hal", "join", sit_on_top_ok=True)
    w.people["Fay"].gender = ""
    w.say(WED(13), "Fay clears her gender in My details (she stays: no retrospective ejection)")
    s.act(FRI(9), "Fay", "going")
    s.act(FRI(10), "Org", "going")
    s.look(FRI(11), "Org")
    w.tick(SAT(5))
    return transcript("11. Women only: creating and joining need Female; a later edit doesn't eject", w, [s],
                      [f"Max's session was created: {bad is not None}"])


def s12_reschedule():
    w = World(); people(w, "Org", "Ann")
    s = w.create(WED(9), "Org", start=SAT8)
    old = s.code
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    w.tick(FRI(8))
    s.act(FRI(9), "Org", "reschedule", SAT(10))
    s.act(FRI(9, 30), "Ann", "going", seen_version=1)
    w.tick(FRI(10))
    s.act(FRI(10, 5), "Ann", "going", seen_version=1)
    s.act(FRI(10, 6), "Ann", "going", seen_version=2)
    s.act(FRI(10, 7), "Org", "reschedule", SAT(11))
    return transcript("12. Rescheduling before the lock: a new code, the old one kept, old prompts void", w, [s],
                      [f"Find {old}: {w.find(old)}", f"Find {s.code}: {w.find(s.code)}"])


def s13_locked_below_minimum():
    w = World(); people(w, "Org", "Ann", "Ben")
    s = w.create(WED(9), "Org", start=SAT8, minimum=3)
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    s.act(WED(11), "Ben", "join", sit_on_top_ok=True)
    s.act(FRI(9), "Ann", "going")
    s.act(FRI(15), "Ben", "leave")
    return transcript("13. A locked roster drops below the minimum: it fails at once", w, [s])


def s14_places_held():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat", "Dan", "Eve")
    s = w.create(WED(9), "Org", start=SAT8, maximum=4)
    for n, h in (("Ann", 10), ("Ben", 11), ("Cat", 12), ("Dan", 13), ("Eve", 14)):
        s.act(WED(h), n, "join", sit_on_top_ok=True)
    s.act(FRI(9), "Org", "going")
    s.act(FRI(10), "Ann", "going")
    w.tick(SAT(5))
    return transcript("14. Places held by people who never answer", w, [s])


def s15_late_creation():
    w = World(); people(w, "Org", "Ann", "Bob")
    s = w.create(FRI(20), "Org", start=SAT8)
    s.act(FRI(20, 30), "Ann", "join", sit_on_top_ok=True)
    s.act(FRI(21), "Ann", "going")
    s.act(FRI(21, 5), "Org", "going")
    w.tick(SAT(5))
    late = w.create(SAT(5, 30), "Bob", start=SAT8)
    return transcript("15. Created inside the 24 hours, and too late to create", w, [s],
                      [f"Bob's session was created: {late is not None}"])


def s16_overlaps():
    w = World(); people(w, "Org", "Pat", "Ann")
    a = w.create(WED(9), "Org", start=SAT8)
    b = w.create(WED(9, 30), "Pat", start=SAT(9), spot="Bedok Reservoir")
    a.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    b.act(WED(11), "Ann", "join", sit_on_top_ok=True)
    a.act(WED(12), "Ann", "leave")
    b.act(WED(13), "Ann", "join", sit_on_top_ok=True)
    c = w.create(WED(14), "Org", start=SAT(9, 30), spot="Marina Reservoir")
    return transcript("16. Overlapping sessions: one at a time", w, [a, b], [f"Org's second session was created: {c is not None}"])


def s17_blocks():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat")
    s = w.create(WED(9), "Org", start=SAT8)
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    s.act(WED(11), "Ben", "join", sit_on_top_ok=True)
    w.block(WED(12), "Cat", "Ann")
    s.act(WED(13), "Cat", "join", sit_on_top_ok=True)
    s.act(FRI(9), "Ann", "going")
    w.block(FRI(10), "Ben", "Ann")
    s.act(FRI(10, 5), "Ben", "going")
    w.tick(SAT(5))
    return transcript("17. Block: never in the same group again, but a locked group stays as it is", w, [s])


def s18_open_to():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat", "Dan", "Max", Org="woman", Ann="woman", Max="man")
    w.open(WED(8), "Ann", "kayak", "Pasir Ris", "weekends")
    w.open(WED(8), "Ben", "kayak", "Pasir Ris", "weekends", parts=("pm",))
    w.open(WED(8), "Cat", "kayak", "Bedok Reservoir", "any")
    w.open(WED(8), "Max", "kayak", "Pasir Ris", "weekends")
    w.open(WED(8), "Dan", "kayak", "Pasir Ris", "weekdays")
    a = w.create(WED(9), "Org", start=SAT8)
    b = w.create(WED(9, 30), "Org", start=SAT(14), spot="Pasir Ris", women_only=True)
    c = w.create(WED(10), "Org", start=SAT(16), spot="Pasir Ris", visibility="invite_only")
    a.act(WED(11), "Ann", "join", sit_on_top_ok=True)
    w.send_digests(WED(18))
    w.send_digests(THU(18))
    return transcript("18. Open to: matching Public sessions go into one daily email; nobody is joined", w, [a, b, c])


def s19_checkin_and_kakis():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat")
    s = w.create(WED(9), "Org", start=SAT8)
    for n, h in (("Ann", 10), ("Ben", 11), ("Cat", 12)):
        s.act(WED(h), n, "join", sit_on_top_ok=True)
    for n, h in (("Org", 9), ("Ann", 10), ("Ben", 11)):
        s.act(FRI(h), n, "going")
    s.act(SAT(6, 59), "Ann", "check_in")
    s.act(SAT(7), "Ann", "check_in")
    s.act(SAT(7, 30), "Ben", "check_in")
    s.act(SAT(7, 45), "Cat", "check_in")
    s.act(SAT(9), "Org", "check_in")
    s.act(SAT(9, 5), "Org", "undo_check_in")
    w.tick(SAT(10))
    s.act(SAT(20), "Org", "check_in")
    w.removals.add(("Ben", "Org"))
    w.say(SAT(21), "Ben removes Org from his past kakis (nobody is told)")
    return transcript("19. Check-in and past kakis", w, [s], [
        f"Past kakis of {n}: {', '.join(sorted(w.past_kakis(n))) or 'none'}" for n in ("Org", "Ann", "Ben", "Cat")])


def s20_invite_only():
    w = World(); people(w, "Org", "Ann", "Ben")
    s = w.create(WED(9), "Org", start=SAT8, visibility="invite_only")
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True)
    s.act(WED(11), "Ann", "join", sit_on_top_ok=True, route="link")
    s.act(WED(12), "Ben", "join", sit_on_top_ok=True, route="past_kaki_invite")
    return transcript("20. Invite only: the code names the session, only the link or an invitation lets you in", w, [s],
                      [f"Find {s.code} as a stranger: {w.find(s.code, 'Zed')}",
                       f"Find {s.code} as Ann: {w.find(s.code, 'Ann')}"])


def s21_sweep_and_food():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat")
    s = w.create(WED(9), "Org", start=SAT8, kind="expedition", route="ubin-via-ketam", level_required="star_2",
                 duration=5 * H, minimum=3, level="star_2")
    for n, h in (("Ann", 10), ("Ben", 11), ("Cat", 12)):
        s.act(WED(h), n, "join", level="star_2")
    s.act(WED(13), "Ben", "check_with_operator")
    s.act(WED(14), "Ann", "sweep")
    s.act(FRI(9), "Org", "going")
    s.act(FRI(10), "Ann", "going")
    s.act(FRI(10, 30), "Ann", "food")
    s.act(FRI(11), "Ben", "going")
    s.act(FRI(11, 30), "Cat", "going")
    s.act(FRI(11, 45), "Cat", "food")
    s.act(FRI(13), "Ann", "sweep")
    s.act(FRI(13, 5), "Ann", "lead")
    s.act(FRI(13, 10), "Ann", "sweep")
    s.act(FRI(13, 15), "Cat", "sweep")
    s.act(FRI(14), "Cat", "food", on=False)
    s.act(FRI(15), "Cat", "step_down", "sweep")
    s.act(FRI(15, 30), "Ben", "sweep")
    s.look(FRI(16), "Org")
    return transcript("21. Expedition roles: Sweep (never the Lead), Check with the operator, and the food tick", w, [s],
                      [f"Check with the operator (kayak): {__import__('services.sessions.engine', fromlist=['x']).operator_check('kayak')}",
                       f"Check with the operator (windsurf): {__import__('services.sessions.engine', fromlist=['x']).operator_check('windsurf')}"])


def s22_invite_only_member_links():
    w = World(); people(w, "Org", "Ann", "Ben", "Cat", "Dan", "Eve", "Fay", "Gus", "Zed")
    s = w.create(WED(9), "Org", start=SAT8, visibility="invite_only")
    s.act(WED(10), "Ann", "join", sit_on_top_ok=True, route="member_link", via="Org")      # the organiser's link: in at once
    s.act(WED(11), "Ben", "join", sit_on_top_ok=True, route="member_link", via="Ann")      # a member's link: asks
    s.act(WED(11, 30), "Zed", "join", sit_on_top_ok=True)
    s.act(WED(12), "Cat", "join", sit_on_top_ok=True, route="member_link", via="Ann")
    s.act(WED(12, 30), "Dan", "join", sit_on_top_ok=False, level="star_1", route="member_link", via="Ann")
    s.act(WED(13), "Ben", "join", sit_on_top_ok=True, route="member_link", via="Ann")
    s.act(WED(13, 30), "Eve", "join", sit_on_top_ok=True, route="member_link", via="Ben")   # Ben is only waiting
    s.act(WED(14), "Ann", "approve", "Ben")
    s.act(WED(15), "Org", "approve", "Ben")
    s.act(WED(16), "Cat", "withdraw")
    s.act(WED(16, 30), "Eve", "join", sit_on_top_ok=True, route="member_link", via="Ben")
    s.act(WED(17), "Org", "decline", "Eve")
    s.act(WED(17, 30), "Eve", "join", sit_on_top_ok=True, route="member_link", via="Ben")
    s.act(THU(9), "Org", "approve", "Dan")
    s.act(THU(10), "Fay", "join", sit_on_top_ok=True, route="member_link", via="Dan")
    s.act(THU(11), "Gus", "join", sit_on_top_ok=True, route="member_link", via="Dan")
    s.act(THU(12), "Org", "approve", "Fay")
    s.act(THU(12, 5), "Org", "approve", "Gus")
    s.act(THU(13), "Cat", "join", sit_on_top_ok=True, route="member_link", via="Ann")
    s.act(FRI(9), "Ann", "going")
    s.act(FRI(9, 30), "Org", "approve", "Cat")
    s.act(FRI(10), "Gus", "join", sit_on_top_ok=True, route="member_link", via="Dan")
    s.look(FRI(11), "Org")
    return transcript("22. Invite only, shared by members: ask, approve, decline, withdraw, full, lapse at the lock",
                      w, [s], [f"Find {s.code} as Ben (approved): {w.find(s.code, 'Ben')}",
                               f"Find {s.code} as Eve (declined): {w.find(s.code, 'Eve')}"])


def s23_past_kaki_invites():
    w = World(); people(w, "Org", "Ann", "Ben", "Mei", "Zed", "Cat")
    first = w.create(WED(9), "Org", start=THU(8))                       # last time: Org, Ann, Ben and Mei paddled
    for n in ("Ann", "Ben", "Mei"):
        first.act(WED(10), n, "join", sit_on_top_ok=True)
    for n in ("Org", "Ann", "Ben", "Mei"):
        first.act(WED(11), n, "going")
    for n in ("Org", "Ann", "Ben", "Mei"):
        first.act(THU(8, 10), n, "check_in")
    w.tick(THU(10, 30))
    s = w.create(THU(11), "Org", start=SAT8, visibility="invite_only")
    s.act(THU(11, 30), "Ann", "join", sit_on_top_ok=True, route="link")
    s.act(THU(12), "Org", "invite", "Mei")                               # the organiser's invitation: in at once
    s.act(THU(12, 5), "Ann", "invite", "Ben")                            # a member's: Ben asks, the organiser approves
    s.act(THU(12, 10), "Ann", "invite", "Zed")                           # never paddled together
    s.act(THU(12, 15), "Ann", "invite", "Ben")
    s.act(THU(13), "Mei", "join", sit_on_top_ok=True, route="past_kaki_invite")
    s.act(THU(13, 5), "Ben", "join", sit_on_top_ok=True, route="past_kaki_invite")
    s.act(THU(13, 10), "Cat", "join", sit_on_top_ok=True)
    s.act(THU(14), "Org", "approve", "Ben")
    s.act(FRI(9), "Mei", "going")
    s.act(FRI(9, 5), "Org", "invite", "Ann")
    s.look(FRI(10), "Org")
    return transcript("23. Past kakis: invitations, the organiser's at once, a member's approved, none after the lock",
                      w, [first, s], [f"Org's past kakis: {', '.join(sorted(w.past_kakis('Org')))}",
                                      f"Find {s.code} as Cat: {w.find(s.code, 'Cat')}"])


SCENARIOS = {name: fn for name, fn in sorted(globals().items()) if name.startswith("s") and name[1:3].isdigit()}
