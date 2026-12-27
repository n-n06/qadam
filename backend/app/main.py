import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import init_db
from .routers import audit, auth, calls, drafts, meetings, sprints, tasks, teams, users
from .seed import ensure_admin, seed_demo
from .services import livekit_service
from .services.retention import purge_recordings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("qadam")
settings = get_settings()


def _purge_recordings() -> None:
    try:
        purge_recordings()
    except Exception:  # noqa: BLE001 - housekeeping must never stop the app
        log.exception("Could not delete old recordings")


async def _purge_daily() -> None:
    while True:
        await asyncio.sleep(24 * 3600)
        await asyncio.to_thread(_purge_recordings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    Path(settings.recordings_dir).mkdir(parents=True, exist_ok=True)
    if settings.seed_demo:
        seed_demo()
    ensure_admin()
    _purge_recordings()
    daily = asyncio.create_task(_purge_daily())
    yield
    daily.cancel()


app = FastAPI(title="Qadam API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,  # the refresh-token cookie
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(teams.router)
app.include_router(meetings.router)
app.include_router(calls.router)
app.include_router(drafts.router)
app.include_router(audit.router)
app.include_router(tasks.router)
app.include_router(sprints.router)


@app.get("/api/health", tags=["system"])
def health():
    return {
        "status": "ok",
        "livekit": livekit_service.configured(),
        "whisper_model": settings.whisper_model,
        "drafter": settings.drafter,
        "support": settings.support_contact,
        "audio_retention_days": settings.audio_retention_days,
        "registration_open": settings.registration_open,
    }
