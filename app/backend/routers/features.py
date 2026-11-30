from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from routers.auth import require_admin
from services import features_service
from services.auth_service import update_user

router = APIRouter()


class FeatureRoleRequest(BaseModel):
    feature_role: str


@router.get("/admin/features")
def get_features(_: dict = Depends(require_admin)):
    """The three fixed family roles (member = Parent, kid, guest) with each
    one's default module access, and their display labels."""
    return features_service.load_features()


@router.patch("/admin/features/users/{user_id}/role")
def set_user_feature_role(
    user_id: str,
    req: FeatureRoleRequest,
    current_user: dict = Depends(require_admin),
):
    if user_id == current_user["id"]:
        raise HTTPException(status_code=400, detail="Admins cannot change their own family role.")

    requested = req.feature_role.strip().lower()
    feature_role = features_service.normalize_role(requested)
    if requested not in features_service.ROLE_IDS and requested != "parent":
        raise HTTPException(status_code=400, detail=f"Role '{requested}' does not exist.")

    user = update_user(user_id, {"feature_role": feature_role})
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    return {"ok": True, "feature_role": feature_role}
