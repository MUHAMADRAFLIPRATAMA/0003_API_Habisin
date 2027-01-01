from datetime import datetime, timezone
from sqlalchemy import DateTime, Double, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

ROLE_VALUES = ("pembeli", "penjual")

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    nama: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(190), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    peran: Mapped[str] = mapped_column(Enum(*ROLE_VALUES), default="pembeli")
    # Foto profil disimpan sebagai berkas di folder media/avatars (penyimpanan lokal).
    foto_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    alamat: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)
    latitude: Mapped[float | None] = mapped_column(Double, nullable=True, default=None)
    longitude: Mapped[float | None] = mapped_column(Double, nullable=True, default=None)
    dibuat_pada: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token: Mapped[str] = mapped_column(String(500), unique=True)
    kedaluwarsa_pada: Mapped[datetime] = mapped_column(DateTime)

class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    nama: Mapped[str] = mapped_column(String(150))
    deskripsi: Mapped[str] = mapped_column(Text, default="")
    harga_normal: Mapped[int] = mapped_column(Integer)
    harga_diskon: Mapped[int] = mapped_column(Integer)
    stok: Mapped[int] = mapped_column(Integer, default=0)
    jenis_makanan: Mapped[str] = mapped_column(String(40), default="lainnya")
    cara_penyimpanan: Mapped[str] = mapped_column(String(20), default="suhu_ruang")
    batas_konsumsi: Mapped[str | None] = mapped_column(String(16), nullable=True)
    gambar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    penjual_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    penjual: Mapped["User | None"] = relationship(foreign_keys=[penjual_id])

    @property
    def penjual_nama(self) -> str | None:
        return self.penjual.nama if self.penjual else None

    @property
    def penjual_alamat(self) -> str | None:
        return self.penjual.alamat if self.penjual else None

    @property
    def penjual_lat(self) -> float | None:
        return self.penjual.latitude if self.penjual else None

    @property
    def penjual_lng(self) -> float | None:
        return self.penjual.longitude if self.penjual else None

class CheckoutSession(Base):
    __tablename__ = "checkout_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    payment_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    payment_expires_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), default="aktif")
    user: Mapped["User"] = relationship()

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    jumlah: Mapped[int] = mapped_column(Integer)
    total_harga: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="menunggu")
    status_bayar: Mapped[str] = mapped_column(String(20), default="belum_dibayar")
    payment_code: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    payment_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    checkout_session_id: Mapped[int | None] = mapped_column(ForeignKey("checkout_sessions.id"), nullable=True, index=True)
    checkout_session: Mapped["CheckoutSession | None"] = relationship()
    dibuat_pada: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    user: Mapped["User"] = relationship()
    product: Mapped["Product"] = relationship()

    @property
    def product_nama(self) -> str | None:
        return self.product.nama if self.product else None

class Favorite(Base):
    __tablename__ = "favorit"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    catatan: Mapped[str] = mapped_column(String(255), default="")
    user: Mapped["User"] = relationship()
    product: Mapped["Product"] = relationship()

class CartItem(Base):
    __tablename__ = "cart_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    jumlah: Mapped[int] = mapped_column(Integer, default=1)
    user: Mapped["User"] = relationship()
    product: Mapped["Product"] = relationship()

class Review(Base):
    __tablename__ = "ulasan"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    rating: Mapped[int] = mapped_column(Integer)
    komentar: Mapped[str] = mapped_column(Text, default="")
    user: Mapped["User"] = relationship()
    product: Mapped["Product"] = relationship()


class Struk(Base):
    """Struk pembayaran yang tersimpan di basis data dan salinannya di perangkat."""

    __tablename__ = "struk"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    nama_berkas: Mapped[str] = mapped_column(String(120))
    isi: Mapped[str] = mapped_column(Text)
    total_harga: Mapped[int] = mapped_column(Integer, default=0)
    catatan: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    dibuat_pada: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    user: Mapped["User"] = relationship()
    order: Mapped["Order"] = relationship()
