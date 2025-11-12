import os
import httpx
from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import extract, func, case
from datetime import datetime, date, timedelta
from dotenv import load_dotenv
from typing import Optional
from database import engine, get_db
from models import Base, InventoryMovement
from schemas import MovementCreate, MovementResponse

load_dotenv()

# ============================================================
# 🔧 Konfigurasi dasar
# ============================================================
Base.metadata.create_all(bind=engine)
app = FastAPI(title="Inventory Movement Service")

INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://192.168.75.115:8001")
INVENTORY_TOKEN = os.getenv("INVENTORY_SERVICE_TOKEN", "")


async def find_item_id_by_name(keyword: str) -> int | None:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(f"{INVENTORY_SERVICE_URL}/items/")
        if resp.status_code != 200:
            print(f"[DEBUG] Gagal fetch items: {resp.status_code}")
            return None
        items = resp.json()
        keyword = keyword.lower()
        for item in items:
            if keyword in item.get("nama", "").lower():
                return item.get("id")
    return None

# ============================================================
# 🔹 Helper: Update stok di Inventory Service
# ============================================================
async def update_item_stock(item_id: int, quantity: int, jenis: str):
    """Update stok barang di Inventory Service sesuai jenis movement"""
    async with httpx.AsyncClient(timeout=10) as client:
        url = f"{INVENTORY_SERVICE_URL}/items/{item_id}/update_quantity"
        payload = {
            "pemasukan": quantity if jenis == "pemasukan" else 0,
            "pengeluaran": quantity if jenis == "pengeluaran" else 0
        }
        headers = {"Authorization": f"Bearer {INVENTORY_TOKEN}"} if INVENTORY_TOKEN else {}

        print(f"[DEBUG] Update stok URL: {url}")
        print(f"[DEBUG] Payload: {payload}")

        resp = await client.patch(url, json=payload, headers=headers)
        print(f"[DEBUG] Update stok status={resp.status_code}, resp={resp.text}")

        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=f"Gagal update stok: {resp.text}")


# ============================================================
# 🔹 Endpoint: Buat movement (pemasukan/pengeluaran)
# ============================================================
@app.post("/movements/", response_model=MovementResponse, status_code=201)
async def create_movement(mv: MovementCreate, db: Session = Depends(get_db)):
    if mv.jenis not in ("pemasukan", "pengeluaran"):
        raise HTTPException(status_code=400, detail="Jenis harus 'pemasukan' atau 'pengeluaran'")

    # 1️⃣ Dapatkan item_id
    item_id = mv.item_id
    if not item_id:
        item_id = await find_item_id_by_name(mv.nama)
        if not item_id:
            raise HTTPException(status_code=404, detail=f"Item '{mv.nama}' tidak ditemukan")

    # 2️⃣ Ambil detail item dari Inventory Service
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(f"{INVENTORY_SERVICE_URL}/items/{item_id}")
        if resp.status_code != 200:
            raise HTTPException(status_code=404, detail=f"Item ID {item_id} tidak ditemukan di Inventory Service")

        item_data = resp.json()
        nama_barang = item_data.get("nama", mv.nama)
        stok_saat_ini = int(item_data.get("quantity", 0))

    print("🔎 ITEM DATA:", item_data)

    # 3️⃣ Validasi stok sebelum update
    if mv.jenis == "pengeluaran" and stok_saat_ini < mv.quantity:
        raise HTTPException(
            status_code=400,
            detail=f"Stok tidak mencukupi (tersedia {stok_saat_ini}, diminta {mv.quantity})"
        )

    # 4️⃣ Update stok di Inventory Service (hanya sekali)
    await update_item_stock(item_id, mv.quantity, mv.jenis)

    # 5️⃣ Simpan pergerakan ke database
    movement = InventoryMovement(
        nama_barang=nama_barang,
        jenis=mv.jenis,
        quantity=mv.quantity
    )
    db.add(movement)
    db.commit()
    db.refresh(movement)
    print("[DEBUG] Commit berhasil disimpan ke DB")

    return MovementResponse(
        id=movement.id,
        nama=movement.nama_barang,
        jenis=movement.jenis,
        quantity=movement.quantity,
        created_at=movement.created_at,
        user_id=movement.user_id,
        item_id=item_id,
    )


