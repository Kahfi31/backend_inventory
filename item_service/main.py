from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime
from database import get_db, engine
from models import Item, Base, ItemUsage
from schemas import ItemCreate, ItemResponse
from sqlalchemy import func
from dateutil.relativedelta import relativedelta
import pandas as pd
import re
import os
import numpy as np


# 🔹 Buat semua tabel otomatis
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Item Service + Forecast")

# ======================
# 🔹 Helper: Load Forecast File
# ======================
def load_forecast():
    path = "forecast_arima_nonmusiman_cyclic_5tahun.pkl"
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="File forecast tidak ditemukan.")
    try:
        df = pd.read_pickle(path)
        return df
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal membaca file forecast: {e}")


# ======================
# 🔹 Helper: Status Otomatis
# ======================
def get_status_by_quantity(qty: int, max_stock: int = 20000) -> str:
    if qty <= 0:
        return "habis"
    percent = (qty / max_stock) * 100
    if percent <= 30:
        return "habis"
    elif percent <= 50:
        return "hampir_habis"
    else:
        return "tersedia"

# ======================
# 🔹 Helper: SKU Otomatis
# ======================
def generate_sku(nama: str) -> str:
    nama = nama.lower().strip()
    if "dvd" in nama and "47" in nama: return "5047"
    if "dvd" in nama and "85" in nama: return "5085"
    if "clip" in nama and "260" in nama: return "5260"
    if "clip" in nama and "280" in nama: return "5280"
    if "label" in nama and "amplop" in nama: return "5006"
    if "label" in nama and "cd" in nama: return "5003"
    if "pocket" in nama and "cd" in nama: return "5004"
    if "hvs" in nama and "a4" in nama: return "5007"
    if "tinta" in nama or "printer" in nama: return "5009"
    if "label" in nama: return "5008"
    if "amplop" in nama: return "5005"
    if "cd" in nama: return "5001"
    return "9999"

# ======================
# 🔹 CRUD Item
# ======================
# ============================================================
# 🔹 Tambah Barang Baru
# ============================================================
@app.post("/items", response_model=ItemResponse, status_code=201)
def create_item(item: ItemCreate, db: Session = Depends(get_db)):
    # Cek apakah nama barang sudah ada
    existing = db.query(Item).filter(Item.nama.ilike(item.nama)).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Barang '{item.nama}' sudah ada")

    # Generate SKU otomatis
    auto_sku = generate_sku(item.nama)

    # Buat record item baru
    db_item = Item(
        nama=item.nama,
        quantity=item.quantity or 0,
        sku=auto_sku
    )
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


# ============================================================
# 🔹 Ambil Semua Barang
# ============================================================
@app.get("/items", response_model=List[ItemResponse])
def get_items(db: Session = Depends(get_db)):
    items = db.query(Item).order_by(Item.id.asc()).all()
    return items


# ============================================================
# 🔹 Ambil Barang Berdasarkan ID
# ============================================================
@app.get("/items/{item_id}", response_model=ItemResponse)
def get_item(item_id: int, db: Session = Depends(get_db)):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=404,
            detail=f"Barang dengan ID {item_id} tidak ditemukan di Item Service"
        )
    return item

# ======================
# 🔹 Update Quantity
# ======================
@app.patch("/items/{item_id}/update_quantity", response_model=ItemResponse)
def update_item_quantity(item_id: int, payload: dict, db: Session = Depends(get_db)):
    """
    Update stok berdasarkan stok terkini + pemasukan - pengeluaran
    """
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail=f"Barang dengan ID {item_id} tidak ditemukan")

    try:
        pemasukan = int(payload.get("pemasukan", 0))
        pengeluaran = int(payload.get("pengeluaran", 0))
    except:
        raise HTTPException(status_code=400, detail="Parameter harus angka")

    # Hitung delta dari pemasukan dan pengeluaran
    delta = pemasukan - pengeluaran
    stok_akhir = item.quantity + delta

    # Validasi supaya stok tidak negatif
    if stok_akhir < 0:
        raise HTTPException(
            status_code=400,
            detail=f"Stok tidak mencukupi. Stok saat ini: {item.quantity}, diminta dikurangi: {pengeluaran}"
        )

    # Update stok dan status
    item.quantity = stok_akhir
    item.is_available = get_status_by_quantity(stok_akhir)

    db.commit()
    db.refresh(item)
    return item


# ======================
# 🔹 Ringkasan Stok
# ======================
@app.get("/summary")
def get_item_summary(db: Session = Depends(get_db)):
    items = db.query(Item).order_by(Item.nama).all()
    return [
        {
            "id": i.id,
            "nama": i.nama,
            "stok": i.quantity,
            "sku": i.sku,
            "status": get_status_by_quantity(i.quantity)
        }
        for i in items
    ]

# ======================
# 🔹 Forecast
# ======================

