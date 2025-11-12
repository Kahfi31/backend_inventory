from pydantic import BaseModel, EmailStr
from typing import Optional

# ---------- Auth ----------
class UserCreate(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    email: EmailStr
    nama: Optional[str]
    unit: Optional[str]
    nomor_pegawai: Optional[str]

    class Config:
        orm_mode = True


class UserWithToken(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse


class Token(BaseModel):
    access_token: str
    token_type: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserProfileUpdate(BaseModel):
    nama: Optional[str]
    unit: Optional[str]
    nomor_pegawai: Optional[str]


# ---------- OTP ----------
class OTPRequest(BaseModel):
    email: EmailStr


class OTPVerify(BaseModel):
    email: EmailStr
    otp: str


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    otp: str
    new_password: str
