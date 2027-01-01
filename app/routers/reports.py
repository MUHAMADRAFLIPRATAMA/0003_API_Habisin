import csv, io
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Order, Product, User
from .orders import current_user
router=APIRouter(tags=['laporan'])
@router.get('/pesanan/export.csv')
def export_orders(user: User=Depends(current_user), db: Session=Depends(get_db)):
    query = select(Order).where(Order.user_id == user.id)
    if user.peran == "penjual":
        query = select(Order).join(Product, Product.id == Order.product_id).where(Product.penjual_id == user.id)
    rows=db.scalars(query.order_by(Order.id)).all()
    out=io.StringIO(); writer=csv.writer(out); writer.writerow(['id','product_id','jumlah','total_harga','status','status_bayar'])
    for r in rows: writer.writerow([r.id,r.product_id,r.jumlah,r.total_harga,r.status,r.status_bayar])
    return StreamingResponse(iter([out.getvalue()]), media_type='text/csv', headers={'Content-Disposition':'attachment; filename=pesanan.csv'})
@router.get('/toko')
def shops(db:Session=Depends(get_db)):
    sellers=db.scalars(select(User).where(User.peran=='penjual').order_by(User.nama)).all()
    return [
        {
            'id': s.id,
            'nama': s.nama,
            'alamat': s.alamat,
            'latitude': s.latitude,
            'longitude': s.longitude,
            'produk': list(db.scalars(select(Product).where(Product.penjual_id==s.id,Product.stok>0)).all()),
        }
        for s in sellers
    ]

@router.get('/toko/{seller_id}')
def shop(seller_id:int, db:Session=Depends(get_db)):
    seller=db.get(User,seller_id)
    if not seller or seller.peran!='penjual':
        return {'nama':None,'alamat':None,'latitude':None,'longitude':None,'produk':[]}
    products=db.scalars(select(Product).where(Product.penjual_id==seller_id,Product.stok>0)).all()
    return {
        'id': seller.id,
        'nama': seller.nama,
        'alamat': seller.alamat,
        'latitude': seller.latitude,
        'longitude': seller.longitude,
        'produk': products,
    }
