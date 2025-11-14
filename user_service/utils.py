import os
import smtplib
import json
import logging
import redis
from passlib.context import CryptContext
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from fastapi import HTTPException

# =====================================
# Konfigurasi Logging
# =====================================
logger = logging.getLogger(__name__)

# =====================================
# Password Hashing
# =====================================
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

# =====================================
# Konfigurasi SMTP Gmail
# =====================================
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
EMAIL_SENDER = os.getenv("EMAIL_SENDER")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")

# =====================================
# Redis Client
# =====================================
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = os.getenv("REDIS_PORT", 6379)

try:
    redis_client = redis.StrictRedis(
        host=REDIS_HOST,
        port=int(REDIS_PORT),
        decode_responses=True
    )
    redis_client.ping()  # test connection
except Exception as e:
    logger.error(f"Redis connection failed: {e}")
    redis_client = None


# =====================================
# Kirim Email OTP
# =====================================
def send_otp_email(to_email: str, otp: str):
    try:
        msg = MIMEMultipart()
        msg["From"] = EMAIL_SENDER
        msg["To"] = to_email
        msg["Subject"] = "Your OTP Code"

        body = f"Your OTP code is {otp}. It is valid for 5 minutes."
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(EMAIL_SENDER, EMAIL_PASSWORD)
            server.sendmail(EMAIL_SENDER, to_email, msg.as_string())

    except Exception as e:
        logger.error(f"Failed to send OTP email: {e}")
        raise HTTPException(status_code=500, detail="Failed to send OTP email")


# =====================================
# Cache User ke Redis
# =====================================
def cache_user(user):
    if not redis_client:
        logger.warning("Redis not available. Skipping cache_user()")
        return False

    try:
        data = {
            "id": user.id,
            "email": user.email,
            "nama": user.nama,
            "unit": user.unit,
            "nomor_pegawai": user.nomor_pegawai
        }
        redis_client.set(f"user:{user.id}", json.dumps(data))
        return True

    except Exception as e:
        logger.error(f"Failed to cache user: {e}")
        return False


# =====================================
# Ambil User Cached dari Redis
# =====================================
def get_cached_user(user_id: int):
    if not redis_client:
        return None

    try:
        data = redis_client.get(f"user:{user_id}")
        return json.loads(data) if data else None
    except Exception as e:
        logger.error(f"Failed to get cached user: {e}")
        return None
