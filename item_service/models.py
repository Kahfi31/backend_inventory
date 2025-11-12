from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Date
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from datetime import date
from database import Base  # pastikan database.py sudah benar

class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    nama = Column(String(255), nullable=False)
    quantity = Column(Integer, default=0)
    sku = Column(String(100), unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relasi ke ItemUsage
    usage_history = relationship("ItemUsage", back_populates="item", cascade="all, delete-orphan")


class ItemUsage(Base):
    __tablename__ = "item_usage"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("items.id"), nullable=False)
    month = Column(String(7), index=True)  # Format: 'YYYY-MM'
    used_quantity = Column(Integer, default=0)
    created_at = Column(Date, default=date.today)

    # Relasi ke Item
    item = relationship("Item", back_populates="usage_history")
