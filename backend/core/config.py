from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql://user:password@localhost:5432/watersportskaki"
    SECRET_KEY: str = "change-me-in-production"
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:8081"]
    NEA_BASE_URL: str = "https://api-open.data.gov.sg/v2/real-time/api"
    CHECKIN_RADIUS_METRES: int = 300
    # The hourly wind outlook on the Right now page. Off until you turn it on (WSK_HOURLY_OUTLOOK=1).
    WSK_HOURLY_OUTLOOK: bool = False
    # Where the Wind card's headline knots, and the rating under them, come from while the outlook is on: "stations" (NEA, as
    # always) or "model" (MET Norway's forecast for the nearest hour, with the stations shown beside it).
    WSK_WIND_SOURCE: str = "stations"
    # MET Norway requires every request to say who is asking, with a way to contact us.
    MET_USER_AGENT: str = "WaterSportsKaki/1.0 https://www.watersportskaki.sg"
    MET_BASE_URL: str = "https://api.met.no/weatherapi/locationforecast/2.0/compact"

    # Guidance switches, read by services/guidance_policy.py ("1" = on). Declared here so a line in backend/.env is allowed.
    # WSK_PROVISIONAL_GUIDANCE: show unreviewed rules, sectors and shorelines, labelled provisional.
    # WSK_SHOW_PRIVATE_SPOTS: local testing only, also shows non-public spots. Never on the live server.
    WSK_PROVISIONAL_GUIDANCE: str = ""
    WSK_SHOW_PRIVATE_SPOTS: str = ""
    # The quiet thunder record (services/thunder_record.py): "1" on Render only. It logs MET Norway's thunder forecast and NEA's
    # lightning per public spot, for checking the forecast later. Shown to nobody.
    WSK_THUNDER_RECORDER: str = ""

    # ---- Accounts (Phase 2) ----
    # off: no account endpoints (404). pilot: only the emails in WSK_PILOT_EMAILS can create an account. on: everyone.
    WSK_ACCOUNTS: str = "off"
    WSK_PILOT_EMAILS: str = ""                  # comma-separated, lower case
    # The Supabase project, e.g. https://abcd1234.supabase.co. Tokens are checked against its published keys.
    SUPABASE_URL: str = ""
    # Supabase's custom domain, e.g. https://auth.watersportskaki.sg, once it's active. Tokens from it are accepted as
    # well as tokens from SUPABASE_URL (the same project). SUPABASE_URL itself stays the project's own address.
    SUPABASE_AUTH_DOMAIN: str = ""
    # Server only (Render). Used to read a user's Google identity and to delete a sign-in. Never sent to the app.
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    # Only for older Supabase projects that still sign tokens with a shared secret (HS256). Leave empty otherwise.
    SUPABASE_JWT_SECRET: str = ""
    # Secret used to make the one-way ban codes. Set once and never change it, or existing bans stop matching.
    WSK_BAN_KEY: str = ""
    # The version of the terms and privacy notice a new account agrees to.
    WSK_TERMS_VERSION: str = "2026-12"

    class Config:
        env_file = ".env"

settings = Settings()
