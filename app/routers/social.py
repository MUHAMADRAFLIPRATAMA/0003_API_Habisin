from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Favorite, Review, Product, Order, User
from .orders import current_user
from ..schemas import ProductOut

class FavoriteOut(BaseModel):
    id: int
    product_id: int
    catatan: str = ""
    product: ProductOut

    model_config = {"from_attributes": True}


def favorite_out(item: Favorite) -> FavoriteOut:
    return FavoriteOut(id=item.id, product_id=item.product_id, catatan=item.catatan, product=item.product)

router = APIRouter(tags=["favorit-ulasan"])
class FavoriteIn(BaseModel): catatan: str = Field(default="", max_length=255)
class ReviewIn(BaseModel): rating: int = Field(ge=1, le=5); komentar: str = Field(default="", max_length=2000)

@router.get("/favorit", response_model=list[FavoriteOut])
def list_favorites(q: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Favorite).join(Product).where(Favorite.user_id == user.id)
    if q.strip():
        query = query.where(Product.nama.ilike(f"%{q.strip()}%"))
    items = list(db.scalars(query.order_by(Favorite.id.desc())).all())
    return [favorite_out(item) for item in items]

@router.put("/favorit/{favorite_id}")
def update_favorite(favorite_id: int, data: FavoriteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.get(Favorite, favorite_id)
    if not item or item.user_id != user.id:
        raise HTTPException(404, "Favorit tidak ditemukan")
    item.catatan = data.catatan
    db.commit(); db.refresh(item)
    return favorite_out(item)

@router.post("/favorit/{product_id}")
def add_favorite(product_id: int, data: FavoriteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.peran != "pembeli": raise HTTPException(403, "Akses khusus pembeli")
    if not db.get(Product, product_id): raise HTTPException(404, "Produk tidak ditemukan")
    found = db.scalar(select(Favorite).where(and_(Favorite.user_id == user.id, Favorite.product_id == product_id)))
    if found: return found
    item = Favorite(user_id=user.id, product_id=product_id, catatan=data.catatan); db.add(item); db.commit(); db.refresh(item); return item

@router.delete("/favorit/{favorite_id}")
def delete_favorite(favorite_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.get(Favorite, favorite_id)
    if not item or item.user_id != user.id: raise HTTPException(404, "Favorit tidak ditemukan")
    db.delete(item); db.commit(); return {"ok": True}

@router.get("/ulasan")
def list_reviews(product_id: int | None = None, q: str = "", rating: int | None = None, db: Session = Depends(get_db)):
    query = select(Review).join(Product).order_by(Review.id.desc())
    if product_id:
        query = query.where(Review.product_id == product_id)
    if q.strip():
        query = query.where(Review.komentar.ilike(f"%{q.strip()}%"))
    if rating is not None:
        if rating < 1 or rating > 5:
            raise HTTPException(422, "Rating tidak valid")
        query = query.where(Review.rating == rating)
    return list(db.scalars(query).all())

@router.put("/ulasan/{review_id}")
def update_review(review_id: int, data: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.get(Review, review_id)
    if not item or item.user_id != user.id:
        raise HTTPException(404, "Ulasan tidak ditemukan")
    item.rating = data.rating
    item.komentar = data.komentar
    db.commit(); db.refresh(item)
    return item

@router.get("/ulasan/saya")
def my_reviews(q: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Review).join(Product).where(Review.user_id == user.id)
    if q.strip():
        query = query.where(Product.nama.ilike(f"%{q.strip()}%"))
    return list(db.scalars(query.order_by(Review.id.desc())).all())

@router.delete("/ulasan/{review_id}")
def delete_review(review_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.get(Review, review_id)
    if not item or item.user_id != user.id: raise HTTPException(404, "Ulasan tidak ditemukan")
    db.delete(item); db.commit(); return {"ok": True}

@router.post("/ulasan/{order_id}")
def add_review(order_id: int, data: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id or order.status != "selesai": raise HTTPException(400, "Ulasan hanya untuk pesanan selesai")
    if db.scalar(select(Review).where(Review.order_id == order_id)): raise HTTPException(409, "Pesanan sudah diulas")
    item = Review(order_id=order.id, user_id=user.id, product_id=order.product_id, rating=data.rating, komentar=data.komentar); db.add(item); db.commit(); db.refresh(item); return item
