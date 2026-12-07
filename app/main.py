
from fastapi import FastAPI




from app.config import settings

app = FastAPI(title=settings.app_name,
    version="1.0.0"
)


@app.get("/")
def root():
    return {
        "message": "Equipment Event Monitoring API",
        "status": "running",
    }
