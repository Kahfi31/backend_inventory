import httpx

ITEM_SERVICE_URL = "http://192.168.75.115:8001"

# 🔹 Ambil detail item dari Item Service
async def get_item_detail(item_id: int):
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{ITEM_SERVICE_URL}/{item_id}")
            if resp.status_code == 200:
                return resp.json()
            return None
    except Exception as e:
        print(f"❌ Gagal ambil item detail: {e}")
        return None

# 🔹 Kurangi stok item
async def update_item_stock(item_id: int, jumlah: int):
    """
    Hanya mengurangi stok (pengeluaran)
    """
    try:
        payload = {"pengeluaran": jumlah}  # hanya pengeluaran
        async with httpx.AsyncClient() as client:
            resp = await client.patch(
                f"{ITEM_SERVICE_URL}/{item_id}/update_quantity",
                json=payload,
                timeout=5
            )
            if resp.status_code == 200:
                return True
            print(f"❌ Gagal update stok: {resp.status_code}, {resp.text}")
            return False
    except Exception as e:
        print(f"❌ Error update stok: {e}")
        return False

# 🔹 Ambil beberapa item sekaligus (batch)
async def get_items_by_ids(ids: list[int]):
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(f"{ITEM_SERVICE_URL}/batch", json={"ids": ids}, timeout=5)
            if resp.status_code == 200:
                return resp.json()
            return []
    except Exception as e:
        print(f"❌ Gagal ambil batch items: {e}")
        return []
