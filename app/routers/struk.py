"""Struk pembayaran: disimpan di MySQL dan disalin sebagai berkas di perangkat.

Aplikasi memanggil `POST /struk` saat pengguna menekan tombol simpan struk,
sehingga daftar "Struk tersimpan" selalu sama dengan isi basis data dan tidak
bergantung pada berkas lokal saja.
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Order, Product, Struk, User
from .orders import current_user

router = APIRouter(prefix="/struk", tags=["struk"])

LABEL_BAYAR = {"sudah_dibayar": "Sudah dibayar", "belum_dibayar": "Belum dibayar"}
WITA = timezone(timedelta(hours=7))


class StrukIn(BaseModel):
    order_id: int


def ringkas(struk: Struk) -> dict:
    return {
        "id": struk.id,
        "order_id": struk.order_id,
        "nama_berkas": struk.nama_berkas,
        "total_harga": struk.total_harga,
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


@router.post("")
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
            dibuat_pada=waktu,
        )
        db.add(struk)
    db.commit()
    db.refresh(struk)
    return {**ringkas(struk), "isi": struk.isi}


@router.get("")
def daftar_struk(q: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Struk).where(Struk.user_id == user.id)
    if q.strip():
        query = query.where(Struk.nama_berkas.ilike(f"%{q.strip()}%"))
    rows = list(db.scalars(query.order_by(Struk.dibuat_pada.desc(), Struk.id.desc())).all())
    return [ringkas(x) for x in rows]


@router.get("/{struk_id}")
def detail_struk(struk_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    struk = db.get(Struk, struk_id)
    if not struk or struk.user_id != user.id:
        raise HTTPException(404, "Struk tidak ditemukan")
    return {**ringkas(struk), "isi": struk.isi}


@router.delete("/{struk_id}")
def hapus_struk(struk_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    struk = db.get(Struk, struk_id)
    if not struk or struk.user_id != user.id:
        raise HTTPException(404, "Struk tidak ditemukan")
    db.delete(struk)
    db.commit()
    return {"ok": True}
