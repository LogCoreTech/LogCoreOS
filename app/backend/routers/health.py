from fastapi import APIRouter, Response

from services import db

router = APIRouter()


@router.get("")
def health(response: Response):
    """Liveness for the updater, the container healthcheck and the offline
    banner. 503 when PostgreSQL doesn't answer: the app can't do anything
    useful without it, and the updater should roll back rather than call that
    a good start."""
    if not db.ping():
        response.status_code = 503
        return {"status": "unavailable", "database": "down"}
    return {"status": "ok"}
