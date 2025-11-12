from fastapi import FastAPI, Depends, HTTPException, APIRouter, Query
from sqlalchemy.orm import Session
import requests
import models
import schemas
from utils import get_item_detail, update_item_stock
from database import SessionLocal, engine, get_db, Base
from datetime import datetime, date
import httpx
from typing import Optional, List


Base.metadata.create_all(bind=engine)

app = FastAPI(title="Material Consume Service")


# 🔹 Mapping keyword ke nama item di Inventory Service
ITEM_KEYWORDS = {
    "dvd_47": "DVD_47",
    "dvd_85": "DVD_85",
    "tinta": "TINTA_PRINTER",
    "label": "LABEL",
    "amplop": "AMPLOP",
    "clip": "CLIP",
    "flashdisk": "FLASHDISK",
    "pocket": "POCKET_CD",
    "hvs": "HVS_A4",
}

INVENTORY_SERVICE_URL = "http://192.168.75.115:8001"


# ============================================================
# 🔹 Helper: cari item_id dari Inventory Service
# ============================================================
async def find_item_id_by_name(keyword: str) -> int | None:
    """Cari item_id dari Inventory Service berdasarkan keyword"""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(f"{INVENTORY_SERVICE_URL}/items/")
        if resp.status_code != 200:
            return None
        items = resp.json()
        keyword = keyword.lower()
        for item in items:
            nama_item = item.get("nama", "").lower()
            if keyword in nama_item:
                return item.get("id")
    return None


# ============================================================
# 🔹 Helper: update stok di Inventory Service (selalu pengurangan)
# ============================================================
async def call_inventory_update(item_id: int, jumlah: int):
    """Kurangi stok barang di Inventory Service"""
    async with httpx.AsyncClient(timeout=10) as client:
        url = f"{INVENTORY_SERVICE_URL}/items/{item_id}/update_quantity"
        payload = {"pemasukan": 0, "pengeluaran": jumlah}  # ✅ sesuaikan dengan Item Service
        resp = await client.patch(url, json=payload)
        return resp

# ============================================================
# 🔹 Endpoint: konsumsi material (pengeluaran)
# ============================================================
@app.post("/consume", response_model=schemas.MaterialConsumeResponse, status_code=201)
async def consume_material(data: schemas.MaterialConsumeCreate, db: Session = Depends(get_db)):
    if data.jumlah <= 0:
        raise HTTPException(status_code=400, detail="Jumlah pemakaian harus lebih dari 0")

    # 1️⃣ Ambil item_id & nama_barang
    item_id = data.item_id
    nama_barang = None

    # Jika item_id tidak ada, cari via keyword dari keperluan
    if not item_id:
        keyword_field = data.keperluan.lower()
        for k, v in ITEM_KEYWORDS.items():
            if k in keyword_field:
                item_id = await find_item_id_by_name(v)
                nama_barang = v
                break
        if not item_id:
            raise HTTPException(status_code=404, detail=f"Item untuk '{data.keperluan}' tidak ditemukan")

    # 2️⃣ Ambil detail item dari Inventory Service
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{INVENTORY_SERVICE_URL}/items/{item_id}")
            if resp.status_code != 200:
                raise HTTPException(status_code=404, detail=f"Item ID {item_id} tidak ditemukan di Inventory Service")
            item_data = resp.json()
            nama_barang = item_data.get("nama", nama_barang or "-")
            stok_saat_ini = int(item_data.get("quantity", 0))  # ✅ pakai quantity
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal ambil data item: {e}")

    print("🔎 ITEM DATA:", item_data)
    print("📦 Stok sekarang:", stok_saat_ini)
    print("🧾 Jumlah diminta:", data.jumlah)

    # 3️⃣ Validasi stok cukup
    if stok_saat_ini < data.jumlah:
        raise HTTPException(
            status_code=400,
            detail=f"Stok tidak mencukupi. Stok tersedia: {stok_saat_ini}, diminta: {data.jumlah}"
        )

    # 4️⃣ Update stok di Inventory Service (remove/pengeluaran)
    resp = await call_inventory_update(item_id, data.jumlah)
    if resp.status_code >= 400:
        try:
            detail = resp.json()
        except Exception:
            detail = resp.text
        raise HTTPException(status_code=resp.status_code, detail={"inventory_service": detail})

    # 5️⃣ Simpan ke DB lokal
    material = models.MaterialConsume(**data.model_dump())
    db.add(material)
    db.commit()
    db.refresh(material)

    # 6️⃣ Response ke frontend
    return schemas.MaterialConsumeResponse(
        id=material.id,
        user_id=material.user_id,
        item_id=item_id,
        tanggal=material.tanggal,
        jumlah=material.jumlah,
        keperluan=material.keperluan,
        nama_barang=nama_barang
    )


