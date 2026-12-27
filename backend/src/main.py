import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import Base, SessionLocal, engine
from .models import Match
from .realtime import hub
from .routes import (DEMO_MATCH_ID, TEAM_1, TEAM_2, play_next_ball, router,
                     ws_router)

# The brief needs at least one ball every 3 seconds, so never go slower than 2.5.
BALL_INTERVAL = min(settings.simulator_interval_seconds, 2.5)


def ensure_demo_match():
    with SessionLocal() as db:
        if not db.get(Match, DEMO_MATCH_ID):
            db.add(Match(id=DEMO_MATCH_ID, title="Krikbuzz Live Demo T20",
                         team_a=TEAM_1, team_b=TEAM_2, status="live"))
            db.commit()


async def demo_simulator():
    """Bowls forever. routes.py starts the next innings and game by itself."""
    loop = asyncio.get_running_loop()
    next_tick = loop.time()
    while True:
        try:
            if await hub.is_leader():
                await play_next_ball(DEMO_MATCH_ID)
        except Exception as exc:
            print("Simulator error:", repr(exc))
        # Fixed schedule, so slow database calls do not add to the gap.
        next_tick = max(next_tick + BALL_INTERVAL, loop.time())
        await asyncio.sleep(next_tick - loop.time())


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_demo_match()
    await hub.start()
    task = asyncio.create_task(demo_simulator())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await hub.stop()


app = FastAPI(title="Krikbuzz Live API", version="4.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")
app.include_router(ws_router)