# ============================================================
# 🔹 Endpoint: List semua movement
# ============================================================
@app.get("/movements/", response_model=list[MovementResponse])
def list_movements(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    rows = (
        db.query(InventoryMovement)
        .order_by(InventoryMovement.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return rows


# ============================================================
# 🔹 Endpoint: Laporan bulanan
# ============================================================
@app.get("/reports/monthly_movements")
def get_monthly_movements(
    year: int = datetime.now().year,
    db: Session = Depends(get_db)
):
    """
    🔹 Laporan pergerakan stok bulanan (pemasukan & pengeluaran)
    - Dikelompokkan berdasarkan nama_barang dan bulan
    - Disertai rekap total per bulan
    """

    # --- 1️⃣ Ambil total pemasukan & pengeluaran per item per bulan ---
    per_item = (
        db.query(
            InventoryMovement.nama_barang.label("item"),
            extract("month", InventoryMovement.created_at).label("bulan"),
            func.sum(
                case(
                    (InventoryMovement.jenis == "pemasukan",
                     InventoryMovement.quantity),
                    else_=0,
                )
            ).label("total_in"),
            func.sum(
                case(
                    (InventoryMovement.jenis == "pengeluaran",
                     InventoryMovement.quantity),
                    else_=0,
                )
            ).label("total_out"),
        )
        .filter(extract("year", InventoryMovement.created_at) == year)
        .group_by("item", "bulan")
        .order_by("item", "bulan")
        .all()
    )

    if not per_item:
        raise HTTPException(status_code=404, detail=f"Belum ada data movement untuk tahun {year}")

    # --- 2️⃣ Susun data per item ---
    items = {}
    for row in per_item:
        item = row.item
        bulan = f"{year}-{int(row.bulan):02d}"

        if item not in items:
            items[item] = {"pemasukan": {}, "pengeluaran": {}}

        items[item]["pemasukan"][bulan] = int(row.total_in or 0)
        items[item]["pengeluaran"][bulan] = int(row.total_out or 0)

    # --- 3️⃣ Buat rekap total semua item per bulan ---
    total_per_bulan = (
        db.query(
            extract("month", InventoryMovement.created_at).label("bulan"),
            func.sum(
                case(
                    (InventoryMovement.jenis == "pemasukan",
                     InventoryMovement.quantity),
                    else_=0,
                )
            ).label("total_in"),
            func.sum(
                case(
                    (InventoryMovement.jenis == "pengeluaran",
                     InventoryMovement.quantity),
                    else_=0,
                )
            ).label("total_out"),
        )
        .filter(extract("year", InventoryMovement.created_at) == year)
        .group_by("bulan")
        .order_by("bulan")
        .all()
    )

    total_summary = [
        {
            "bulan": f"{year}-{int(r.bulan):02d}",
            "total_pemasukan": int(r.total_in or 0),
            "total_pengeluaran": int(r.total_out or 0),
        }
        for r in total_per_bulan
    ]

    # --- 4️⃣ Return hasil lengkap ---
    return {
        "tahun": year,
        "items": list(items.keys()),
        "pemasukan": {k: v["pemasukan"] for k, v in items.items()},
        "pengeluaran": {k: v["pengeluaran"] for k, v in items.items()},
        "summary_total": total_summary,
    }

@app.get("/reports/latest_movements")
def get_latest_movements(
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    start_date: Optional[str] = Query(None, description="Tanggal mulai (bisa: 2025-10-20 / 20-10-2025 / 20 Okt 2025)"),
    end_date: Optional[str] = Query(None, description="Tanggal akhir (bisa: 2025-10-31 / 31-10-2025 / 31 Okt 2025)"),
):
    offset = (page - 1) * limit

    # 🔹 Parser fleksibel untuk berbagai format tanggal
    def parse_date(date_str: str) -> Optional[datetime]:
        if not date_str:
            return None
        formats = [
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%d %b %Y",
            "%d %B %Y",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        print(f"⚠️ Format tanggal tidak dikenal: {date_str}")
        return None

    # 🔹 Query dasar
    query = db.query(InventoryMovement)

    # 🔹 Filter tanggal (inclusive)
    if start_date and end_date:
        start = parse_date(start_date)
        end = parse_date(end_date)
        if start and end:
            # ✅ Termasuk hari terakhir (sampai jam 23:59:59)
            end = end.replace(hour=23, minute=59, second=59)
            query = query.filter(
                InventoryMovement.created_at.between(start, end)
            )
        else:
            print(f"⚠️ Gagal parsing tanggal: {start_date} / {end_date}")

    # 🔹 Hitung total data
    total = query.count()

    # 🔹 Ambil data dengan pagination & urut terbaru
    movements = (
        query.order_by(InventoryMovement.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    # 🔹 Format hasil agar konsisten dengan endpoint material_consume
    result = [
        {
            "id": m.id,
            "nama_barang": m.nama_barang or "-",
            "quantity": m.quantity,
            "jenis": m.jenis,
            "tanggal": (
                m.created_at.strftime("%Y-%m-%d")
                if isinstance(m.created_at, (datetime, date))
                else str(m.created_at)
            ),
        }
        for m in movements
    ]

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "pages": (total + limit - 1) // limit if total > 0 else 1,
        "data": result,
    }