@app.put("/consume/{consume_id}", response_model=schemas.MaterialConsumeResponse)
def update_consume(
    consume_id: int,
    update_data: schemas.MaterialConsumeUpdate,
    db: Session = Depends(get_db)
):
    consume = db.query(models.MaterialConsume).filter(models.MaterialConsume.id == consume_id).first()
    if not consume:
        raise HTTPException(status_code=404, detail="Data konsumsi tidak ditemukan")

    for key, value in update_data.model_dump(exclude_unset=True).items():
        setattr(consume, key, value)

    db.commit()
    db.refresh(consume)
    return consume


@app.get("/consume", response_model=list[schemas.MaterialConsumeResponse])
def get_all(db: Session = Depends(get_db)):
    return db.query(models.MaterialConsume).all()


@app.get("/reports/material_consume")
def get_material_reports(
    db: Session = Depends(get_db),
    start_date: Optional[str] = Query(None, description="Tanggal mulai (bisa: 2025-10-20 / 20-10-2025 / 20 Okt 2025)"),
    end_date: Optional[str] = Query(None, description="Tanggal akhir (bisa: 2025-10-31 / 31-10-2025 / 31 Okt 2025)"),
):
    def parse_date(date_str: str) -> Optional[date]:
        """Parser fleksibel untuk berbagai format tanggal"""
        if not date_str:
            return None
        formats = [
            "%Y-%m-%d",   # 2025-10-31
            "%d-%m-%Y",   # 31-10-2025
            "%d/%m/%Y",   # 31/10/2025
            "%d %b %Y",   # 31 Okt 2025
            "%d %B %Y",   # 31 Oktober 2025
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt).date()
            except ValueError:
                continue
        print(f"⚠️ Format tanggal tidak dikenal: {date_str}")
        return None

    query = db.query(models.MaterialConsume)

    # ✅ Filter tanggal kalau dikirim dari frontend
    if start_date and end_date:
        start = parse_date(start_date)
        end = parse_date(end_date)
        if start and end:
            query = query.filter(models.MaterialConsume.tanggal.between(start, end))
        else:
            print(f"⚠️ Gagal parsing tanggal: {start_date} / {end_date}")

    # ✅ Urutkan berdasarkan tanggal terbaru
    data = query.order_by(models.MaterialConsume.tanggal.desc()).limit(50).all()

    if not data:
        return []

    item_ids = list({r.item_id for r in data})
    user_ids = list({r.user_id for r in data})

    # 🔹 Ambil nama item dari Item Service
    item_map = {}
    try:
        resp_item = requests.post(
            "http://192.168.75.115:8001/items/batch",
            json={"ids": item_ids},
            timeout=5
        )
        if resp_item.ok:
            item_map = {i["id"]: i["nama"] for i in resp_item.json()}
    except Exception as e:
        print("Gagal ambil data item:", e)

    # 🔹 Ambil nama user dari User Service
    user_map = {}
    try:
        resp_user = requests.post(
            "http://192.168.75.115:8000/users/batch",
            json={"ids": user_ids},
            timeout=5
        )
        if resp_user.ok:
            user_map = {u["id"]: u["nama"] for u in resp_user.json()}
    except Exception as e:
        print("Gagal ambil data user:", e)

    # 🔹 Gabungkan hasil laporan
    return [
        {
            "id": r.id,
            "nama_barang": item_map.get(r.item_id, "-"),
            "qty": r.jumlah,
            "keperluan": r.keperluan,
            "tanggal": (
                r.tanggal.strftime("%Y-%m-%d")
                if isinstance(r.tanggal, (datetime, date))
                else r.tanggal
            ),
            "nama_user": user_map.get(r.user_id, "-"),
        }
        for r in data
    ]
