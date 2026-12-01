import logging
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4
from fastapi import APIRouter, Cookie, Depends, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session
from app import models as m, schemas as s, services as svc
from app.services import reporting
from app.core.config import settings
from app.db.session import get_db
from app.core.dependencies import allow, current_user
from app.core.security import decode, hash_password, token, token_hash, verify_password
from app.services.recaptcha import verify_recaptcha

router = APIRouter()

def _assert_trusted_auth_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    allowed_origins = {
        configured.strip().rstrip("/").lower()
        for configured in settings.cors_origins.split(",")
        if configured.strip()
    }
    if origin is not None and origin.rstrip("/").lower() in allowed_origins:
        return
    if origin is None and settings.environment != "production":
        return
    raise HTTPException(403, "Request origin is not allowed")


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    production = settings.environment == "production"
    response.set_cookie(
        "refresh_token",
        refresh_token,
        httponly=True,
        secure=production,
        samesite="none" if production else "lax",
        max_age=604800,
        path="/api/v1/auth",
    )


def _delete_refresh_cookie(response: Response) -> None:
    production = settings.environment == "production"
    response.delete_cookie(
        "refresh_token",
        httponly=True,
        secure=production,
        samesite="none" if production else "lax",
        path="/api/v1/auth",
    )


@router.post("/api/v1/auth/login")
def login(data:s.Login,response:Response,request:Request,db:Session=Depends(get_db)):
    _assert_trusted_auth_origin(request)
    verify_recaptcha(data.captcha_token,request.client.host if request.client else None)
    user=db.scalar(select(m.User).where(m.User.email==data.email.lower()))
    if not user or not verify_password(user.password_hash,data.password) or not user.is_active: raise HTTPException(401,"Invalid credentials")
    access=token(user); refresh=token(user,"refresh",60*24*7)
    db.add(m.RefreshSession(user_id=user.id,token_hash=token_hash(refresh),expires_at=datetime.now(timezone.utc)+timedelta(days=7))); db.commit()
    _set_refresh_cookie(response, refresh)
    return {"access_token":access,"user":s.UserOut.model_validate(user)}
@router.post("/api/v1/auth/refresh")
def refresh(request:Request,response:Response,refresh_token:str|None=Cookie(None),db:Session=Depends(get_db)):
    _assert_trusted_auth_origin(request)
    if not refresh_token: raise HTTPException(401,"Refresh token missing")
    payload=decode(refresh_token)
    if payload.get("kind")!="refresh": raise HTTPException(401,"Invalid refresh token")
    session=db.scalar(select(m.RefreshSession).where(m.RefreshSession.token_hash==token_hash(refresh_token),m.RefreshSession.revoked_at.is_(None)).with_for_update())
    if not session or session.expires_at<datetime.now(timezone.utc): raise HTTPException(401,"Session expired")
    user=db.get(m.User,UUID(payload["sub"])); session.revoked_at=datetime.now(timezone.utc)
    new_refresh=token(user,"refresh",60*24*7); db.add(m.RefreshSession(user_id=user.id,token_hash=token_hash(new_refresh),expires_at=datetime.now(timezone.utc)+timedelta(days=7))); db.commit()
    _set_refresh_cookie(response, new_refresh)
    return {"access_token":token(user)}
@router.post("/api/v1/auth/logout",status_code=204)
def logout(request:Request,response:Response,refresh_token:str|None=Cookie(None),db:Session=Depends(get_db)):
    _assert_trusted_auth_origin(request)
    if refresh_token:
        session=db.scalar(select(m.RefreshSession).where(m.RefreshSession.token_hash==token_hash(refresh_token)))
        if session: session.revoked_at=datetime.now(timezone.utc); db.commit()
    _delete_refresh_cookie(response)
@router.get("/api/v1/auth/me",response_model=s.UserOut)
def me(user:m.User=Depends(current_user)): return user
@router.post("/api/v1/auth/change-password",status_code=204)
def change_password(data:s.PasswordChange,db:Session=Depends(get_db),user:m.User=Depends(current_user)):
    if not verify_password(user.password_hash,data.current_password):
        raise HTTPException(422,"Current password is incorrect")
    if data.current_password==data.new_password:
        raise HTTPException(422,"New password must differ from the current password")
    user.password_hash=hash_password(data.new_password)
    for session in db.scalars(select(m.RefreshSession).where(
        m.RefreshSession.user_id==user.id,
        m.RefreshSession.revoked_at.is_(None),
    )):
        session.revoked_at=datetime.now(timezone.utc)
    svc.audit(db,user,"user.password_change",user)
    db.commit()
    return Response(status_code=204)

@router.get("/api/v1/users",response_model=list[s.UserAdminOut])
def users(db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.OWNER))):
    return db.scalars(select(m.User).where(m.User.organization_id==user.organization_id).order_by(m.User.full_name,m.User.id)).all()

@router.post("/api/v1/users",response_model=s.UserAdminOut,status_code=201)
def create_user(data:s.UserCreate,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.OWNER))):
    email=str(data.email).lower()
    if db.scalar(select(m.User.id).where(m.User.email==email)):
        raise HTTPException(409,"An account with this email already exists")
    row=m.User(
        organization_id=user.organization_id,
        email=email,
        full_name=data.full_name,
        password_hash=hash_password(data.password),
        role=data.role,
    )
    db.add(row); db.flush(); svc.audit(db,user,"user.create",row,{"role":row.role.value}); db.commit(); return row

@router.put("/api/v1/users/{id}",response_model=s.UserAdminOut)
def update_user(id:UUID,data:s.UserUpdate,db:Session=Depends(get_db),user:m.User=Depends(allow(m.Role.OWNER))):
    db.scalar(select(m.Organization.id).where(
        m.Organization.id==user.organization_id,
    ).with_for_update())
    row=db.scalar(select(m.User).where(
        m.User.id==id,m.User.organization_id==user.organization_id,
    ).with_for_update())
    if not row:
        raise HTTPException(404,"User not found")
    if row.id==user.id and not data.is_active:
        raise HTTPException(409,"You cannot deactivate your own account")
    if row.role==m.Role.OWNER and row.is_active and (data.role!=m.Role.OWNER or not data.is_active):
        active_owners=db.scalar(select(func.count()).select_from(m.User).where(
            m.User.organization_id==user.organization_id,
            m.User.role==m.Role.OWNER,
            m.User.is_active.is_(True),
        )) or 0
        if active_owners<=1:
            raise HTTPException(409,"The organization must retain an active owner")
    row.full_name=data.full_name
    row.role=data.role
    row.is_active=data.is_active
    if not row.is_active:
        db.execute(update(m.RefreshSession).where(
            m.RefreshSession.user_id==row.id,
            m.RefreshSession.revoked_at.is_(None),
        ).values(revoked_at=datetime.now(timezone.utc)))
    svc.audit(db,user,"user.update",row,{"role":row.role.value,"is_active":row.is_active})
    db.commit()
    return row

