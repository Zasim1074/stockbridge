import hashlib
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from fastapi import HTTPException
from app.core.config import settings
from app.models import User

hasher=PasswordHasher()
def hash_password(value: str)->str: return hasher.hash(value)
def verify_password(hashed: str, value: str)->bool:
    try: return hasher.verify(hashed, value)
    except Exception: return False
def token(user: User, kind="access", minutes=None):
    exp=datetime.now(timezone.utc)+timedelta(minutes=minutes or settings.access_token_minutes)
    return jwt.encode({"sub":str(user.id),"org":str(user.organization_id),"role":user.role.value,"kind":kind,"exp":exp}, settings.jwt_secret, algorithm=settings.jwt_algorithm)
def decode(value: str):
    try: return jwt.decode(value, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError: raise HTTPException(status_code=401, detail="Invalid or expired session")
def token_hash(value: str)->str: return hashlib.sha256(value.encode()).hexdigest()

