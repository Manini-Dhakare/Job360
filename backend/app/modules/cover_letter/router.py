"""AI Cover Letter Generator Router (Developer Squad 2)"""
from fastapi import APIRouter, Depends

from app.core.security import get_current_user
from app.modules.auth.models import User

router = APIRouter()


@router.post("/cover-letter")
async def generate_cover_letter(current_user: User = Depends(get_current_user)):
    """Generate tailored 3-paragraph cover letter grounded in verified resume experience."""
    _ = current_user
    return {"message": "Endpoint stub - ready for implementation"}
