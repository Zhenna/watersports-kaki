"""The rules for group sessions, Phase 2A v5 with the decisions of 24 December 2026. Pure Python: no database.

This is the single place the rules live. The API will load a session from the database into these classes, call one
action, and save the result. The scenario tests (tests/test_session_scenarios.py) run whole stories through it and
compare every line with the transcripts in tests/scenarios/, so a new feature can't change a rule without the diff
showing it.

Times are naive datetimes in Singapore time here. T is a session's start.

  Before T-24h        Gathering. People join (instantly, if allowed). No confirming.
  T-24h to T-3h       "Are you going?" to every member. The first I'm going locks the roster for good: no new joiners,
                      no removals, no reopening. The group is formed once the minimum are going (an expedition also
                      needs a Lead or a guide booked). The organiser doesn't have to go.
  T-3h (cut-off)      Members who never answered are dropped quietly. Not formed by now: Didn't form.
  After the cut-off   Members can still leave. Below the minimum: Didn't form. Lost the Lead: Requirements unmet until
                      someone steps up; still unmet at T: Didn't form.
  End time            A formed session completes. Members who were going and checked in become past kakis.

Invite only: the organiser's link lets people in at once. Any member's own link lets people ask to join: they wait
(state "waiting", not a member yet, holding no place) until the organiser approves (they're in, and get "You're in")
or declines (quiet: Not available). Requests still waiting when the roster locks, or when the session stops, lapse.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import datetime, timedelta

H = timedelta(hours=1)
WSK_MINIMUM = 2
CONFIRM_OPENS = 24 * H
CUTOFF = 3 * H
CHECKIN_OPENS = 1 * H
LEVELS = ("no_cert", "star_1", "star_2", "star_3_plus")
LEVEL_NAMES = {"no_cert": "No cert", "star_1": "1 Star", "star_2": "2 Star", "star_3_plus": "3 Star and above"}
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
JOIN_ROUTES = ("organiser", "listing", "link", "member_link", "code", "past_kaki_invite")
REQUEST_STATES = ("waiting", "declined", "lapsed", "withdrawn")
MAX_INVITES = 10                         # past-kaki invitations per member per session

# What "enough ... for everyone" means for each sport, in "Check with the operator" and the size note.
EQUIPMENT = {
    "kayak": "kayaks",
    "sup": "boards",
    "windsurf": "boards and sails in the right sizes",
    "kitesurfing": "kites and boards in the right sizes",
    "foil": "wings and boards in the right sizes",
    "sailing": "boats",
    "wakeboard": "time on the boat or cable",
    "wakesurf": "time on the boat",
}


def equipment(sport):
    return EQUIPMENT.get(sport, "equipment")


def operator_check(sport):
    """The words of the Check with the operator role, for this sport."""
    return (f"Before the day, checks the operator is open, has enough {equipment(sport)} for everyone, "
            "and lets each member pay for themselves. Please don't pay for others.")


def random_suffixes():
    """An endless supply of random 3-character code endings, from CODE_ALPHABET (no 0, O, 1, I or L)."""
    import secrets
    while True:
        yield "".join(secrets.choice(CODE_ALPHABET) for _ in range(3))


class Refused(Exception):
    """An action that isn't allowed. The message is the reason, for the log; screens show their own wording."""


# ---------------------------------------------------------------------------------------------------------------- people

@dataclass
class Person:
    name: str                            # in the app, the user's id; in the scenarios, a first name
    gender: str = ""                     # woman, man or "" (not specified)
    birth_year: int | None = None
    display: str = ""                    # the display name; screens show short_name(display)


@dataclass
class OpenTo:
    """"I'm open to any kayak at Pasir Ris on weekends": a standing interest. It never joins anyone to anything."""
    person: str
    sport: str
    spot: str
    days: str                            # weekends | weekdays | any
    parts: tuple = ("am", "pm")
    paused: bool = False

    def fits(self, s: "Session") -> bool:
        if self.paused or self.sport != s.sport or self.spot != s.spot:
            return False
        weekend = s.start.weekday() >= 5
        if self.days == "weekends" and not weekend or self.days == "weekdays" and weekend:
            return False
        return ("am" if s.start.hour < 12 else "pm") in self.parts


