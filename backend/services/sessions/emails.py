"""The group emails' words: a subject, a plain-text body and a simple HTML body for each kind.

Pure: everything comes in as a context dict built by services/sessions/outbox.py, so the words can be tested and
previewed without a database (scripts/email_previews.py). Times are Singapore time without a zone.

Kinds (mapping.EMAIL_KINDS): are_you_going, group_formed, didnt_form, change, join_request, join_approved,
open_to_digest, day_plan_needed. WSK never names the operator itself ("the operator"); the day plan carries the name a
member typed.
"""
from __future__ import annotations

from datetime import datetime
from html import escape

# The sport as the emails say it ("your kayak group"), by the activity's slug; otherwise the activity's own name.
SPORT_NAMES = {"kayak": "Kayak", "sup": "SUP", "windsurf": "Windsurf", "sailing": "Sailing"}

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


# ---------- words for times ----------
def clock(t: datetime) -> str:
    """8:00am, 12:30pm."""
    return f"{(t.hour + 11) % 12 + 1}:{t.minute:02d}{'am' if t.hour < 12 else 'pm'}"


def day(t: datetime) -> str:
    """Sat 9 Jan."""
    return f"{DAYS[t.weekday()]} {t.day} {MONTHS[t.month - 1]}"


def when(t: datetime) -> str:
    """Sat 9 Jan, 8:00am."""
    return f"{day(t)}, {clock(t)}"


def span(a: datetime, b: datetime) -> str:
    """Sat 9 Jan, 8:00–10:00am (or 11:00am–1:00pm)."""
    x, y = clock(a), clock(b)
    return f"{day(a)}, {x[:-2] if x[-2:] == y[-2:] else x}\u2013{y}"


def what(c: dict) -> str:
    """kayak group at Pasir Ris Beach, or kayak expedition (Pulau Ubin via Pulau Ketam) from Pasir Ris Beach."""
    sport = c.get("sport_name", "Kayak").lower()
    if c.get("kind") == "expedition":
        route = f" ({c['route_name']})" if c.get("route_name") else ""
        return f"{sport} expedition{route} from {c['spot_name']}"
    return f"{sport} group at {c['spot_name']}"


def hello(c: dict) -> str:
    return f"Hi {c['first_name']}," if c.get("first_name") else "Hi,"


def plan_line(c: dict) -> str | None:
    """The day plan in one line: "Day plan: Bluefin Rentals. Meet at Carpark E, 9:45am. Say you're with WSK."."""
    p = c.get("plan")
    if not p or not p.get("operator"):
        return None
    meet = f" Meet at {p['meet_at']}" if p.get("meet_at") else ""
    if p.get("meet_time"):
        meet += f"{',' if meet else ' Meet at'} {clock(p['meet_time'])}"
    note = f" {p['note'].rstrip('.')}." if p.get("note") else ""
    return f"Day plan: {p['operator']}.{meet + '.' if meet else ''}{note}"


# ---------- the kinds ----------
def are_you_going(c: dict) -> dict:
    plan = plan_line(c)
    return {
        "subject": f"Are you going? {c.get('sport_name', 'Kayak')}, {when(c['start'])}",
        "lines": [
            hello(c),
            f"Your {what(c)} is on {span(c['start'], c['end'])} ({c['code']}).",
            *([plan] if plan else []),
            "Check the conditions for the day, then tell the group whether you're going.",
            f"Answer by {when(c['cutoff'])}. No answer counts as not going.",
        ],
        "button": ("Answer now", c["link"]),
        "after": ["I'm out has no penalty, and it helps everyone plan."],
    }


def group_formed(c: dict) -> dict:
    lines = [hello(c),
             f"Your {what(c)} is on: {span(c['start'], c['end'])} ({c['code']}). {c['going']} people are going.",
             f"Each person pays the operator directly. Please don't pay for others."]
    plan = plan_line(c)
    if plan:
        lines.append(plan)
    elif c.get("operator_check"):
        lines.append(f"{c['operator_check']} checks with the operator before the day.")
    lines.append("If you can't find the group on the day, the organiser's number is on the group's page.")
    return {
        "subject": f"Your group is on: {when(c['start'])}",
        "lines": lines,
        "button": ("Open the group", c["link"]),
        "after": ["If you can't make it after all, say I can't make it on the group's page so the others know."],
    }


