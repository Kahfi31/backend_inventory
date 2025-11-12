from pydantic import BaseModel
from typing import Optional
from datetime import datetime

# ============================================================
# Schema untuk request (input)
# ============================================================
class MovementCreate(BaseModel):
    item_id: Optional[int] = None        # ✅ ID barang dari Inventory Service
    user_id: Optional[int] = None        # ✅ ID user dari Auth Service
    nama: Optional[str] = None           # tetap disimpan utk kompatibilitas lama
    jenis: str                           # 'pemasukan' | 'pengeluaran'
    quantity: int

# ============================================================
# Schema untuk response (output)
# ============================================================
class MovementResponse(BaseModel):
    id: int
    item_id: Optional[int] = None        # ✅ tampilkan juga item_id
    user_id: Optional[int] = None        # ✅ tampilkan juga user_id
    nama: Optional[str] = None
    jenis: str
    quantity: int
    user: Optional[str] = None           # masih ada utk transisi
    created_at: datetime

class MovementLatest(BaseModel):
    nama_barang: str
    quantity: int
    jenis: str
    tanggal: datetime

    class Config:
        orm_mode = True
