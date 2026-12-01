from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.database.connection import get_db
from app.models.google_connection import GoogleConnection
from app.models.user import User
from app.services.google_integration import (
    GoogleIntegrationError,
    finish_google_oauth,
    start_google_oauth,
)

router = APIRouter(
    prefix="/providers",
    tags=["Providers"],
    dependencies=[Depends(get_current_user)],
)


class GoogleOAuthCompletion(BaseModel):
    code: str = Field(min_length=1, max_length=4096)
    state: str = Field(min_length=1, max_length=256)


@router.get("/google/status")
def google_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    connected = (
        db.query(GoogleConnection.id)
        .filter(GoogleConnection.user_id == current_user.id)
        .first()
        is not None
    )
    return {"connected": connected}


@router.post("/google/connect")
def google_connect(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return {"authorization_url": start_google_oauth(db, current_user.id)}
    except GoogleIntegrationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/google/complete")
async def google_complete(
    request: GoogleOAuthCompletion,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        await finish_google_oauth(
            db,
            current_user.id,
            request.state,
            request.code,
        )
    except GoogleIntegrationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return {"connected": True}
