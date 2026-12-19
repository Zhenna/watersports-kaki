"""
The thunder record's two reports. Run through scripts/thunder_check.sh and scripts/thunder_score.sh, which start it from
backend/ so it reads the same DATABASE_URL as the API.

  check   is the record growing? Rows per day for the last 7 days, and when each part last wrote.
  score   how often MET Norway's thunder symbol was right, by how far ahead it was made, against NEA's lightning within
          20 km. Only hours the lightning feed checked at least 3 times are scored, so a feed outage never counts as quiet.
          NEA's 24-hour forecast is scored the same way, per hour of the half-day it covered, for comparison.

Read-only: it never changes the database.
"""
import sys

from sqlalchemy import text

from core.db import get_session

MIN_POLLS = 3

CHECK_SQL = {
    "Forecast rows by day (SGT)": """
        SELECT (made_at AT TIME ZONE 'Asia/Singapore')::date AS day, count(*), count(DISTINCT spot_id) AS spots
        FROM thunder_forecasts WHERE made_at > now() - interval '7 days' GROUP BY 1 ORDER BY 1""",
    "Lightning hours by day (SGT)": """
        SELECT (hour_start AT TIME ZONE 'Asia/Singapore')::date AS day, count(*), sum(polls) AS checks,
               count(*) FILTER (WHERE strikes > 0) AS hours_with_strikes
        FROM lightning_hours WHERE hour_start > now() - interval '7 days' GROUP BY 1 ORDER BY 1""",
    "Last written (SGT)": """
        SELECT 'forecast' AS part, max(made_at) AT TIME ZONE 'Asia/Singapore' FROM thunder_forecasts
        UNION ALL
        SELECT 'lightning', max(hour_start) AT TIME ZONE 'Asia/Singapore' FROM lightning_hours WHERE polls > 0""",
}

SCORE_SQL = f"""
WITH scored AS (
  SELECT f.lead_hours, f.sky, f.nea_thundery, (l.strikes > 0) AS lightning,
         extract(hour FROM f.target_hour AT TIME ZONE 'Asia/Singapore') AS sgt_hour
  FROM thunder_forecasts f
  JOIN lightning_hours l ON l.spot_id = f.spot_id AND l.hour_start = f.target_hour
  WHERE l.polls >= {MIN_POLLS}
)
SELECT :label AS forecast, lead_hours,
       count(*) AS hours,
       count(*) FILTER (WHERE lightning) AS lightning_hours,
       count(*) FILTER (WHERE said AND lightning) AS hits,
       count(*) FILTER (WHERE NOT said AND lightning) AS misses,
       count(*) FILTER (WHERE said AND NOT lightning) AS false_alarms
FROM (SELECT lead_hours, lightning, sgt_hour, COALESCE(({{said}}), false) AS said FROM scored WHERE {{where}}) s
WHERE sgt_hour BETWEEN :h0 AND :h1
GROUP BY lead_hours ORDER BY lead_hours
"""

VARIANTS = [
    ("MET thunder", "sky = 'thunder'", "true"),
    ("MET showers or thunder", "sky IS NOT NULL", "true"),
    ("NEA half-day names thunder", "nea_thundery", "nea_thundery IS NOT NULL"),
]


def table(title, cols, rows):
    print(f"\n{title}")
    if not rows:
        print("  (nothing yet)")
        return
    widths = [max(len(str(c)), *(len(str(r[i])) for r in rows)) for i, c in enumerate(cols)]
    print("  " + "  ".join(str(c).ljust(w) for c, w in zip(cols, widths)))
    for r in rows:
        print("  " + "  ".join(str(v).ljust(w) for v, w in zip(r, widths)))


def pct(a, b):
    return f"{round(100 * a / b)}%" if b else "-"


def check(db):
    for title, sql in CHECK_SQL.items():
        res = db.execute(text(sql))
        table(title, list(res.keys()), [tuple(r) for r in res.all()])
    print("\nIf a day is missing or 'Last written' is more than an hour old, tell Claude.")


def score(db):
    for span, (h0, h1) in (("9am to 5pm", (9, 16)), ("all hours", (0, 23))):
        rows = []
        for label, said, where in VARIANTS:
            sql = SCORE_SQL.format(said=said, where=where)
            for r in db.execute(text(sql), {"label": label, "h0": h0, "h1": h1}).all():
                _, lead, hours, light, hits, misses, fa = r
                rows.append((label, lead, hours, light, hits, misses, fa,
                             pct(hits, hits + misses), pct(fa, hits + fa)))
        table(f"Thunder forecasts against lightning within 20 km, {span}",
              ["forecast", "hours ahead", "hours", "with lightning", "hits", "misses", "false alarms",
               "caught", "cried wolf"], rows)
    print("\ncaught = share of lightning hours the forecast named. cried wolf = share of named hours with no lightning.")
    print("Paste everything above into the chat.")


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "check"
    if what not in ("check", "score"):
        sys.exit("usage: thunder_report.py check|score")
    with get_session() as db:
        check(db) if what == "check" else score(db)


if __name__ == "__main__":
    main()
