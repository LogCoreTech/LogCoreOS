from fastapi import APIRouter, Depends

from routers.auth import get_current_user
from services import today_service

router = APIRouter()


@router.get("")
def get_today(current_user: dict = Depends(get_current_user)):
    """The Today screen's summary for the signed-in person (each part only
    when its module is on for them)."""
    return today_service.summary(current_user)
