from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes import weather, users, checkins, spots, spot_conditions, catalog, me, groups
from core.config import settings

app = FastAPI(
    title="Watersports Kaki API",
    description="Conditions checker and community backend for Singapore watersports",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(weather.router, prefix="/api/weather", tags=["weather"])
app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(checkins.router, prefix="/api/checkins", tags=["checkins"])
app.include_router(spots.router, prefix="/api/spots", tags=["spots"])
app.include_router(spot_conditions.router, prefix="/api/spots", tags=["spot-conditions"])
app.include_router(catalog.router, prefix="/api/catalog", tags=["catalog"])
app.include_router(me.router, prefix="/api", tags=["account"])
app.include_router(groups.router, prefix="/api", tags=["groups"])

_background: set = set()          # keeps the recorder's task alive


@app.on_event("startup")
async def start_thunder_record():
    """The quiet thunder record, only when WSK_THUNDER_RECORDER is "1" (on Render). See services/thunder_record.py."""
    if str(settings.WSK_THUNDER_RECORDER or "").strip() != "1":
        return
    import asyncio
    from services.nea import get_lightning, get_wind_direction, get_wind_speed
    from services.nea_forecast import get_24h_forecast
    from services.thunder_record import ThunderRecorder
    from api.routes.spot_conditions import met_cache, met_feed

    async def get_met(lat, lng):
        met, _ = await met_cache.get(f"met:{lat:.4f},{lng:.4f}", lambda: met_feed.get(lat, lng))
        return met

    recorder = ThunderRecorder(get_lightning=get_lightning, get_met=get_met, get_24h=get_24h_forecast,
                               get_wind=get_wind_speed, get_direction=get_wind_direction)
    task = asyncio.create_task(recorder.run_forever())
    _background.add(task)
    task.add_done_callback(_background.discard)


@app.on_event("startup")
async def start_groups_worker():
    """The groups' clock, emails and 6pm digest, only when WSK_GROUPS_WORKER is "1" (on Render).
    See services/sessions/worker.py."""
    if str(settings.WSK_GROUPS_WORKER or "").strip() != "1":
        return
    import asyncio
    import logging
    from core.db import get_session
    from services.sessions.worker import GroupsWorker, sender_from_settings

    sender = sender_from_settings(settings)
    if sender is None:
        logging.getLogger("wsk.groups.worker").warning("groups worker: no email key (RESEND_API_KEY), so emails wait in the queue")
    worker = GroupsWorker(get_session=get_session, sender=sender, app_url=settings.WSK_APP_URL,
                          reports_to=settings.WSK_REPORTS_TO)
    task = asyncio.create_task(worker.run_forever())
    _background.add(task)
    task.add_done_callback(_background.discard)


@app.get("/")
def root():
    return {"status": "ok", "app": "Watersports Kaki"}
