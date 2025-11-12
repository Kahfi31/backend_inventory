from pydantic import BaseModel
from typing import Optional
import enum
from datetime import datetime

# Enum status stok barang
class ItemStatus(str, enum.Enum):
    tersedia = "tersedia"
    hampir_habis = "hampir_habis"
    habis = "habis"

class ItemUpdateByID(BaseModel):
    id: int
    quantity: int

# ====== BASE MODEL ======
class ItemBase(BaseModel):
    nama: str
    quantity: int
    is_available: Optional[ItemStatus] = ItemStatus.tersedia


# ====== CREATE MODEL ======
# Saat create, SKU tidak wajib dikirim — nanti server yang generate otomatis
class ItemCreate(ItemBase):
    pass


# ====== RESPONSE MODEL ======
class ItemResponse(ItemBase):
    id: int
    sku: str
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        orm_mode = True
