"""Struk pembayaran: disimpan di MySQL dan disalin sebagai berkas di perangkat.

Aplikasi memanggil `POST /struk` saat pengguna menekan tombol simpan struk,
sehingga daftar "Struk tersimpan" selalu sama dengan isi basis data dan tidak
bergantung pada berkas lokal saja.
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Order, Product, Struk, User
from .orders import current_user

router = APIRouter(prefix="/struk", tags=["struk"])

LABEL_BAYAR = {"sudah_dibayar": "Sudah dibayar", "belum_dibayar": "Belum dibayar"}
WITA = timezone(timedelta(hours=7))


class StrukIn(BaseModel):
    order_id: int


class StrukUpdate(BaseModel):
    catatan: str = Field(default="", max_length=500)


class StrukOut(BaseModel):
    id: int
    order_id: int
    nama_berkas: str
    total_harga: int
    catatan: str = ""
    dibuat_pada: datetime
    isi: str | None = None

    model_config = {"from_attributes": True}


def ringkas(struk: Struk) -> dict:
    return {
        "id": struk.id,
        "order_id": struk.order_id,
        "nama_berkas": struk.nama_berkas,
        "total_harga": struk.total_harga,
        "catatan": struk.catatan or "",
        "dibuat_pada": struk.dibuat_pada,
    }


def rupiah(nilai: int) -> str:
    return "Rp" + f"{int(nilai or 0):,}".replace(",", ".")


def isi_struk(order: Order, produk: Product | None, waktu: datetime) -> str:
    return "\n".join(
        [
            "HABISIN",
            "================================",
            f"No. pesanan  : {order.id}",
            f"Produk       : {produk.nama if produk else '-'}",
            f"Jumlah       : {order.jumlah}",
            f"Total        : {rupiah(order.total_harga)}",
            f"Status bayar : {LABEL_BAYAR.get(order.status_bayar, order.status_bayar)}",
            f"Disimpan     : {waktu.strftime('%d %b %Y %H:%M')}",
            "================================",
            "Terima kasih sudah menyelamatkan makanan.",
        ]
    )


@router.post("", response_model=StrukOut)
def simpan_struk(data: StrukIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = db.get(Order, data.order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(404, "Pesanan tidak ditemukan")
    produk = db.get(Product, order.product_id) if order.product_id else None
    waktu = datetime.now(WITA).replace(tzinfo=None)
    nama_berkas = f"struk-{order.id}.txt"
    isi = isi_struk(order, produk, waktu)

    struk = db.scalar(select(Struk).where(Struk.user_id == user.id, Struk.order_id == order.id))
    if struk:
        struk.isi = isi
        struk.total_harga = order.total_harga
        struk.nama_berkas = nama_berkas
        struk.dibuat_pada = waktu
    else:
        struk = Struk(
            user_id=user.id,
            order_id=order.id,
            nama_berkas=nama_berkas,
            isi=isi,
            total_harga=order.total_harga,
            catatan="",
            dibuat_pada=waktu,
        )
        db.add(struk)
    db.commit()
    db.refresh(struk)
    return {**ringkas(struk), "isi": struk.isi}


@router.get("", response_model=list[StrukOut])
def daftar_struk(q: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Struk).where(Struk.user_id == user.id)
    term = q.strip()
    if term:
        pola = f"%{term}%"
        query = query.where(or_(Struk.nama_berkas.ilike(pola), Struk.catatan.ilike(pola)))
    rows = list(db.scalars(query.order_by(Struk.dibuat_pada.desc(), Struk.id.desc())).all())
    return [ringkas(x) for x in rows]


@router.get("/{struk_id}", response_model=StrukOut)
def detail_struk(struk_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    struk = db.get(Struk, struk_id)
    if not struk or struk.user_id != user.id:
        raise HTTPException(404, "Struk tidak ditemukan")
    return {**ringkas(struk), "isi": struk.isi}


@router.put("/{struk_id}", response_model=StrukOut)
def ubah_struk(struk_id: int, data: StrukUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    struk = db.get(Struk, struk_id)
    if not struk:
        raise HTTPException(404, "Struk tidak ditemukan")
    if struk.user_id != user.id:
        raise HTTPException(403, "Anda tidak memiliki akses ke struk ini")
    struk.catatan = data.catatan.strip()
    db.commit()
    db.refresh(struk)
    return {**ringkas(struk), "isi": struk.isi}


@router.delete("/{struk_id}")
def hapus_struk(struk_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    struk = db.get(Struk, struk_id)
    if not struk or struk.user_id != user.id:
        raise HTTPException(404, "Struk tidak ditemukan")
    db.delete(struk)
    db.commit()
    return {"ok": True}
