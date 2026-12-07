
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI


from app.config import settings
from app.api import (
    event_codes,
    tasks,
    simulator,
    events,
)
from app.services.simulator_runner import simulator_loop

@asynccontextmanager
async def lifespan(app: FastAPI):

    generator = asyncio.create_task(simulator_loop())

    yield

    generator.cancel()

    try:
        await generator
    except asyncio.CancelledError:
        pass

app = FastAPI(title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(event_codes.router)
app.include_router(tasks.router)
app.include_router(simulator.router)
app.include_router(events.router)


@app.get("/")
def root():
    return {
        "message": "Equipment Event Monitoring API",
        "status": "running",
    }