@app.get("/forecast")
def forecast_items(db: Session = Depends(get_db)):
    forecast_df = load_forecast()
    items = db.query(Item).all()
    result = []

    def normalize_name(n):
        return re.sub(r'[^a-z0-9]', '', str(n).lower())

    forecast_df.columns = [c.lower() for c in forecast_df.columns]

    name_map = {
        "dvd47": "dvdr47gb",
        "dvd85": "dvdr85gb",
        "cd": "cdr",
        "cdr": "cdr",
        "tintaprinter": "tintaprinter",
        "tinta printer": "tintaprinter",
        "amplop": "amplop",
        "labelamplop": "labelamplop",
        "hvsa4": "kertasa4",
        "clip260": "clip260",
        "clip280": "clip280",
        "labelcd": "labelcd",
        "pocketcd": "pocketcd",
    }

    pretty_names = {
        "cd": "CD-R",
        "dvdr47gb": "DVD-R 4.7 GB",
        "dvdr85gb": "DVD-R 8.5 GB",
        "tintaprinter": "Tinta Printer",
        "amplop": "Amplop",
        "labelamplop": "Label Amplop",
        "kertasa4": "Kertas A4",
        "clip260": "Clip 260",
        "clip280": "Clip 280",
        "labelcd": "Label CD",
        "pocketcd": "Pocket CD",
        "spidolbiru": "Spidol Biru",
        "spidolhitam": "Spidol Hitam"
    }

    now = datetime.now()
    start_year = now.year
    start_month = now.month
    six_months_ago = now - relativedelta(months=6)

    for item in items:
        stok_sekarang = item.quantity or 0
        status = get_status_by_quantity(stok_sekarang)

        nama_db = normalize_name(item.nama)
        nama_forecast = name_map.get(nama_db, nama_db)

        forecast_item = forecast_df[
            forecast_df["nama_barang"].apply(lambda x: normalize_name(x)) == nama_forecast
        ].copy()

        # === Ambil data realtime dari ItemUsage (6 bulan terakhir) ===
        usage_q = (
            db.query(
                ItemUsage.month,
                func.sum(ItemUsage.used_quantity).label("jumlah_keluar")
            )
            .filter(ItemUsage.item_id == item.id)
            .filter(ItemUsage.created_at >= six_months_ago)
            .group_by(ItemUsage.month)
            .order_by(ItemUsage.month)
            .all()
        )

        realtime_df = pd.DataFrame(usage_q, columns=["month", "jumlah_keluar"])

        # === Gabungkan data realtime + forecast ===
        if not realtime_df.empty:
            bulan_riil = len(realtime_df)
            rata_realtime = realtime_df["jumlah_keluar"].mean()
            total_realtime = realtime_df["jumlah_keluar"].sum()

            if bulan_riil < 6:
                sisa_forecast = forecast_item.head(6 - bulan_riil)["forecast_pengeluaran"].sum() if not forecast_item.empty else 0
                total_6bulan = total_realtime + sisa_forecast
                rata_pemakaian = total_6bulan / 6
            else:
                total_6bulan = total_realtime
                rata_pemakaian = rata_realtime
        else:
            # Jika belum ada data realtime, pakai forecast sepenuhnya
            rata_pemakaian = forecast_item.head(6)["forecast_pengeluaran"].mean() if not forecast_item.empty else 0
            total_6bulan = forecast_item.head(6)["forecast_pengeluaran"].sum() if not forecast_item.empty else 0

        stok_6bulan = stok_sekarang - total_6bulan

        # === Perhitungan perkiraan habis ===
        perkiraan_habis = "-"
        sisa_stok = stok_sekarang
        if stok_sekarang > 0 and not forecast_item.empty:
            combined_forecast = forecast_item.copy()
            combined_forecast["forecast_pengeluaran"] = combined_forecast["forecast_pengeluaran"].fillna(0)

            for i, row in combined_forecast.iterrows():
                sisa_stok -= float(row["forecast_pengeluaran"])
                if sisa_stok <= 0:
                    bulan_index = (start_month - 1 + i) % 12 + 1
                    tahun_forecast = start_year + ((start_month - 1 + i) // 12)
                    nama_bulan = [
                        "Januari", "Februari", "Maret", "April", "Mei", "Juni",
                        "Juli", "Agustus", "September", "Oktober", "November", "Desember"
                    ][bulan_index - 1]
                    perkiraan_habis = f"{nama_bulan} {tahun_forecast}"
                    break

        tampil_nama = pretty_names.get(item.nama.lower(), item.nama)
        saran = "Stok aman" if status == "tersedia" else "Segera dibeli"

        result.append({
            "nama": tampil_nama,
            "stok_sekarang": int(stok_sekarang),
            "rata_pemakaian": int(round(rata_pemakaian)),
            "total_pengeluaran_6bulan": int(round(total_6bulan)),
            "total_stok_6bulan": int(round(stok_6bulan)),
            "perkiraan_habis": str(perkiraan_habis),
            "status": str(status),
            "saran": str(saran)
        })

    print("\n=== FORECAST HYBRID (REALTIME + FORECAST) COMPLETED SUCCESSFULLY ===")
    return result



# ======================
# 🔹 Batch Get Items
# ======================
@app.post("/items/batch")
def get_items_by_ids(ids: dict, db: Session = Depends(get_db)):
    """
    Mengembalikan daftar item berdasarkan ID list.
    Payload: {"ids": [1,2,3]}
    Response: [{"id":1,"nama":"CD","stok":100}, ...]
    """
    id_list = ids.get("ids", [])
    if not id_list:
        return []

    # Pastikan semua ID integer
    try:
        id_list = [int(i) for i in id_list]
    except:
        raise HTTPException(status_code=400, detail="Semua ID harus angka")

    items = db.query(Item).filter(Item.id.in_(id_list)).all()

    # Kembalikan stok juga agar Material Consume bisa validasi
    return [
        {
            "id": i.id,
            "nama": i.nama,
            "stok": i.quantity,
            "status": get_status_by_quantity(i.quantity)
        }
        for i in items
    ]

