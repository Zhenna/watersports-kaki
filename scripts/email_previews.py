"""Write every group email, with made-up details, as HTML files to look at in a browser.

    cd backend && python ../scripts/email_previews.py /tmp/wsk-emails
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from services.sessions import emails  # noqa: E402

SAT8 = datetime(2027, 1, 9, 8, 0)
BASE = {"first_name": "Ann", "app_url": "https://www.watersportskaki.sg/app/", "code": "KAYAK-0109-0800-K7P",
        "start": SAT8, "end": SAT8 + timedelta(hours=2), "opens": SAT8 - timedelta(hours=24),
        "cutoff": SAT8 - timedelta(hours=3), "kind": "recreational", "sport_name": "Kayak",
        "spot_name": "Pasir Ris Beach (Carpark E)", "route_name": None,
        "link": "https://www.watersportskaki.sg/app/?group=KAYAK-0109-0800-K7P", "going": 4, "organiser": "Zhenna L.",
        "operator_check": "Ben K.", "waiting": [{"name": "Dan L.", "invited_by": "Ben K."}]}
EXPEDITION = {**BASE, "kind": "expedition", "route_name": "Pulau Ubin via Pulau Ketam", "end": SAT8 + timedelta(hours=5)}
GROUPS = [{"code": "KAYAK-0109-0800-K7P", "start": SAT8, "end": SAT8 + timedelta(hours=2), "spot_name": "Pasir Ris Beach (Carpark E)",
           "kind": "recreational", "joined": 3, "maximum": 5, "link": BASE["link"]},
          {"code": "KAYAK-0110-0900-M4R", "start": datetime(2027, 1, 10, 9), "end": datetime(2027, 1, 10, 14),
           "spot_name": "Pasir Ris Beach (Carpark E)", "kind": "expedition", "route_name": "Pulau Ubin via Pulau Ketam",
           "joined": 2, "maximum": 5, "link": "https://www.watersportskaki.sg/app/?group=KAYAK-0110-0900-M4R"}]
CASES = [
    ("1 are you going", "are_you_going", BASE),
    ("2 group formed", "group_formed", BASE),
    ("3 didnt form", "didnt_form", {**BASE, "why": "not_enough"}),
    ("4 change cancelled", "change", {**BASE, "why": "cancelled"}),
    ("5 change lead lost", "change", {**EXPEDITION, "why": "lead_lost"}),
    ("6 someone waiting", "join_request", BASE),
    ("7 you are in", "join_approved", BASE),
    ("8 open to digest", "open_to_digest", {**BASE, "groups": GROUPS}),
]


def main(out: str) -> None:
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    for name, kind, ctx in CASES:
        m = emails.render(kind, ctx)
        (folder / f"{name}.html").write_text(m["html"].replace("<body", f"<body data-subject=\"{m['subject']}\"", 1))
        (folder / f"{name}.txt").write_text(f"Subject: {m['subject']}\n\n{m['text']}")
    print(f"wrote {len(CASES)} emails to {folder}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/wsk-emails")
