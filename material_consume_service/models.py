from sqlalchemy import Column, Integer, String, Date, Text, ForeignKey
from database import Base

class MaterialConsume(Base):
    __tablename__ = "material_consume"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False)
    item_id = Column(Integer, nullable=False)
    tanggal = Column(Date, nullable=False)
    jumlah = Column(Integer, nullable=False)
    keperluan = Column(Text, nullable=False)  # ✅ perbaikan di sini

