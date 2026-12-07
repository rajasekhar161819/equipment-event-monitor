
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from app.services.simulator_service import simulator


router = APIRouter(prefix="/v1/simulator", tags=["Simulator"])


class SimulatorDownloadRequest(BaseModel):
    machine_id: str
    last_processed_cursor: int = Field(ge=0)


@router.post("/download")
def download_snapshot(payload: SimulatorDownloadRequest):

    try:
        result = simulator.create_snapshot(
            payload.machine_id,
            payload.last_processed_cursor,
        )
    except ValueError:
        raise HTTPException(
            status_code=404,
            detail="Machine not found",
        )

    if result is None:
        return Response(status_code=204)

    return result


@router.get("/files/{file_name}")
def get_simulator_file(file_name: str):

    # Only allow filenames belonging to configured machines.
    if Path(file_name).name != file_name:
        raise HTTPException(404, "File not found")

    path = Path("snapshots") / file_name

    if not path.is_file():
        raise HTTPException(404, "File not found")

    return FileResponse(
        path,
        media_type="text/csv",
        filename=file_name,
    )
