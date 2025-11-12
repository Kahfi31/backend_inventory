from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func

Base = declarative_base()

class InventoryMovement(Base):
    __tablename__ = "inventory_movements"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, nullable=True)           # ✅ ID barang dari item_service
    user_id = Column(Integer, nullable=True)           # ✅ ID user dari auth_service
    nama_barang = Column(String(255), nullable=True)   # opsional, tetap disimpan utk tampilan
    jenis = Column(String(50), nullable=False)         # pemasukan | pengeluaran
    quantity = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
