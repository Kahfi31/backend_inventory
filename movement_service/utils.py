import requests
from fastapi import HTTPException
import httpx;
from fastapi import HTTPException

# URL service item (ubah ke alamat sesuai konfigurasi)
ITEM_SERVICE_URL = "http://192.168.75.115:8001"

def update_item_stock(nama_barang: str, jenis: str, quantity: int):
    """
    Update stok di item_service berdasarkan jenis movement.
    - jenis = "pemasukan" ➜ tambah stok
    - jenis = "pengeluaran" ➜ kurangi stok
    """

    try:
        # Ambil item berdasarkan nama
        response = requests.get(f"{ITEM_SERVICE_URL}/items/by_name/{nama_barang}")
        if response.status_code != 200:
            raise HTTPException(status_code=404, detail=f"Item '{nama_barang}' tidak ditemukan di item_service")

        item = response.json()
        item_id = item["id"]

        if jenis.lower() == "pemasukan":
            # Tambahkan stok
            new_quantity = item["quantity"] + quantity
        elif jenis.lower() == "pengeluaran":
            # Kurangi stok
            if item["quantity"] < quantity:
                raise HTTPException(status_code=400, detail=f"Stok {nama_barang} tidak mencukupi untuk dikurangi")
            new_quantity = item["quantity"] - quantity
        else:
            raise HTTPException(status_code=400, detail="Jenis movement harus 'pemasukan' atau 'pengeluaran'")

        # PATCH ke item_service untuk update quantity
        patch_response = requests.patch(
            f"{ITEM_SERVICE_URL}/items/{item_id}/update_quantity",
            json={"quantity": new_quantity}
        )

        if patch_response.status_code != 200:
            raise HTTPException(status_code=patch_response.status_code,
                                detail=f"Gagal memperbarui stok: {patch_response.text}")

        print(f"✅ Stok '{nama_barang}' berhasil diperbarui di item_service.")
        return patch_response.json()

    except Exception as e:
        print(f"❌ Error update stok item: {e}")
        raise HTTPException(status_code=500, detail=str(e))
