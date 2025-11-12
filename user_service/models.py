from sqlalchemy import Column, Integer, String
from database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    nama = Column(String(100), nullable=False)
    unit = Column(String(100), nullable=False)
    nomor_pegawai = Column(String(50), unique=True, nullable=False)

