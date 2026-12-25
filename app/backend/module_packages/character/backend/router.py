from fastapi import APIRouter, Depends, HTTPException

from module_packages.character.backend import panel
from routers.auth import get_current_user

router = APIRouter()


@router.get("/me")
def my_panel(user: dict = Depends(get_current_user)):
    """The caller's own Character Panel (login only, like /contacts/me)."""
    try:
        return panel.build(user)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
