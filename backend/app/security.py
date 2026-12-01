import hashlib
from datetime import datetime, timedelta, timezone
from uuid import UUID
import jwt
from argon2 import PasswordHasher
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.config import settings
from app.db import get_db
from app.models import Role, User

hasher=PasswordHasher(); bearer=HTTPBearer(auto_error=False)
def hash_password(value: str)->str: return hasher.hash(value)
def verify_password(hashed: str, value: str)->bool:
    try: return hasher.verify(hashed, value)
    except Exception: return False
def token(user: User, kind="access", minutes=None):
    exp=datetime.now(timezone.utc)+timedelta(minutes=minutes or settings.access_token_minutes)
    return jwt.encode({"sub":str(user.id),"org":str(user.organization_id),"role":user.role.value,"kind":kind,"exp":exp}, settings.jwt_secret, algorithm="HS256")
def decode(value: str):
    try: return jwt.decode(value, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError: raise HTTPException(status_code=401, detail="Invalid or expired session")
def current_user(credentials: HTTPAuthorizationCredentials|None=Depends(bearer), db: Session=Depends(get_db)):
    if not credentials: raise HTTPException(status_code=401, detail="Authentication required")
    payload=decode(credentials.credentials)
    user=db.get(User, UUID(payload["sub"]))
    if not user or not user.is_active: raise HTTPException(status_code=401, detail="Account unavailable")
    return user
def allow(*roles: Role):
    def dependency(user: User=Depends(current_user)):
        if user.role not in roles and user.role != Role.OWNER: raise HTTPException(status_code=403, detail="Permission denied")
        return user
    return dependency
def token_hash(value: str)->str: return hashlib.sha256(value.encode()).hexdigest()

