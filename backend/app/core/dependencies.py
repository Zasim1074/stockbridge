from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode
from app.db.session import get_db
from app.models import Role, User

bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    payload = decode(credentials.credentials)
    user = db.get(User, UUID(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account unavailable")
    return user


def staff_user(user: User = Depends(current_user)):
    if user.role == Role.CUSTOMER:
        raise HTTPException(status_code=403, detail="Customer self-service is not available")
    return user


def allow(*roles: Role):
    def dependency(user: User = Depends(current_user)):
        if user.role not in roles and user.role != Role.OWNER:
            raise HTTPException(status_code=403, detail="Permission denied")
        return user

    return dependency
