from pydantic import BaseModel
from datetime import date
from typing import Optional

# 🔹 Schema dasar (atribut umum)
class MaterialConsumeBase(BaseModel):
    user_id: int
    item_id: int
    tanggal: date
    jumlah: int
    keperluan: str


# 🔹 Schema untuk membuat data baru
class MaterialConsumeCreate(MaterialConsumeBase):
    pass

class MaterialConsumeUpdate(BaseModel):
    tanggal: Optional[date] = None
    jumlah: Optional[int] = None
    keperluan: Optional[str] = None


# 🔹 Schema untuk response dari database
class MaterialConsumeResponse(MaterialConsumeBase):
    id: int

    class Config:
        from_attributes = True  # ✅ ganti dari orm_mode di Pydantic v2
