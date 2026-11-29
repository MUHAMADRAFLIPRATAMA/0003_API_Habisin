from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from datetime import datetime, timedelta
import secrets
import base64
import io
import qrcode
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..config import JWT_SECRET, PAYMENT_QR_TTL_SECONDS, payment_base_url
from ..database import get_db
from ..models import CartItem, CheckoutSession, Order, Product, User
from ..schemas import OrderCreate, OrderOut

router = APIRouter(prefix="/pesanan", tags=["pesanan"])
bearer = HTTPBearer()


# Mengambil pengguna aktif dari token Bearer untuk endpoint pesanan.
def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=["HS256"])
        user_id = int(payload.get("sub"))
        if payload.get("type") != "access":
            raise ValueError
    except (JWTError, TypeError, ValueError):
        raise HTTPException(401, "Token tidak valid")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(401, "Pengguna tidak ditemukan")
    return user


# Membuat pesanan dari satu produk dengan validasi stok.
@router.post("", response_model=OrderOut, status_code=201)
def create_order(data: OrderCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.peran != "pembeli":
        raise HTTPException(403, "Akses khusus pembeli")
    # Mengunci baris produk agar stok tidak bentrok saat dua pembeli bersamaan.
    product = db.scalar(select(Product).where(Product.id == data.product_id).with_for_update())
    if not product:
        raise HTTPException(404, "Produk tidak ditemukan")
    if data.jumlah > product.stok:
        raise HTTPException(400, "Stok tidak mencukupi")
    product.stok -= data.jumlah; db.flush()
    order = Order(user_id=user.id, product_id=product.id, jumlah=data.jumlah,
                  total_harga=product.harga_diskon * data.jumlah, status="menunggu",
                  payment_code=secrets.token_urlsafe(24),
                  payment_expires_at=datetime.now() + timedelta(seconds=PAYMENT_QR_TTL_SECONDS))
    while db.scalar(select(Order).where(Order.payment_code == order.payment_code)):
        order.payment_code = secrets.token_urlsafe(24)
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


# Riwayat pesanan pembeli beserta filter kata kunci dan status.
@router.get("/saya", response_model=list[OrderOut])
def my_orders(q: str = "", status: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Order).join(Product).where(Order.user_id == user.id)
    if q.strip():
        query = query.where(Product.nama.ilike(f"%{q.strip()}%"))
    if status:
        query = query.where(Order.status == status)
    result = list(db.scalars(query.order_by(Order.dibuat_pada.desc())).all())
    # Menyinkronkan status bayar pesanan dengan sesi checkout terkait.
    session_ids = {order.checkout_session_id for order in result if order.checkout_session_id is not None}
    paid_session_ids = set()
    if session_ids:
        paid_session_ids = set(db.scalars(select(CheckoutSession.id).where(CheckoutSession.id.in_(session_ids), CheckoutSession.status == "dibayar")).all())
    changed = False
    for order in result:
        if order.checkout_session_id in paid_session_ids and order.status_bayar != "sudah_dibayar":
            order.status_bayar = "sudah_dibayar"
            changed = True
    if changed:
        db.commit()
    return result

# Mengubah pesanan selama statusnya belum dibayar.
@router.put("/{order_id}", response_model=OrderOut)
def update_order(order_id: int, data: OrderCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id: raise HTTPException(404, "Pesanan tidak ditemukan")
    if order.status != "menunggu" or order.status_bayar == "sudah_dibayar": raise HTTPException(400, "Pesanan tidak dapat diubah")
    old = db.scalar(select(Product).where(Product.id == order.product_id).with_for_update())
    new = db.scalar(select(Product).where(Product.id == data.product_id).with_for_update())
    if not new or data.jumlah > new.stok + (order.jumlah if old and old.id == new.id else 0): raise HTTPException(400, "Stok tidak mencukupi")
    if old: old.stok += order.jumlah
    new.stok -= data.jumlah
    order.product_id = new.id; order.jumlah = data.jumlah; order.total_harga = new.harga_diskon * data.jumlah
    db.commit(); db.refresh(order); return order

PAYMENT_PAGE = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pembayaran Habisin</title>
<style>
 *{box-sizing:border-box}
 body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#F7FAF5;color:#1B2A1F;font-family:Poppins,system-ui,-apple-system,"Segoe UI",sans-serif;padding:20px}
 .card{width:100%;max-width:420px;background:#fff;border:1px solid #E4ECE4;border-radius:22px;padding:24px;box-shadow:0 18px 40px rgba(46,125,50,.12)}
 .brand{display:flex;align-items:center;gap:10px;font-weight:700;color:#2E7D32;font-size:18px}
 .dot{width:34px;height:34px;border-radius:12px;background:#2E7D32;color:#fff;display:grid;place-items:center;font-size:16px}
 h1{font-size:20px;margin:18px 0 4px}
 .muted{color:#6B7A6E;font-size:14px;margin:0}
 .total{font-size:32px;font-weight:700;color:#2E7D32;margin:14px 0 6px}
 .row{display:flex;justify-content:space-between;gap:12px;font-size:14px;padding:9px 0;border-bottom:1px dashed #E4ECE4}
 .row:last-of-type{border-bottom:none}
 button{width:100%;margin-top:18px;padding:16px;border:0;border-radius:16px;background:#2E7D32;color:#fff;font-size:16px;font-weight:600;font-family:inherit;cursor:pointer}
 button:disabled{background:#B9C9BC;cursor:not-allowed}
 .status{margin-top:14px;font-size:14px;text-align:center;color:#6B7A6E;min-height:20px}
 .ok{color:#2E7D32;font-weight:600}
 .bad{color:#C0392B;font-weight:600}
 code{font-size:12px;word-break:break-all;color:#6B7A6E}
</style>
</head>
<body>
<main class="card">
  <div class="brand"><span class="dot">H</span> Habisin</div>
  <h1>Pembayaran QR</h1>
  <p class="muted">Konfirmasi pembayaran simulasi untuk pesananmu.</p>
  <p class="total" id="total">&mdash;</p>
  <div class="row"><span>Produk</span><strong id="produk">&mdash;</strong></div>
  <div class="row"><span>Berlaku sampai</span><strong id="exp">&mdash;</strong></div>
  <div class="row"><span>Kode pembayaran</span><code id="kode">&mdash;</code></div>
  <button id="pay" disabled>Memuat&hellip;</button>
  <p class="status" id="status"></p>
</main>
<script>
var kode = "__CODE__";
var info = document.getElementById('status');
var btn = document.getElementById('pay');
function rupiah(v){ return 'Rp' + Number(v || 0).toLocaleString('id-ID'); }
function sisaDetik(exp){
  if(!exp) return 60;
  var t = new Date(String(exp).replace(' ', 'T')).getTime();
  if(isNaN(t)) return 60;
  return Math.max(0, Math.round((t - Date.now()) / 1000));
}
async function muat(){
  try{
    var r = await fetch('/pesanan/bayar-data/' + encodeURIComponent(kode));
    var d = await r.json();
    if(!r.ok){ info.className = 'status bad'; info.textContent = d.detail || 'Kode pembayaran tidak valid'; btn.disabled = true; btn.textContent = 'Tidak tersedia'; return; }
    document.getElementById('total').textContent = rupiah(d.total_harga);
    document.getElementById('produk').textContent = d.produk || '-';
    document.getElementById('kode').textContent = kode;
    document.getElementById('exp').textContent = String(d.berlaku_sampai || '').replace('T', ' ');
    if(d.status_bayar === 'sudah_dibayar'){ info.className = 'status ok'; info.textContent = 'Pembayaran sudah diterima. Kembali ke aplikasi Habisin.'; btn.disabled = true; btn.textContent = 'Sudah dibayar'; return; }
    var s = sisaDetik(d.berlaku_sampai);
    if(s <= 0){ info.className = 'status bad'; info.textContent = 'QR sudah kedaluwarsa. Minta QR baru dari aplikasi.'; btn.disabled = true; btn.textContent = 'Kedaluwarsa'; }
    else { info.className = 'status'; info.textContent = 'Sisa waktu ' + s + ' detik'; btn.disabled = false; btn.textContent = 'Bayar sekarang'; }
  }catch(e){ info.className = 'status bad'; info.textContent = 'Gagal menghubungi server Habisin.'; }
}
btn.onclick = async function(){
  btn.disabled = true; btn.textContent = 'Memproses...';
  try{
    var r = await fetch('/pesanan/bayar/' + encodeURIComponent(kode), {method:'POST'});
    var d = await r.json();
    if(r.ok){ info.className = 'status ok'; info.textContent = 'Pembayaran berhasil. Kembali ke aplikasi Habisin.'; btn.textContent = 'Sudah dibayar'; }
    else { info.className = 'status bad'; info.textContent = d.detail || 'Pembayaran gagal, coba lagi.'; btn.disabled = false; btn.textContent = 'Coba lagi'; }
  }catch(e){ info.className = 'status bad'; info.textContent = 'Pembayaran gagal, periksa koneksi.'; btn.disabled = false; btn.textContent = 'Coba lagi'; }
};
muat();
setInterval(muat, 5000);
</script>
</body>
</html>"""


# Halaman bayar HTML yang terbuka setelah QR dipindai ponsel lain.
@router.get("/bayar/{payment_code}", response_class=HTMLResponse)
def payment_page(payment_code: str):
    return PAYMENT_PAGE.replace("__CODE__", payment_code)

# Data pesanan dalam bentuk JSON untuk halaman bayar.
@router.get("/bayar-data/{payment_code}")
def payment_page_data(payment_code: str, db: Session = Depends(get_db)):
    session = db.scalar(select(CheckoutSession).where(CheckoutSession.payment_code == payment_code))
    if session:
        if session.status != "aktif": raise HTTPException(404, "Kode pembayaran tidak ditemukan")
        if datetime.now() > session.payment_expires_at: raise HTTPException(410, "QR pembayaran sudah kedaluwarsa")
        orders = list(db.scalars(select(Order).where(Order.checkout_session_id == session.id)).all())
        return {"id": session.id, "produk": f"{len(orders)} produk", "total_harga": sum(x.total_harga for x in orders), "status_bayar": "belum_dibayar", "berlaku_sampai": session.payment_expires_at}
    order = db.scalar(select(Order).where(Order.payment_code == payment_code))
    if not order or order.status == "dibatalkan":
        raise HTTPException(404, "Kode pembayaran tidak ditemukan")
    if order.status_bayar == "belum_dibayar" and order.payment_expires_at and datetime.now() > order.payment_expires_at:
        product = db.scalar(select(Product).where(Product.id == order.product_id).with_for_update())
        if product: product.stok += order.jumlah
        order.status = "dibatalkan"
        db.commit()
        raise HTTPException(410, "QR pembayaran sudah kedaluwarsa")
    product = db.get(Product, order.product_id)
    return {"id": order.id, "produk": product.nama if product else None, "total_harga": order.total_harga, "status_bayar": order.status_bayar, "berlaku_sampai": order.payment_expires_at}

# Menandai sesi pembayaran lunas dari halaman bayar.
@router.post("/bayar/{payment_code}")
def pay_by_qr(payment_code: str, db: Session = Depends(get_db)):
    session = db.scalar(select(CheckoutSession).where(CheckoutSession.payment_code == payment_code).with_for_update())
    if session:
        if session.status != "aktif": raise HTTPException(404, "Kode pembayaran tidak ditemukan")
        if datetime.now() > session.payment_expires_at:
            session.payment_code = secrets.token_urlsafe(24); session.payment_expires_at = datetime.now() + timedelta(minutes=1); db.commit()
            raise HTTPException(410, "QR kedaluwarsa, minta QR baru")
        orders = list(db.scalars(select(Order).where(Order.checkout_session_id == session.id).with_for_update()).all())
        for order in orders: order.status_bayar = "sudah_dibayar"
        db.query(Order).filter(Order.checkout_session_id == session.id).update({Order.status_bayar: "sudah_dibayar"}, synchronize_session=False)
        db.query(CartItem).filter(CartItem.user_id == session.user_id).delete(synchronize_session=False)
        session.status = "dibayar"
        db.commit()
        return {"status": "sudah_dibayar", "jumlah_pesanan": len(orders), "session_id": session.id}
    order = db.scalar(select(Order).where(Order.payment_code == payment_code).with_for_update())
    if not order or order.status == "dibatalkan": raise HTTPException(404, "Kode pembayaran tidak ditemukan")
    if order.status_bayar == "sudah_dibayar": return order
    if not order.payment_expires_at or datetime.now() > order.payment_expires_at: raise HTTPException(410, "QR pembayaran sudah kedaluwarsa")
    order.status_bayar = "sudah_dibayar"; db.commit(); db.refresh(order); return order

# Membuat gambar QR pembayaran untuk satu pesanan.
@router.get("/{order_id}/qr")
def payment_qr(order_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """QR pembayaran untuk satu pesanan.

    Pesanan hasil checkout berbagi satu kode pada sesi checkout, jadi QR dibuat
    dari kode sesi tersebut. Bila kode sudah kedaluwarsa, kode baru diterbitkan
    (bukan error) supaya pengguna selalu mendapat QR yang bisa dipindai.
    """
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(404, "Pesanan tidak ditemukan")
    if order.status_bayar == "sudah_dibayar":
        raise HTTPException(400, "Pesanan sudah dibayar")
    if order.status == "dibatalkan":
        raise HTTPException(400, "Pesanan sudah dibatalkan")

    session = db.get(CheckoutSession, order.checkout_session_id) if order.checkout_session_id else None
    if session:
        if session.status != "aktif":
            raise HTTPException(400, "Sesi checkout sudah ditutup")
        if not session.payment_code or not session.payment_expires_at or datetime.now() > session.payment_expires_at:
            session.payment_code = secrets.token_urlsafe(24)
            session.payment_expires_at = datetime.now() + timedelta(seconds=PAYMENT_QR_TTL_SECONDS)
            db.commit(); db.refresh(session)
        code, expires = session.payment_code, session.payment_expires_at
    else:
        if not order.payment_code or not order.payment_expires_at or datetime.now() > order.payment_expires_at:
            order.payment_code = secrets.token_urlsafe(24)
            order.payment_expires_at = datetime.now() + timedelta(seconds=PAYMENT_QR_TTL_SECONDS)
            db.commit(); db.refresh(order)
        code, expires = order.payment_code, order.payment_expires_at

    payload = f"{payment_base_url(request)}/pesanan/bayar/{code}"
    image = qrcode.make(payload); buffer = io.BytesIO(); image.save(buffer, format="PNG")
    return {
        "order_id": order.id,
        "payment_code": code,
        "url": payload,
        "gambar_qr": "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode(),
        "berlaku_sampai": expires,
        "total_harga": order.total_harga,
        "detik_berlaku": PAYMENT_QR_TTL_SECONDS,
    }

# Konfirmasi pembayaran oleh pembeli tanpa memindai QR.
@router.post("/{order_id}/bayar", response_model=OrderOut)
def pay_order(order_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.peran != "pembeli":
        raise HTTPException(403, "Akses khusus pembeli")
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(404, "Pesanan tidak ditemukan")
    if order.status in {"dibatalkan", "selesai"}:
        raise HTTPException(400, "Pesanan tidak dapat dibayar")
    order.status_bayar = "sudah_dibayar"
    db.commit(); db.refresh(order)
    return order


# Pembatalan pesanan disertai pengembalian stok produk.
@router.post("/{order_id}/batal", response_model=OrderOut)
def cancel_order(order_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(404, "Pesanan tidak ditemukan")
    if order.status != "menunggu":
        raise HTTPException(400, "Pesanan tidak dapat dibatalkan")
    product = db.scalar(select(Product).where(Product.id == order.product_id).with_for_update())
    if product:
        product.stok += order.jumlah
    order.status = "dibatalkan"
    db.commit(); db.refresh(order)
    return order

@router.get("/semua", response_model=list[OrderOut])
def all_orders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.peran != "penjual":
        raise HTTPException(403, "Akses khusus penjual")
    query = (
        select(Order)
        .join(Product, Product.id == Order.product_id)
        .where(Product.penjual_id == user.id)
        .order_by(Order.dibuat_pada.desc())
    )
    return list(db.scalars(query).all())

# Perubahan status pesanan oleh penjual.
@router.patch("/{order_id}/status", response_model=OrderOut)
def update_order_status(order_id: int, status: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.peran != "penjual":
        raise HTTPException(403, "Akses khusus penjual")
    if status not in {"diproses", "siap_diambil", "selesai", "dibatalkan"}:
        raise HTTPException(400, "Status pesanan tidak valid")
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(404, "Pesanan tidak ditemukan")
    product_owner = db.get(Product, order.product_id)
    if product_owner and product_owner.penjual_id is not None and product_owner.penjual_id != user.id:
        raise HTTPException(403, "Pesanan bukan milik penjual")
    if order.status in {"selesai", "dibatalkan"}:
        raise HTTPException(400, "Status pesanan sudah final")
    allowed_next = {
        "menunggu": {"diproses", "dibatalkan"},
        "diproses": {"siap_diambil", "dibatalkan"},
        "siap_diambil": {"selesai"},
    }
    if status not in allowed_next.get(order.status, set()):
        raise HTTPException(400, "Urutan status pesanan tidak valid")
    if status == "dibatalkan":
        product = db.scalar(select(Product).where(Product.id == order.product_id).with_for_update())
        if product: product.stok += order.jumlah
    order.status = status
    db.commit(); db.refresh(order)
    return order
