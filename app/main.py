from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from sqlalchemy import inspect, text
from .config import payment_base_url
from .database import Base, engine
from .routers import auth, products, orders, ai, social, reports, cart, struk

Base.metadata.create_all(bind=engine)
with engine.begin() as connection:
    columns = {column["name"] for column in inspect(engine).get_columns("products")}
    if "penjual_id" not in columns:
        connection.execute(text("ALTER TABLE products ADD COLUMN penjual_id INTEGER NULL"))
        connection.execute(text("CREATE INDEX ix_products_penjual_id ON products (penjual_id)"))
    if "gambar_url" not in columns:
        connection.execute(text("ALTER TABLE products ADD COLUMN gambar_url VARCHAR(500) NULL"))
    if "batas_konsumsi" not in columns:
        connection.execute(text("ALTER TABLE products ADD COLUMN batas_konsumsi VARCHAR(16) NULL"))
    else:
        connection.execute(text("ALTER TABLE products MODIFY COLUMN batas_konsumsi VARCHAR(16) NULL"))
    if "cara_penyimpanan" not in columns:
        connection.execute(text("ALTER TABLE products ADD COLUMN cara_penyimpanan VARCHAR(20) NOT NULL DEFAULT 'suhu_ruang'"))
    order_columns = {column["name"] for column in inspect(engine).get_columns("orders")}
    if "status_bayar" not in order_columns:
        connection.execute(text("ALTER TABLE orders ADD COLUMN status_bayar VARCHAR(20) NOT NULL DEFAULT 'belum_dibayar'"))
    if "payment_code" not in order_columns:
        connection.execute(text("ALTER TABLE orders ADD COLUMN payment_code VARCHAR(64) NULL UNIQUE"))
    if "payment_expires_at" not in order_columns:
        connection.execute(text("ALTER TABLE orders ADD COLUMN payment_expires_at DATETIME NULL"))
    if "checkout_session_id" not in order_columns:
        connection.execute(text("ALTER TABLE orders ADD COLUMN checkout_session_id INTEGER NULL"))
    if inspect(engine).has_table("users"):
        user_columns = {column["name"] for column in inspect(engine).get_columns("users")}
        if "alamat" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN alamat VARCHAR(255) NULL DEFAULT NULL"))
        if "latitude" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN latitude DOUBLE NULL DEFAULT NULL"))
        if "longitude" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN longitude DOUBLE NULL DEFAULT NULL"))
    if inspect(engine).has_table("struk"):
        struk_columns = {column["name"] for column in inspect(engine).get_columns("struk")}
        if "catatan" not in struk_columns:
            connection.execute(text("ALTER TABLE struk ADD COLUMN catatan VARCHAR(500) NOT NULL DEFAULT ''"))
    Base.metadata.create_all(bind=engine)
    if not inspect(engine).has_table("checkout_sessions"):
        Base.metadata.create_all(bind=engine)
    


# Inisialisasi aplikasi FastAPI beserta metadata layanan.
app = FastAPI(title="Habisin API", version="1.0.0")
# Mengizinkan klien web memanggil API dari domain berbeda.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
media_dir = Path(__file__).resolve().parent.parent / "media"
media_dir.mkdir(exist_ok=True)
# Menyajikan berkas unggahan produk melalui jalur /media.
app.mount("/media", StaticFiles(directory=media_dir), name="media")
# Router autentikasi dan katalog produk.
app.include_router(auth.router)
app.include_router(products.router)
# Router pesanan dan keranjang belanja.
app.include_router(orders.router)
# Router ulasan, laporan, struk, dan asisten AI.
app.include_router(ai.router)
app.include_router(social.router)
app.include_router(reports.router)
app.include_router(cart.router)
app.include_router(struk.router)

# Health check untuk Docker dan pemantauan uptime.
@app.get("/health")
def health():
    return {"status": "ok", "service": "habisin-api", "qr_base": payment_base_url()}
