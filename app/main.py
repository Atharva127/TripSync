from fastapi import FastAPI

from app.api.v1 import auth

app = FastAPI(title="TripSync")
app.include_router(auth.router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    """The process is up. Deliberately does not touch the database."""
    return {"status": "ok"}
