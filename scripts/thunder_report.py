"""
The thunder and wind record's reports. Run through scripts/thunder_check.sh and scripts/thunder_score.sh, which start it from
backend/ so it reads the same DATABASE_URL as the API.

  check   is the record growing? Rows per day for the last 7 days, and when each part last wrote.
  score   how often MET Norway's thunder symbol was right, by how far ahead it was made, against NEA's lightning within
          20 km. Only hours the lightning feed checked at least 3 times are scored, so a feed outage never counts as quiet.
          NEA's 24-hour forecast is scored the same way, per hour of the half-day it covered, for comparison.
  wind    MET Norway's wind for each hour against the station wind measured in that hour (the average of the readings),
          by how far ahead the forecast was made and by spot. Sensor readings, if any, are listed separately.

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
        SELECT 'forecast' AS part, to_char(max(made_at) AT TIME ZONE 'Asia/Singapore', 'YYYY-MM-DD HH24:MI') AS last_written
        FROM thunder_forecasts
        UNION ALL
        SELECT 'lightning', to_char(max(hour_start) AT TIME ZONE 'Asia/Singapore', 'YYYY-MM-DD HH24:MI') FROM lightning_hours WHERE polls > 0
        UNION ALL
        SELECT 'station wind', to_char(max(observed_at) AT TIME ZONE 'Asia/Singapore', 'YYYY-MM-DD HH24:MI') FROM wind_observations
        WHERE source = 'nea_station'""",
    "Station wind readings by day (SGT)": """
        SELECT (observed_at AT TIME ZONE 'Asia/Singapore')::date AS day, count(*), count(DISTINCT spot_id) AS spots
        FROM wind_observations WHERE source = 'nea_station' AND observed_at > now() - interval '7 days' GROUP BY 1 ORDER BY 1""",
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


WIND_SQL = """
WITH measured AS (
  SELECT spot_id, date_trunc('hour', observed_at) AS hour, avg(kn) AS kn, count(*) AS readings
  FROM wind_observations WHERE source = :source GROUP BY 1, 2
), pairs AS (
  SELECT f.lead_hours, s.name AS spot, f.kn AS forecast, m.kn AS measured
  FROM thunder_forecasts f
  JOIN measured m ON m.spot_id = f.spot_id AND m.hour = f.target_hour
  JOIN spots s ON s.id = f.spot_id
  WHERE f.kn IS NOT NULL AND m.readings >= :min_readings
)
SELECT {group}, count(*) AS hours,
       round(avg(forecast)::numeric, 1) AS forecast_kn, round(avg(measured)::numeric, 1) AS measured_kn,
       round(avg(forecast - measured)::numeric, 1) AS forecast_minus_measured,
       round(avg(abs(forecast - measured))::numeric, 1) AS typical_gap,
       round(100.0 * avg(CASE WHEN abs(forecast - measured) <= 2 THEN 1 ELSE 0 END)) AS within_2kn_pct
FROM pairs {where} GROUP BY {group} ORDER BY {group}
"""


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


def wind(db):
    for source, min_readings, label in (("nea_station", 3, "stations"), ("sensor", 1, "your sensor")):
        for group, where, title in (("lead_hours", "", "by hours ahead"), ("spot", "WHERE lead_hours = 1", "by spot, 1 hour ahead")):
            res = db.execute(text(WIND_SQL.format(group=group, where=where)), {"source": source, "min_readings": min_readings})
            table(f"Forecast wind against {label}, {title}", list(res.keys()), [tuple(r) for r in res.all()])
    print("\nforecast_minus_measured above 0 = the forecast runs stronger than measured. typical_gap = the usual size of the")
    print("difference either way. Paste everything above into the chat.")


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "check"
    runs = {"check": check, "score": score, "wind": wind}
    if what not in runs:
        sys.exit("usage: thunder_report.py check|score|wind")
    with get_session() as db:
        runs[what](db)


if __name__ == "__main__":
    main()
