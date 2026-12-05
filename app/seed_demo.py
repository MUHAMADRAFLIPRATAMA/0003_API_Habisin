"""Data demo Habisin.

Menjalankan modul ini akan:
1. Memastikan akun demo pembeli dan penjual tersedia (password diketahui).
2. Menyegarkan produk demo supaya batas konsumsinya masih berlaku dan stoknya
   terisi, sehingga katalog, keranjang, dan pembayaran QR bisa didemokan.

Jalankan di dalam container API:
    docker compose exec api python -m app.seed_demo
atau dari host (venv backend):
    python -m app.seed_demo
"""

from datetime import datetime, timedelta

from sqlalchemy import func, select

from .database import SessionLocal
from .models import Product, User
from .security import hash_password

DEMO_PASSWORD = "habisin123"
DEMO_BUYER = ("Pembeli Demo", "pembeli@habisin.id", "pembeli")
DEMO_SELLER = ("Penjual Demo", "penjual@habisin.id", "penjual")

# (nama, deskripsi, harga_normal, harga_diskon, stok, jenis, penyimpanan, berlaku_jam)
DEMO_PRODUCTS = [
    ("Nasi Goreng Sisa Porsi", "Nasi goreng kampung porsi besar, dimasak pagi ini.", 25000, 12000, 8, "nasi", "suhu_ruang", 6),
    ("Ayam Geprek Pedas", "Ayam geprek sambal bawang dengan nasi hangat.", 22000, 13000, 6, "lauk", "suhu_ruang", 5),
    ("Rendang Daging Sapi", "Rendang empuk masakan rumah, porsi 200 gram.", 35000, 21000, 5, "lauk", "kulkas", 24),
    ("Sop Iga Hangat", "Sop iga dengan kuah bening dan sayuran segar.", 30000, 17000, 4, "lauk", "suhu_ruang", 8),
    ("Gado-gado Sayur", "Gado-gado dengan bumbu kacang dan kerupuk.", 18000, 10000, 7, "sayur", "kulkas", 10),
    ("Es Teh Manis Jumbo", "Es teh manis 500 ml, manisnya bisa dipilih.", 8000, 4000, 20, "minuman", "kulkas", 12),
    ("Susu Kacang Ijo", "Susu kacang ijo segar tanpa pengawet.", 12000, 7000, 12, "minuman", "kulkas", 10),
    ("Pisang Goreng Madu", "Pisang goreng crispy dengan topping madu.", 15000, 8000, 10, "camilan", "suhu_ruang", 7),
    ("Roti Bakar Keju", "Roti bakar isi keju mozzarella, cocok untuk sarapan.", 17000, 9000, 9, "camilan", "suhu_ruang", 9),
    ("Nasi Padang Komplit", "Nasi padang dengan lauk pilihan dan sambal.", 28000, 16000, 6, "nasi", "suhu_ruang", 6),
]


def _get_or_create_user(db, nama: str, email: str, peran: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user:
        if user.peran != peran:
            user.peran = peran
        return user
    user = User(nama=nama, email=email, password_hash=hash_password(DEMO_PASSWORD), peran=peran)
    db.add(user)
    db.commit()
    db.refresh(user)
    print(f"[seed] akun {peran} dibuat: {email} / {DEMO_PASSWORD}")
    return user


def seed() -> None:
    db = SessionLocal()
    try:
        pembeli = _get_or_create_user(db, *DEMO_BUYER)
        penjual = _get_or_create_user(db, *DEMO_SELLER)

        now = datetime.now()
        existing = list(db.scalars(select(Product).order_by(Product.id)).all())
        created = 0
        refreshed = 0

        # Segarkan produk lama: stok diisi ulang dan batas konsumsi digeser ke depan.
        for index, product in enumerate(existing):
            hours = 6 + index * 3
            product.stok = max(product.stok, 15)
            product.batas_konsumsi = (now + timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
            if product.penjual_id is None:
                product.penjual_id = penjual.id
            refreshed += 1

        # Tambahkan produk demo bila katalog masih sedikit.
        needed = max(0, 10 - len(existing))
        for nama, deskripsi, normal, diskon, stok, jenis, simpan, jam in DEMO_PRODUCTS[:needed]:
            db.add(
                Product(
                    nama=nama,
                    deskripsi=deskripsi,
                    harga_normal=normal,
                    harga_diskon=diskon,
                    stok=stok,
                    jenis_makanan=jenis,
                    cara_penyimpanan=simpan,
                    batas_konsumsi=(now + timedelta(hours=jam)).strftime("%Y-%m-%d %H:%M"),
                    penjual_id=penjual.id,
                )
            )
            created += 1

        db.commit()
        total = db.scalar(select(func.count()).select_from(Product))
        print(f"[seed] produk disegarkan: {refreshed}, produk baru: {created}, total produk: {total}")
        print(f"[seed] akun demo -> pembeli: {pembeli.email} | penjual: {penjual.email} | password: {DEMO_PASSWORD}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
