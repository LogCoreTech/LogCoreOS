"""Brain export — lets a user download their entire brain folder as a zip.
Admins can also download the old shared Team pool's data, which the family-only
conversion (2026-11-15) left on disk but no longer shows anywhere."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from routers.auth import get_current_user, require_admin
from services import legacy_data
from services.file_service import user_path
from services.rate_limiter import rate_limit

router = APIRouter()

_export_limit = rate_limit(2, 3600)  # 2 exports per hour — zip is CPU-intensive
_TEAM_POOL = "_team"


def _zip_response(folder, download_name: str) -> StreamingResponse:
    return StreamingResponse(
        legacy_data.zip_folder(folder),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
    )


@router.get("/export")
def export_brain(
    current_user: dict = Depends(get_current_user), _rl: None = Depends(_export_limit)
):
    """Stream the current user's brain folder as a zip archive (everything in
    it, including any old Business/ folder)."""
    safe_name = current_user["name"].replace(" ", "_")
    return _zip_response(user_path(current_user["name"]), f"{safe_name}_brain.zip")


@router.get("/export/team/available")
def team_export_available(current_user: dict = Depends(require_admin)):
    """Whether the old shared Team pool left any data worth exporting."""
    return {"available": legacy_data.has_real_data(user_path(_TEAM_POOL))}


@router.get("/export/team")
def export_team(current_user: dict = Depends(require_admin), _rl: None = Depends(_export_limit)):
    """Admin-only: the old shared Team pool's data as a zip."""
    folder = user_path(_TEAM_POOL)
    if not legacy_data.has_real_data(folder):
        raise HTTPException(status_code=404, detail="There is no old Team data to export")
    return _zip_response(folder, "team_data.zip")
