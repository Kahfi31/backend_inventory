from fastapi import FastAPI, Depends, HTTPException, status, Query, Body
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, timedelta
from jose import JWTError, jwt
import os, secrets, smtplib
from dotenv import load_dotenv
import requests as py_requests
from database import get_db, engine
from models import Base, User
from schemas import (
    UserCreate,
    UserResponse,
    Token,
    UserWithToken,
    UserProfileUpdate,
    LoginRequest,
    OTPRequest,
    OTPVerify,
    ResetPasswordRequest,
)
from utils import get_password_hash, verify_password
from utils import send_otp_email  # SMTP utility dipanggil dari utils
import secrets

# ==============================================
# 🚀 Setup & Konfigurasi
# ==============================================
load_dotenv()
Base.metadata.create_all(bind=engine)

app = FastAPI(title="User Service with JWT + OTP")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-here-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")

# In-memory OTP storage (bisa nanti diganti Redis)
otp_storage = {}

# ==============================================
# 🔐 JWT Token Utility
# ==============================================
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: int = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise credentials_exception
    return user


# ==============================================
# 👤 Register, Login, Logout
# ==============================================
@app.post("/register", response_model=UserWithToken)
def register_user(user: UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.email == user.email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed_password = get_password_hash(user.password)
    db_user = User(email=user.email, hashed_password=hashed_password)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)

    access_token = create_access_token(data={"sub": str(db_user.id)})
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return {"access_token": access_token, "token_type": "bearer", "user": db_user}

@app.post("/login", response_model=Token)
def login_oauth2(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # Ambil user berdasarkan email (username di form_data)
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Email atau password salah")

    # Buat access token JWT
    access_token = create_access_token(data={"sub": str(user.id)})
    return {
        "access_token": access_token,
        "token_type": "bearer"
    }

@app.post("/logout")
async def logout(token: str = Depends(oauth2_scheme)):
    return {"message": "Logout successful"}


# ==============================================
# 📩 OTP & Reset Password (SMTP Gmail)
# ==============================================
@app.post("/request-otp")
async def request_otp(request: OTPRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == request.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    otp_code = secrets.token_hex(3).upper()  # contoh: 'A4B9C2'
    otp_storage[request.email] = {
        "otp": otp_code,
        "expiry": datetime.utcnow() + timedelta(minutes=5)
    }

    send_otp_email(request.email, otp_code)
    return {"message": f"OTP sent to {request.email}"}


@app.post("/verify-otp")
async def verify_otp(request: OTPVerify):
    email = request.email
    otp = request.otp

    stored_otp_data = otp_storage.get(email)

    if not stored_otp_data or stored_otp_data["otp"] != otp:
        raise HTTPException(status_code=400, detail="Invalid OTP")

    if stored_otp_data["expiry"] < datetime.utcnow():
        raise HTTPException(status_code=400, detail="OTP expired")

    return {"message": "OTP verified"}


@app.post("/reset-password")
async def reset_password(request: ResetPasswordRequest, db: Session = Depends(get_db)):
    stored = otp_storage.get(request.email)
    if not stored or stored["otp"] != request.otp:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")

    user = db.query(User).filter(User.email == request.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.hashed_password = get_password_hash(request.new_password)
    db.commit()

    del otp_storage[request.email]
    return {"message": "Password successfully reset"}


# ==============================================
# 👥 User Endpoints
# ==============================================
@app.get("/users/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user

@app.get("/users/", response_model=List[UserResponse])
def get_users(db: Session = Depends(get_db)):
    return db.query(User).all()

@app.get("/users/{user_id}", response_model=UserResponse)
def get_user_by_id(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@app.put("/users/me/update", response_model=UserResponse)
def update_user_profile(
    update_data: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == current_user.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if update_data.nama is not None:
        user.nama = update_data.nama
    if update_data.unit is not None:
        user.unit = update_data.unit
    if update_data.nomor_pegawai is not None:
        user.nomor_pegawai = update_data.nomor_pegawai

    db.commit()
    db.refresh(user)
    return user

@app.post("/login-google", response_model=dict)
async def login_google_backend(access_token: str = Body(..., embed=True), db: Session = Depends(get_db)):
    # 🔹 Ambil info user dari Google API
    google_userinfo_url = "https://www.googleapis.com/oauth2/v3/userinfo"
    headers = {"Authorization": f"Bearer {access_token}"}
    
    resp = py_requests.get(google_userinfo_url, headers=headers)
    if resp.status_code != 200:
        raise HTTPException(status_code=400, detail="Token Google tidak valid")
    
    userinfo = resp.json()
    email = userinfo.get("email")
    name = userinfo.get("name", "")

    if not email:
        raise HTTPException(status_code=400, detail="Email tidak ditemukan di token Google")

    # 🔹 Simpan atau ambil user
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(email=email, nama=name, hashed_password="")
        db.add(user)
        db.commit()
        db.refresh(user)

    # 🔹 Buat JWT internal
    access_token_jwt = create_access_token(data={"sub": str(user.id)})
    return {"access_token": access_token_jwt, "token_type": "bearer"}

@app.post("/users/batch")
def get_users_batch(payload: dict, db: Session = Depends(get_db)):
    ids = payload.get("ids", [])
    users = db.query(User).filter(User.id.in_(ids)).all()
    return [{"id": u.id, "nama": u.nama} for u in users]
