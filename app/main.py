from fastapi import FastAPI

app = FastAPI(title="TripSync")


@app.get("/health")
def health() -> dict[str, str]:
    """The process is up. Deliberately does not touch the database."""
    return {"status": "ok"}
