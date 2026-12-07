
import asyncio

from app.services.simulator_service import simulator
from app.config import settings


async def simulator_loop():
    while True:
        simulator.generate_all()

        await asyncio.sleep(
            settings.simulator_interval_seconds
        )
