from app.schemas.base import *

class Login(BaseModel): email: str; password: str; captcha_token: str=Field(min_length=1)
class UserOut(ORM): id: UUID; email: str; full_name: str; role: str
class UserCreate(BaseModel):
    email: EmailStr
    full_name: str=Field(min_length=2,max_length=120)
    password: str=Field(min_length=12,max_length=128)
    role: Role
class UserUpdate(BaseModel):
    full_name: str=Field(min_length=2,max_length=120)
    role: Role
    is_active: bool
class PasswordChange(BaseModel):
    current_password: str
    new_password: str=Field(min_length=12,max_length=128)
class UserAdminOut(ORM): id: UUID; email: str; full_name: str; role: Role; is_active: bool; created_at: datetime
