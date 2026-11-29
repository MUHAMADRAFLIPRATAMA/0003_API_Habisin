from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pathlib import Path
from datetime import datetime
from uuid import uuid4
from .orders import current_user
from ..models import User
from sqlalchemy import select, exists, or_, asc, desc
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Product, Order
from ..schemas import ProductIn, ProductOut

router = APIRouter(prefix="/produk", tags=["produk"])
MEDIA_DIR = Path(__file__).resolve().parent.parent.parent / "media"

# Unggah gambar produk dengan validasi tipe dan ukuran berkas.
@router.post("/{product_id}/gambar")
async def upload_image(product_id: int, file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.peran != "penjual":
        raise HTTPException(403, "Akses khusus penjual")
    product = db.get(Product, product_id)
    if not product or (product.penjual_id is not None and product.penjual_id != user.id):
        raise HTTPException(404, "Produk tidak ditemukan")
    # Tipe gambar yang diterima unggahan produk.
    allowed = {"image/jpeg", "image/png", "image/webp"}
    if file.content_type not in allowed:
        raise HTTPException(415, "Format gambar tidak didukung")
    content = await file.read()
    # Batas ukuran unggahan 5 MB per gambar.
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "Ukuran gambar terlalu besar")
    # Pemeriksaan tanda tangan berkas, bukan hanya header MIME.
    signatures = {
        "image/jpeg": lambda b: b.startswith(b"\\xff\\xd8\\xff"),
        "image/png": lambda b: b.startswith(b"\\x89PNG\\r\\n\\x1a\\n"),
        "image/webp": lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP",
    }
    if not signatures[file.content_type](content):
        raise HTTPException(415, "Isi file bukan gambar yang valid")
    MEDIA_DIR.mkdir(exist_ok=True)
    suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[file.content_type]
    filename = f"{uuid4().hex}{suffix}"
    (MEDIA_DIR / filename).write_bytes(content)
    product.gambar_url = f"/media/{filename}"
    db.commit()
    return {"gambar_url": product.gambar_url}

# Daftar produk milik penjual yang sedang masuk.
@router.get("/penjual", response_model=list[ProductOut])
def list_my_products(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.peran != "penjual":
        raise HTTPException(403, "Akses khusus penjual")
    return list(db.scalars(select(Product).where(Product.penjual_id == user.id)).all())

# Katalog publik dengan pencarian, filter jenis, dan urutan harga.
@router.get("", response_model=list[ProductOut])
def list_products(q: str = "", jenis_makanan: str | None = None, sort: str = "terbaru", db: Session = Depends(get_db)):
    # Produk yang melewati batas konsumsi atau stoknya habis tidak ditampilkan
    # di katalog pembeli, tetapi datanya tidak dihapus/dinihilkan supaya penjual
    # tetap bisa memperbarui stok dan riwayat pesanan tidak rusak.
    # Produk yang melewati batas konsumsi disembunyikan dari katalog.
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    term = f"%{q.strip()}%"
    query = select(Product).where(
        or_(Product.nama.ilike(term), Product.deskripsi.ilike(term), Product.jenis_makanan.ilike(term)),
        Product.stok > 0,
        or_(Product.batas_konsumsi.is_(None), Product.batas_konsumsi >= now),
    )
    # Filter jenis makanan pada katalog.
    if jenis_makanan:
        query = query.where(Product.jenis_makanan == jenis_makanan)
    if sort == "termurah": query = query.order_by(asc(Product.harga_diskon))
    elif sort == "termahal": query = query.order_by(desc(Product.harga_diskon))
    elif sort == "terdekat": query = query.order_by(asc(Product.batas_konsumsi))
    return list(db.scalars(query).all())

# Menambah produk baru oleh penjual.
@router.post("", response_model=ProductOut, status_code=201)
def create_product(data: ProductIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.peran != "penjual":
        raise HTTPException(403, "Akses khusus penjual")
    product = Product(**data.model_dump(), penjual_id=user.id); db.add(product); db.commit(); db.refresh(product); return product

# Detail satu produk untuk layar detail.
@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product: raise HTTPException(404, "Produk tidak ditemukan")
    return product

# Mengubah produk milik penjual sendiri.
@router.put("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, data: ProductIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.peran != "penjual":
        raise HTTPException(403, "Akses khusus penjual")
    product = db.get(Product, product_id)
    if not product: raise HTTPException(404, "Produk tidak ditemukan")
    if product.penjual_id is not None and product.penjual_id != user.id:
        raise HTTPException(403, "Produk bukan milik penjual")
    for key, value in data.model_dump().items(): setattr(product, key, value)
    db.commit(); db.refresh(product)
    return product

# Menghapus produk milik penjual sendiri.
@router.delete("/{product_id}", response_model=ProductOut)
def delete_product(product_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.peran != "penjual":
        raise HTTPException(403, "Akses khusus penjual")
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Produk tidak ditemukan")
    if product.penjual_id is not None and product.penjual_id != user.id:
        raise HTTPException(403, "Produk bukan milik penjual")
    has_orders = db.scalar(select(exists().where(Order.product_id == product_id)))
    if has_orders:
        product.stok = 0
        db.commit()
        db.refresh(product)
        return product
    db.delete(product)
    db.commit()
    return product