@dataclass
class Member:
    name: str
    state: str = "joined"                # joined, going, out, left, removed, dropped; a request: waiting, declined,
                                         # lapsed, withdrawn
    level: str | None = None             # expedition: the level ticked; recreational: their level if not sit-on-top
    sit_on_top_ok: bool | None = None
    lead: bool = False
    sweep: bool = False
    checks_with_operator: bool = False
    up_for_food: bool = False
    route: str = "listing"               # organiser, listing, link, member_link, code, past_kaki_invite
    checked_in: bool = False
    invited_by: str | None = None        # member_link: whose link

    @property
    def active(self):
        return self.state in ("joined", "going")


# ------------------------------------------------------------------------------------------------------------ the world

class World:
    """Everyone and every session, with one clock and one outbox. Tests drive it; the app will drive one session."""

    def __init__(self, suffixes=None):
        """suffixes: where the 3 random characters of new codes come from. The scenarios use a fixed list so their
        transcripts never change; the app passes random_suffixes()."""
        self.people: dict[str, Person] = {}
        self.sessions: dict[str, Session] = {}
        self.blocks: set[tuple[str, str]] = set()
        self.removals: set[tuple[str, str]] = set()
        self.open_to: list[OpenTo] = []
        self.log: list[tuple[datetime, str]] = []
        self.outbox: list[tuple[datetime, str, str, str]] = []      # when, kind, to, session code
        self._digest: dict[tuple[str, object], list[str]] = {}
        self.kaki_sets: dict[str, set] = {}      # the app fills this from the database; the scenarios use past_kakis
        self._suffixes = suffixes or itertools.cycle(["K7P", "M4R", "X2D", "Q9H", "B3T", "W6N", "C8J", "Z5F"])

    def __deepcopy__(self, memo):
        """A copy for trying an action (views.can). The code supply is shared, not copied: it's an endless generator."""
        import copy as _copy
        new = World.__new__(World)
        memo[id(self)] = new
        for k, v in self.__dict__.items():
            setattr(new, k, v if k == "_suffixes" else _copy.deepcopy(v, memo))
        return new

    # people
    def person(self, name, gender="", birth_year=None, display=""):
        self.people[name] = Person(name, gender, birth_year, display or name)
        return self.people[name]

    def say(self, when, text):
        self.log.append((when, text))

    def email(self, when, kind, to, session):
        to = sorted(set(to))
        for n in to:
            self.outbox.append((when, kind, n, session.code if session else ""))
        if to:
            self.say(when, f"✉ {kind}{' · ' + session.code if session else ''} → {', '.join(to)}")

    def blocked(self, a, b):
        return (a, b) in self.blocks or (b, a) in self.blocks

    def block(self, when, a, b):
        self.blocks.add((a, b))
        self.say(when, f"{a} blocks {b} (nobody is told)")

    def next_code(self, sport, start):
        return f"{sport.upper()}-{start:%m%d-%H%M}-{next(self._suffixes)}"

    # open-to
    def open(self, when, person, sport, spot, days, parts=("am", "pm")):
        o = OpenTo(person, sport, spot, days, tuple(parts))
        self.open_to.append(o)
        self.say(when, f"{person} is open to any {sport} at {spot} on {days} ({'/'.join(parts)})")
        return o

    def offer(self, when, s: "Session"):
        """A new or moved Public session: queue it for everyone open to it, for their daily email."""
        if s.visibility != "public":
            return
        for o in self.open_to:
            p = o.person
            if not o.fits(s) or p in s.members or self.blocked(p, s.organiser):
                continue
            if s.women_only and self.people[p].gender != "woman":
                continue
            day = when.date()
            if s.code not in self._digest.setdefault((p, day), []):
                self._digest[(p, day)].append(s.code)
                self.say(when, f"{s.code} fits {p}'s open-to → today's email")

    def send_digests(self, when):
        """Once a day: one email per person, listing that day's new sessions that fit."""
        for (p, day), codes in sorted(self._digest.items()):
            if day == when.date() and codes:
                live = [c for c in codes if self.find_session(c) and self.find_session(c).stage == "open"
                        and p not in self.find_session(c).members]
                if live:
                    self.outbox.append((when, "Sessions you're open to", p, ",".join(live)))
                    self.say(when, f"✉ Sessions you're open to → {p}: {', '.join(live)}")
                codes.clear()

    # sessions
    def find_session(self, code):
        for s in self.sessions.values():
            if code in s.codes:
                return s
        return None

    def find(self, code, viewer=None):
        """What Find a session shows for a code."""
        s = self.find_session(code)
        if not s:
            return "Not found"
        if s.visibility == "invite_only" and (viewer not in s.members or not s.members[viewer].active):
            return "Not available"
        cur = s.code
        if code != cur:
            return f"Opens the session · moved to {s.start:%a %H:%M} · new code {cur}"
        return "Opens the session"

    def overlaps(self, who, start, end, skip=None):
        for s in self.sessions.values():
            if s is skip or s.stage != "open":
                continue
            m = s.members.get(who)
            if m and m.active and start < s.end and s.start < end:
                return s
        return None

    def create(self, when, organiser, *, sport="kayak", spot="Pasir Ris", start, kind="recreational", route=None,
               level_required=None, duration=2 * H, minimum=2, maximum=5, operator_max=None, visibility="public",
               women_only=False, level=None, sit_on_top_ok=True):
        self.tick(when)
        if when >= start - CUTOFF:
            self.say(when, f"✗ {organiser} create {sport} {start:%a %H:%M}: refused — at or after that time's cut-off")
            return None
        if women_only and self.people[organiser].gender != "woman":
            self.say(when, f"✗ {organiser} create women-only: refused — My details doesn't say Female")
            return None
        if kind == "expedition" and (level is None or LEVELS.index(level) < LEVELS.index(level_required)):
            self.say(when, f"✗ {organiser} create expedition: refused — needs the tick 'I hold {LEVEL_NAMES[level_required]} or above'")
            return None
        if self.overlaps(organiser, start, start + duration):
            self.say(when, f"✗ {organiser} create {start:%a %H:%M}: refused — overlaps a session they're in")
            return None
        lo = max(WSK_MINIMUM, minimum)
        hi = min(maximum, operator_max) if operator_max else maximum
        if hi < lo:
            self.say(when, f"✗ {organiser} create: refused — maximum {hi} is below the minimum {lo}")
            return None
        s = Session(self, organiser=organiser, sport=sport, spot=spot, start=start, duration=duration, kind=kind,
                    route=route, level_required=level_required, minimum=lo, maximum=hi, visibility=visibility,
                    women_only=women_only, created_at=when)
        s.codes.append(self.next_code(sport, start))
        self.sessions[s.code] = s
        s.members[organiser] = Member(organiser, level=level, sit_on_top_ok=sit_on_top_ok, route="organiser")
        extras = [kind if kind == "recreational" else f"expedition {route} ({LEVEL_NAMES[level_required]})",
                  f"min {lo}, max {hi}", visibility.replace("_", " ")]
        if women_only:
            extras.append("women only")
        self.say(when, f"{organiser} creates {s.code}: {', '.join(extras)}")
        s.tick(when)
        self.offer(when, s)
        return s

    def tick(self, when):
        for s in list(self.sessions.values()):
            s.tick(when)

    def kakis_of(self, who):
        return self.kaki_sets[who] if who in self.kaki_sets else self.past_kakis(who)

    def past_kakis(self, who):
        """People who were going and checked in with `who` at a completed session, minus Remove and Block."""
        out = set()
        for s in self.sessions.values():
            if s.stage != "completed" or not s.members.get(who) or not s.members[who].checked_in:
                continue
            for n, m in s.members.items():
                if n != who and m.checked_in and m.state == "going":
                    out.add(n)
        return {n for n in out if (who, n) not in self.removals and (n, who) not in self.removals
                and not self.blocked(who, n)}