def didnt_form(c: dict) -> dict:
    reason = ("Nobody going could lead, and no guide was booked." if c.get("why") == "no_lead"
              else "Not enough people said they were going by the cut-off.")
    return {
        "subject": f"Not going ahead: {when(c['start'])}",
        "lines": [hello(c),
                  f"Your {what(c)} on {span(c['start'], c['end'])} ({c['code']}) isn't going ahead. {reason}",
                  "Nobody needs to turn up."],
        "button": ("Find or start another group", c["app_url"]),
        "after": [],
    }


def change(c: dict) -> dict:
    """After the roster locked: the organiser cancelled, the Lead left, or there was still no Lead at the start."""
    why = c.get("why")
    if why == "cancelled":
        return {"subject": f"Cancelled: {when(c['start'])}",
                "lines": [hello(c), f"The organiser cancelled your {what(c)} on {span(c['start'], c['end'])} ({c['code']}).",
                          "Nobody needs to turn up."],
                "button": ("Find or start another group", c["app_url"]), "after": []}
    if why == "no_lead":
        return {"subject": f"Not going ahead: {when(c['start'])}",
                "lines": [hello(c), f"Your {what(c)} on {span(c['start'], c['end'])} ({c['code']}) isn't going ahead: "
                          "nobody going could lead, and no guide was booked by the start.", "Nobody needs to turn up."],
                "button": ("Find or start another group", c["app_url"]), "after": []}
    return {"subject": f"Your expedition needs a Lead: {when(c['start'])}",
            "lines": [hello(c), f"The Lead of your {what(c)} on {span(c['start'], c['end'])} ({c['code']}) can't make it.",
                      f"It goes ahead only if someone going at {c.get('lead_level', '2 Star')} or above offers to lead, "
                      "or a guide is booked, before the start. Otherwise it doesn't go ahead."],
            "button": ("Open the group", c["link"]),
            "after": ["Only offer to lead if you hold the level and are happy to lead on the day."]}


def join_request(c: dict) -> dict:
    people = [f"{w['name']} (invited by {w['invited_by']})" if w.get("invited_by") else w["name"] for w in c["waiting"]]
    who = people[0] if len(people) == 1 else ", ".join(people[:-1]) + f" and {people[-1]}"
    verb = "is" if len(people) == 1 else "are"
    return {
        "subject": "Someone is waiting to join your group" if len(people) == 1 else f"{len(people)} people are waiting to join your group",
        "lines": [hello(c),
                  f"{who} {verb} waiting to join your {what(c)} on {when(c['start'])} ({c['code']}).",
                  "Approve or decline on the group's page."],
        "button": ("Open the group", c["link"]),
        "after": ["Requests still waiting when the first person says I'm going lapse."],
    }


def join_approved(c: dict) -> dict:
    return {
        "subject": f"You're in: {when(c['start'])}",
        "lines": [hello(c),
                  f"{c['organiser']} approved you for the {what(c)} on {span(c['start'], c['end'])} ({c['code']}).",
                  f"On {when(c['opens'])} we'll ask whether you're going. Answer by {when(c['cutoff'])}."],
        "button": ("Open the group", c["link"]),
        "after": ["You can leave without any penalty."],
    }


def open_to_digest(c: dict) -> dict:
    n = len(c["groups"])
    return {
        "subject": f"{n} new group{'s' if n != 1 else ''} you're open to",
        "lines": [hello(c), f"{'A new public group fits' if n == 1 else 'New public groups fit'} what you're open to:"],
        "groups": c["groups"],
        "button": None,
        "after": ["You're never added to a group by yourself: open one to join it."],
        "footer": "You get this because of Open to in your account. Pause or remove it there any time.",
    }


def kaki_invite(c: dict) -> dict:
    who = c.get("inviter") or "Someone you've paddled with"
    return {
        "subject": f"{who} invited you: {c.get('sport_name', 'Kayak')}, {when(c['start'])}",
        "lines": [hello(c),
                  f"You've paddled together before. {who} is in a {what(c)} on {span(c['start'], c['end'])}, and invited you.",
                  "Join to see who's going and the details. You can leave any time without any penalty."],
        "button": ("Join", f"{c['link']}&join=1"),
        "after": ["The invitation lasts until the group closes to new people."],
        "footer": "You get this because someone you paddled with on WaterSports Kaki invited you.",
    }


