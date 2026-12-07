
from fastapi import FastAPI


app = FastAPI()

@app.get("/")
def root():
    return {
        "message": "Equipment Event Monitoring API",
        "status": "running",
    }