# ---------------------------------------------------------------------------------------------------------- one session

@dataclass(eq=False)
class Session:
    world: World
    organiser: str
    sport: str
    spot: str
    start: datetime
    duration: timedelta
    kind: str
    route: str | None
    level_required: str | None
    minimum: int
    maximum: int
    visibility: str
    women_only: bool
    guide_booked: bool = False
    registration_open: bool = True
    locked_at: datetime | None = None
    stage: str = "open"                  # open, didnt_form, cancelled, completed
    cutoff_done: bool = False
    organiser_out: bool = False
    schedule_version: int = 1
    changed_at: datetime | None = None
    created_at: datetime | None = None
    members: dict = field(default_factory=dict)
    codes: list = field(default_factory=list)
    prompted: set = field(default_factory=set)
    announced: set = field(default_factory=set)
    invitations: dict = field(default_factory=dict)   # invited person → who invited them (past kakis)

    # time
    @property
    def code(self): return self.codes[-1]
    @property
    def opens(self): return self.start - CONFIRM_OPENS
    @property
    def cutoff(self): return self.start - CUTOFF
    @property
    def end(self): return self.start + self.duration

    def say(self, when, text): self.world.say(when, text)
    def email(self, when, kind, to): self.world.email(when, kind, to, self)

    def active(self): return {n: m for n, m in self.members.items() if m.active}
    def going(self): return {n: m for n, m in self.members.items() if m.state == "going"}

    def lead_ok(self):
        return self.kind != "expedition" or self.guide_booked or any(m.lead for m in self.going().values())

    def formed(self):
        return self.stage == "open" and len(self.going()) >= self.minimum and self.lead_ok()

    def status(self, when):
        if self.stage == "cancelled": return "Cancelled"
        if self.stage == "didnt_form": return "Didn't form"
        if self.stage == "completed": return "Completed"
        if len(self.going()) >= self.minimum:
            return "Group formed" if self.lead_ok() else "Requirements unmet"
        return "Gathering" if when < self.opens and not self.locked_at else "Confirming"

    def organiser_line(self):
        if self.organiser_out or (self.cutoff_done and self.members[self.organiser].state != "going"):
            return "The organiser isn't going. The group goes ahead without them."
        return ""

    def is_organiser(self, who):
        return who == self.organiser and not self.organiser_out and self.members[who].active

    # the clock
    def tick(self, when):
        if self.stage == "open" and self.opens <= when < self.cutoff:
            todo = set(self.active()) - self.prompted
            if todo:
                # the job runs at the 24-hour mark, or at creation or a reschedule inside the window
                stamp = max(t for t in (self.opens, self.changed_at, self.created_at) if t)
                self.email(stamp, "Are you going?", todo)
                self.prompted |= todo
        if self.stage == "open" and when >= self.cutoff and not self.cutoff_done:
            self.cutoff_done = True
            self.registration_open = False
            for n, m in self.active().items():
                if m.state == "joined":
                    m.state = "dropped"
                    self.say(self.cutoff, f"{n}: no answer by the cut-off → dropped quietly")
            if self.formed():
                self.say(self.cutoff, f"Cut-off: Group formed stands ({len(self.going())} going)")
            else:
                self.fail(self.cutoff, "Didn't form", self.why_not(), notify=set(self.members) - self.gone())
        if self.stage == "open" and when >= self.start and not self.formed():
            self.fail(self.start, "Didn't form", "still no Lead or guide at the start", notify=set(self.going()))
        if self.stage == "open" and when >= self.end:
            self.stage = "completed"
            self.say(self.end, f"End time: Completed ({', '.join(sorted(n for n, m in self.going().items() if m.checked_in)) or 'nobody'} checked in)")

    def lapse_requests(self, when, why):
        """Requests still waiting lapse: at the lock, or when the session stops. Quiet: no email."""
        waiting = sorted(n for n, m in self.members.items() if m.state == "waiting")
        for n in waiting:
            self.members[n].state = "lapsed"
        if waiting:
            self.say(when, f"{', '.join(waiting)}: request lapsed ({why})")

    def gone(self):
        return {n for n, m in self.members.items() if m.state in ("removed", "left", "out")}

    def fail(self, when, label, why, notify):
        self.stage = "didnt_form"
        self.say(when, f"{label} ({why})")
        self.lapse_requests(when, "didn't form")
        self.email(when, "Didn't form" if label == "Didn't form" and when <= self.cutoff else "Change to your session", notify)

    def why_not(self):
        bits = []
        if len(self.going()) < self.minimum:
            bits.append(f"{len(self.going())} going, minimum {self.minimum}")
        if not self.lead_ok():
            bits.append("no Lead or guide")
        return "; ".join(bits)

    def after_loss(self, when):
        """Someone left a locked or formed session: check what still holds."""
        if self.stage != "open" or not self.locked_at:
            return
        pool = self.going() if self.cutoff_done else self.active()
        if len(pool) < self.minimum:
            self.fail(when, "Didn't form", f"only {len(pool)} left on a locked roster, minimum {self.minimum}",
                      notify=set(self.active()))

    def announce_formed(self, when):
        if self.formed():
            fresh = set(self.going()) - self.announced
            if fresh:
                self.email(when, "Group formed", fresh)
                self.announced |= fresh

    # actions
    def act(self, when, who, action, *args, **kw):
        self.world.tick(when)
        try:
            getattr(self, "_" + action)(when, who, *args, **kw)
        except Refused as e:
            extra = f" {args[0]}" if args and isinstance(args[0], str) else ""
            self.say(when, f"✗ {who} {action.replace('_', ' ')}{extra}: refused — {e}")
        self.world.tick(when)

    def _join(self, when, who, *, level=None, sit_on_top_ok=None, route="listing", via=None):
        """Join, or for an invite-only session through a member's own link (route member_link, via that member),
        ask to join: the organiser approves or declines."""
        p = self.world.people[who]
        if self.stage != "open": raise Refused("Not available (session closed)")
        if who in self.members and self.members[who].state != "withdrawn":
            m = self.members[who]
            if m.state == "waiting": raise Refused("already asked; waiting for the organiser")
            raise Refused("Not available (removed earlier)" if m.state == "removed" else
                          "Not available (request declined or lapsed)" if m.state in REQUEST_STATES else
                          "already a member or left")
        asking = False
        if route == "member_link":
            sharer = self.members.get(via)
            if not sharer or not sharer.active: raise Refused("Not available (that link no longer works)")
            if via == self.organiser and not self.organiser_out:
                route = "link"                     # the organiser's own link: in at once
            elif self.visibility == "invite_only":
                asking = True
        if route == "past_kaki_invite":
            via = self.invitations.get(who, via)
            inviter = self.members.get(via) if via else None
            if inviter is not None and not inviter.active: raise Refused("Not available (that invitation no longer works)")
            if self.visibility == "invite_only" and via and not (via == self.organiser and not self.organiser_out):
                asking = True                      # a member's invitation: the organiser approves
        if self.visibility == "invite_only" and route not in ("link", "member_link", "past_kaki_invite"):
            raise Refused("Not available (invite only)")
        if when >= self.cutoff: raise Refused("Not available (after the cut-off)")
        if self.locked_at: raise Refused("Not available (roster locked by the first I'm going)")
        if not self.registration_open: raise Refused("Not available (registration closed)")
        if self.women_only and p.gender != "woman": raise Refused("Not available (women only; My details isn't Female)")
        if any(self.world.blocked(who, n) for n in self.active()): raise Refused("Not available (a block)")
        if len(self.active()) >= self.maximum: raise Refused("Full")
        if self.world.overlaps(who, self.start, self.end, skip=self): raise Refused("overlaps a session they're in")
        if self.kind == "expedition":
            if level is None or LEVELS.index(level) < LEVELS.index(self.level_required):
                raise Refused(f"needs the tick 'I hold {LEVEL_NAMES[self.level_required]} or above'")
        elif sit_on_top_ok is None:
            raise Refused("answer 'Happy to paddle a sit-on-top kayak?' first")
        said = (f"ticks {LEVEL_NAMES[level]}" if self.kind == "expedition" else
                "sit-on-top is fine" if sit_on_top_ok else f"not sit-on-top, {LEVEL_NAMES[level]}")
        if asking:
            self.members[who] = Member(who, state="waiting", level=level, sit_on_top_ok=sit_on_top_ok, route=route,
                                       invited_by=via)
            self.say(when, f"{who} asks to join via {via}'s {'invitation' if route == 'past_kaki_invite' else 'link'} ({said})"
                     " · waiting for the organiser")
            self.email(when, "Someone is waiting to join", {self.organiser})
            return
        self.members[who] = Member(who, level=level, sit_on_top_ok=sit_on_top_ok, route=route,
                                   invited_by=via if route in ("member_link", "past_kaki_invite") else None)
        self.say(when, f"{who} joins via {route} ({said}) · {len(self.active())}/{self.maximum}")
        if self.opens <= when < self.cutoff:
            self.email(when, "Are you going?", {who})
            self.prompted.add(who)

    def _going(self, when, who, *, seen_version=None):
        if self.stage != "open": raise Refused("session closed")
        if when < self.opens: raise Refused("no button before the 24-hour mark")
        if when >= self.cutoff: raise Refused("after the cut-off")
        m = self.members.get(who)
        if not m or m.state != "joined": raise Refused("not a member waiting to answer")
        if seen_version is not None and seen_version != self.schedule_version:
            raise Refused("the details changed since that page or email; shown again for fresh consent")
        if not self.locked_at and len(self.active()) < self.minimum:
            raise Refused(f"only {len(self.active())} joined, minimum {self.minimum}")
        m.state = "going"
        first = self.locked_at is None
        if first:
            self.locked_at = when
            self.registration_open = False
        self.say(when, f"{who}: I'm going{' → roster LOCKED' if first else ''} ({len(self.going())} going of {len(self.active())})")
        if first:
            self.lapse_requests(when, "the roster locked")
        self.announce_formed(when)

    def _out(self, when, who):
        """I'm out. For the organiser before the lock it cancels the session; after the lock they just leave."""
        if self.stage != "open": raise Refused("session closed")
        m = self.members.get(who)
        if not m or not m.active: raise Refused("not in the session")
        if who == self.organiser and not self.organiser_out:
            if not self.locked_at:
                self.say(when, f"{who} (organiser): I'm out before anyone is going → cancels the session")
                return self._cancel(when, who)
            m.state, m.lead, m.sweep, m.checks_with_operator = "out", False, False, False
            self.organiser_out = True
            self.say(when, f"{who} (organiser): I'm out → the group carries on without an organiser")
            self.after_loss(when)
            return
        was_lead = m.lead
        m.state, m.lead, m.sweep, m.checks_with_operator = "out", False, False, False
        self.say(when, f"{who}: I'm out{' (was the Lead)' if was_lead else ''}")
        self.lost_lead(when, was_lead)
        self.after_loss(when)

    def _leave(self, when, who):
        if self.stage != "open": raise Refused("session closed")
        if who == self.organiser and not self.organiser_out:
            raise Refused("the organiser uses I'm out or Cancel session")
        m = self.members.get(who)
        if not m or not m.active: raise Refused("not in the session")
        was_lead = m.lead
        m.state, m.lead, m.sweep, m.checks_with_operator = "left", False, False, False
        self.say(when, f"{who} leaves{' (was the Lead)' if was_lead else ''}")
        self.lost_lead(when, was_lead)
        self.after_loss(when)

    def lost_lead(self, when, was_lead):
        if was_lead and self.stage == "open" and not self.lead_ok() and len(self.going()) >= self.minimum:
            self.say(when, "Lead lost → Requirements unmet until another member at the level offers")
            self.email(when, "Change to your session", set(self.going()))

    def _remove(self, when, who, target):
        if not self.is_organiser(who): raise Refused("only the organiser")
        if self.locked_at: raise Refused("the roster is locked; nobody can be removed")
        m = self.members.get(target)
        if not m or m.state != "joined" or target == who: raise Refused("not removable")
        m.state = "removed"
        self.say(when, f"{target} removed by the organiser (no email; sees Not available)")

    def _lead(self, when, who):
        if self.kind != "expedition": raise Refused("not an expedition")
        m = self.members.get(who)
        if not m or m.state != "going": raise Refused("only a member who is going can lead")
        if LEVELS.index(m.level) < LEVELS.index("star_2"): raise Refused("leading needs 2 Star or above")
        for o in self.members.values():
            o.lead = False
        m.lead = True
        note = ""
        if m.sweep:
            m.sweep = False
            note = " (no longer Sweep: the Lead and the Sweep are different people)"
        self.say(when, f"{who}: I'll lead{note}")
        self.announce_formed(when)
        if self.cutoff_done and self.formed():
            self.say(when, "Requirements met again")

    def _check_with_operator(self, when, who):
        m = self.members.get(who)
        if not m or not m.active: raise Refused("not in the session")
        for o in self.members.values():
            o.checks_with_operator = False
        m.checks_with_operator = True
        self.say(when, f"{who}: I'll check with the operator")

    def _sweep(self, when, who):
        """Optional, expeditions only: paddles at the back. A member who is going, never the Lead."""
        if self.kind != "expedition": raise Refused("Sweep is for expeditions")
        if self.stage != "open": raise Refused("session closed")
        m = self.members.get(who)
        if not m or m.state != "going": raise Refused("only a member who is going can sweep")
        if m.lead: raise Refused("the Lead can't also be the Sweep")
        for o in self.members.values():
            o.sweep = False
        m.sweep = True
        self.say(when, f"{who}: I'll sweep")

    def _step_down(self, when, who, role):
        m = self.members.get(who)
        attr = {"lead": "lead", "sweep": "sweep", "operator": "checks_with_operator"}[role]
        if not m or not getattr(m, attr): raise Refused(f"not the {role}")
        setattr(m, attr, False)
        self.say(when, f"{who} steps down as {role}")
        if role == "lead":
            self.lost_lead(when, True)

    def _food(self, when, who, on=True):
        """Up for food or drinks after. Members see only the count."""
        m = self.members.get(who)
        if not m or not m.active: raise Refused("not in the session")
        m.up_for_food = on
        self.say(when, f"{who} {'is' if on else 'is no longer'} up for food after")

    def _guide_booked(self, when, who):
        if not self.is_organiser(who): raise Refused("only the organiser")
        self.guide_booked = True
        self.say(when, "Guide booked (as reported by the organiser)")
        self.announce_formed(when)

    def _invite(self, when, who, target):
        """Invite a past kaki (checked in with you at a group that went ahead). They get an email; joining is theirs."""
        me = self.members.get(who)
        if not me or not me.active: raise Refused("only members")
        if self.stage != "open" or self.locked_at or when >= self.cutoff or not self.registration_open:
            raise Refused("closed to new people")
        if target not in self.world.kakis_of(who): raise Refused("not someone you've paddled with")
        if target in self.invitations: raise Refused("already invited")
        if target in self.members and self.members[target].state != "withdrawn": raise Refused("already in it, or was")
        if self.women_only and self.world.people[target].gender != "woman": raise Refused("women only")
        if any(self.world.blocked(target, n) for n in self.active()): raise Refused("a block")
        if sum(1 for v in self.invitations.values() if v == who) >= MAX_INVITES: raise Refused(f"{MAX_INVITES} invitations at most")
        self.invitations[target] = who
        self.say(when, f"{who} invites {target} (paddled together before)")
        self.email(when, "You're invited", {target})

    def _approve(self, when, who, target):
        if not self.is_organiser(who): raise Refused("only the organiser")
        m = self.members.get(target)
        if not m or m.state != "waiting": raise Refused("no request waiting")
        if self.stage != "open" or self.locked_at or when >= self.cutoff: raise Refused("closed to new people")
        p = self.world.people[target]
        if self.women_only and p.gender != "woman": raise Refused("women only; their My details isn't Female")
        if any(self.world.blocked(target, n) for n in self.active()): raise Refused("a block")
        if len(self.active()) >= self.maximum: raise Refused("Full")
        if self.world.overlaps(target, self.start, self.end, skip=self): raise Refused("they're in an overlapping session")
        m.state = "joined"
        self.say(when, f"{who} approves {target} · {len(self.active())}/{self.maximum}")
        self.email(when, "You're in", {target})
        if self.opens <= when < self.cutoff:
            self.email(when, "Are you going?", {target})
            self.prompted.add(target)

    def _decline(self, when, who, target):
        if not self.is_organiser(who): raise Refused("only the organiser")
        m = self.members.get(target)
        if not m or m.state != "waiting": raise Refused("no request waiting")
        m.state = "declined"
        self.say(when, f"{who} declines {target} (quiet: they see Not available)")

    def _withdraw(self, when, who):
        m = self.members.get(who)
        if not m or m.state != "waiting": raise Refused("no request waiting")
        m.state = "withdrawn"
        self.say(when, f"{who} withdraws the request")

    def _close(self, when, who):
        if not self.is_organiser(who) or self.locked_at: raise Refused("not after the lock")
        self.registration_open = False
        self.say(when, "registration closed by the organiser")

    def _reopen(self, when, who):
        if not self.is_organiser(who) or self.locked_at or when >= self.cutoff: raise Refused("not after the lock or cut-off")
        self.registration_open = True
        self.say(when, "registration reopened")

    def _reschedule(self, when, who, new_start):
        if not self.is_organiser(who): raise Refused("only the organiser")
        if self.locked_at: raise Refused("locked: cancel and start a new session")
        if when >= new_start - CUTOFF: raise Refused("the new time is at or past its own cut-off")
        for n in self.active():
            clash = self.world.overlaps(n, new_start, new_start + self.duration, skip=self)
            if clash: raise Refused(f"{n} would overlap {clash.code}")
        old = self.code
        self.start = new_start
        self.schedule_version += 1
        self.changed_at = when
        self.prompted = set()
        self.codes.append(self.world.next_code(self.sport, new_start))
        self.world.sessions[self.code] = self
        self.say(when, f"rescheduled to {new_start:%a %H:%M}: {old} marked rescheduled → {self.code}; old prompts void")
        self.tick(when)
        self.world.offer(when, self)

    def _cancel(self, when, who):
        if not self.is_organiser(who): raise Refused("only the organiser, while they're in")
        if self.stage != "open": raise Refused("already closed")
        self.stage = "cancelled"
        self.say(when, "Cancelled by the organiser")
        self.lapse_requests(when, "cancelled")
        if self.locked_at:
            self.email(when, "Change to your session", set(self.active()) - {who})
        else:
            self.say(when, "(before the lock: shown on the session page only, no email)")

    def _check_in(self, when, who):
        m = self.members.get(who)
        if not m or m.state != "going": raise Refused("only members who are going")
        if self.stage not in ("open", "completed") or not (self.formed() or self.stage == "completed"):
            raise Refused("the session didn't form")
        midnight = datetime.combine(self.start.date() + timedelta(days=1), datetime.min.time())
        if not (self.start - CHECKIN_OPENS <= when < midnight): raise Refused("outside 1 hour before to midnight")
        m.checked_in = True
        self.say(when, f"{who} checks in")

    def _undo_check_in(self, when, who):
        m = self.members.get(who)
        midnight = datetime.combine(self.start.date() + timedelta(days=1), datetime.min.time())
        if not m or not m.checked_in or when >= midnight: raise Refused("nothing to undo, or past midnight")
        m.checked_in = False
        self.say(when, f"{who} undoes the check-in")

    def look(self, when, viewer):
        self.world.tick(when)
        self.say(when, f"{viewer} sees: {self.view(when, viewer)}")

    def view(self, when, viewer):
        """What a member sees at the top of the session page (totals only, never anyone's own gender or age)."""
        if viewer not in self.members or not self.members[viewer].active and self.stage == "open":
            return "Not available"
        act = self.active() if self.stage == "open" else {n: m for n, m in self.members.items() if m.state == "going"}
        people = [self.world.people[n] for n in act]
        g = {"woman": 0, "man": 0, "": 0}
        for p in people:
            g[p.gender] += 1
        ages = {}
        for p in people:
            band = f"{(when.year - p.birth_year) // 10 * 10}s" if p.birth_year else "not specified"
            ages[band] = ages.get(band, 0) + 1
        lv = {}
        for n in act:
            m = self.members[n]
            key = LEVEL_NAMES[m.level] if m.level else "not specified"
            lv[key] = lv.get(key, 0) + 1
        bits = [self.status(when), f"{len(self.going())} going of {len(act)}"]
        bits.append(f"{g['woman']} female, {g['man']} male, {g['']} not specified")
        bits.append(" · ".join(f"{k}: {v}" for k, v in sorted(ages.items())))
        bits.append(" · ".join(f"{v} × {k}" for k, v in sorted(lv.items())))
        food = sum(1 for n in act if self.members[n].up_for_food)
        if food:
            bits.append(f"{food} up for food after")
        roles = [f"{label}: {n}" for label, attr in (("Lead", "lead"), ("Sweep", "sweep"),
                                                      ("Checks with operator", "checks_with_operator"))
                 for n, m in self.members.items() if m.active and getattr(m, attr)]
        if roles:
            bits.append(", ".join(roles))
        line = self.organiser_line()
        return " | ".join(bits) + (f" | {line}" if line else "")