def idea_organised(c: dict) -> dict:
    """To everyone who tapped I'd go on an idea, when someone starts a group from it."""
    idea = c.get("idea") or "an idea you liked"
    who = c.get("organiser") or "Someone"
    return {
        "subject": f"Someone's organising {idea}: {when(c['start'])}",
        "lines": [hello(c),
                  f"You said you'd go to \"{idea}\" on WaterSports Kaki. {who} has started a group: "
                  f"{span(c['start'], c['end'])} at {c.get('spot_name', 'the spot')}.",
                  f"{c.get('joined', 1)} of {c.get('maximum', '?')} places are taken. Join to see who's going; you can leave any time."],
        "button": ("See the group", c["link"]),
        "after": ["Each person rents and pays the operator directly."],
        "footer": "You get this because you tapped I'd go on this idea. Tapping it again on Discover stops these.",
    }


def day_plan_needed(c: dict) -> dict:
    """To whoever checks with the operator (or the organiser), 6 hours before "Are you going?"."""
    need = c.get("missing") or ["plan"]
    lines = [hello(c), f"Your {what(c)} on {span(c['start'], c['end'])} ({c['code']}) asks everyone "
                       f"\"Are you going?\" at {when(c['opens'])}. People decide with the day plan."]
    if "plan" in need:
        lines.append("The day plan isn't posted yet: which operator, and where and when to meet.")
    if "number" in need:
        lines.append("Your number isn't added yet. Only people going see it, once the group is confirmed, "
                     "in case someone can't find the group on the day.")
    return {
        "subject": f"Post the day plan: {c.get('sport_name', 'Kayak')}, {when(c['start'])}",
        "lines": lines,
        "button": ("Open the group", c["link"]),
        "after": ["It takes a minute. Each person still rents and pays the operator directly."],
    }


KINDS = {"idea_organised": idea_organised, "day_plan_needed": day_plan_needed, "kaki_invite": kaki_invite, "are_you_going": are_you_going, "group_formed": group_formed, "didnt_form": didnt_form, "change": change,
         "join_request": join_request, "join_approved": join_approved, "open_to_digest": open_to_digest}
GROUP_FOOTER = ("You get this because you're in a group on WaterSports Kaki. Group emails can't be turned off while "
                "you're in one: leave the group to stop them.")
REQUEST_FOOTER = "You get this because you started this group on WaterSports Kaki."


def render(kind: str, c: dict) -> dict:
    """{subject, text, html} for one email."""
    e = KINDS[kind](c)
    footer = e.get("footer") or (REQUEST_FOOTER if kind == "join_request" else GROUP_FOOTER)
    return {"subject": e["subject"], "text": _text(e, footer), "html": _html(e, footer)}


def _group_line(g: dict) -> str:
    kind = g["route_name"] if g.get("kind") == "expedition" and g.get("route_name") else "Recreational"
    return f"{span(g['start'], g['end'])} · {g['spot_name']} · {kind} · {g['joined']} of {g['maximum']} joined"


def _text(e: dict, footer: str) -> str:
    out = list(e["lines"])
    for g in e.get("groups", []):
        out.append(f"- {_group_line(g)}\n  {g['link']}")
    if e.get("button"):
        out.append(f"{e['button'][0]}: {e['button'][1]}")
    out += e["after"]
    out += ["", "WaterSports Kaki", footer]
    return "\n\n".join(out).replace("\n\n\n\n", "\n\n") + "\n"


def _html(e: dict, footer: str) -> str:
    p = 'style="margin:0 0 14px;font-size:16px;line-height:1.5;color:#0d2c5b"'
    parts = [f"<p {p}>{escape(x)}</p>" for x in e["lines"]]
    for g in e.get("groups", []):
        parts.append(f'<p {p}><a href="{escape(g["link"], quote=True)}" style="color:#1565c0;font-weight:700">'
                     f'{escape(_group_line(g))}</a></p>')
    if e.get("button"):
        label, href = e["button"]
        parts.append(f'<p style="margin:20px 0"><a href="{escape(href, quote=True)}" style="display:inline-block;'
                     f'background:#1565c0;color:#ffffff;font-weight:700;font-size:16px;text-decoration:none;'
                     f'padding:12px 22px;border-radius:12px">{escape(label)}</a></p>')
    parts += [f'<p style="margin:0 0 14px;font-size:14px;line-height:1.5;color:#4b5d7c">{escape(x)}</p>' for x in e["after"]]
    return ('<!DOCTYPE html><html><body style="margin:0;padding:0;background:#f3f6fb">'
            '<div style="max-width:560px;margin:0 auto;padding:24px 20px;font-family:-apple-system,Segoe UI,Roboto,'
            'Helvetica,Arial,sans-serif">'
            '<p style="margin:0 0 18px;font-size:15px;font-weight:800;color:#1565c0">WaterSports Kaki</p>'
            '<div style="background:#ffffff;border:1px solid #dbe3f0;border-radius:16px;padding:22px">'
            + "".join(parts) +
            '</div><p style="margin:16px 4px 0;font-size:12px;line-height:1.5;color:#6b7a93">'
            f'{escape(footer)}</p></div></body></html>')


# ---------- to WaterSports Kaki: a member's report ----------
def render_report(r: dict) -> dict:
    """The email to WSK_REPORTS_TO about one report. r: a row of safety.UNSENT_SQL plus reason_words."""
    from .mapping import to_local
    who = r.get("subject_name") or ("the group" if not r.get("subject_id") else "a member")
    group = r.get("code") or "no group"
    start = to_local(r["starts_at"]) if r.get("starts_at") else None
    lines = [
        ("Reason", r["reason_words"]),
        ("About", f"{r['subject_name']} <{r.get('subject_email') or 'no email'}> · id {r['subject_id']}"
                  if r.get("subject_id") else "The group itself"),
        ("Reports about them", str(r.get("subject_reports") or 0) if r.get("subject_id") else "—"),
        ("Group", f"{group}" + (f" · {when(start)} · {r.get('spot_name') or ''}" if start else "")),
        ("From", f"{r.get('reporter_name') or 'a deleted account'} <{r.get('reporter_email') or 'no email'}>"
                 + (f" · id {r['reporter_id']}" if r.get("reporter_id") else "")),
        ("Also blocked", "yes" if r.get("also_blocked") else "no"),
    ]
    note = r.get("note") or "(no note)"
    subject = f"Report #{r['id']}: {r['reason_words'].split(',')[0]} · {who} · {group}"
    text_ = "\n".join(f"{k}: {v}" for k, v in lines) + f"\n\nTheir words:\n{note}\n\n" \
        + "Reply to this email to write to the person who reported (Reply-To is their address).\n" \
        + f"Details: python moderate.py report {r['id']}\nWhen done: python moderate.py handled {r['id']} \"what you did\"\n"
    rows = "".join(f'<tr><td style="padding:4px 12px 4px 0;color:#4b5d7c;vertical-align:top">{escape(k)}</td>'
                   f'<td style="padding:4px 0;color:#0d2c5b">{escape(v)}</td></tr>' for k, v in lines)
    html = ('<!DOCTYPE html><html><body style="margin:0;padding:20px;font-family:-apple-system,Segoe UI,Roboto,Helvetica,'
            f'Arial,sans-serif;background:#ffffff"><h2 style="margin:0 0 12px;color:#a32020">{escape(subject)}</h2>'
            f'<table style="border-collapse:collapse;font-size:15px">{rows}</table>'
            f'<p style="margin:16px 0 4px;color:#4b5d7c;font-size:14px">Their words:</p>'
            f'<p style="margin:0;padding:12px;background:#f3f6fb;border-radius:10px;white-space:pre-wrap;color:#0d2c5b">{escape(note)}</p>'
            '<p style="margin:16px 0 0;color:#4b5d7c;font-size:13px">Reply to this email to write to the person who '
            f'reported. Details: <code>python moderate.py report {r["id"]}</code></p></body></html>')
    return {"subject": subject, "text": text_, "html": html}
