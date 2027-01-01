import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_oauth2_token
from jose import JWTError, jwt
from sqlalchemy import delete, func, select

from ..config import GOOGLE_CLIENT_ID, JWT_SECRET, REFRESH_TOKEN_DAYS
from ..security import ALGORITHM
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import RefreshToken, User
from ..schemas import GoogleLoginIn, LoginIn, ProfileUpdate, RegisterIn, TokenOut, UserOut
from ..security import access_token, hash_password, refresh_token, verify_password
from .orders import current_user

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/register", response_model=TokenOut, status_code=201)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == data.email)):
        raise HTTPException(409, "Email sudah terdaftar")
    is_penjual = data.peran == "penjual"
    alamat = (data.alamat.strip() or None) if (is_penjual and data.alamat is not None) else None
    latitude = data.latitude if is_penjual else None
    longitude = data.longitude if is_penjual else None
    user = User(
        nama=data.nama,
        email=data.email,
        password_hash=hash_password(data.password),
        peran=data.peran,
        alamat=alamat,
        latitude=latitude,
        longitude=longitude,
    )
    db.add(user); db.commit(); db.refresh(user)
    return issue_tokens(user, db)

@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Email atau password salah")
    return issue_tokens(user, db)


def verify_google_id_token(token: str) -> dict:
    """Verifikasi ID token Google sebelum memakai datanya untuk login."""
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Login Google belum dikonfigurasi")
    try:
        payload = verify_oauth2_token(token, GoogleRequest(), audience=GOOGLE_CLIENT_ID)
    except (ValueError, TypeError) as exc:
        raise HTTPException(401, "Token Google tidak valid") from exc
    except GoogleAuthError as exc:
        raise HTTPException(503, "Verifikasi token Google gagal") from exc

    email = payload.get("email")
    if (
        payload.get("email_verified") is not True
        or not isinstance(email, str)
        or not email.strip()
        or not isinstance(payload.get("sub"), str)
        or not payload["sub"].strip()
    ):
        raise HTTPException(401, "Token Google tidak valid")
    return payload


@router.post("/google", response_model=TokenOut)
def login_google(data: GoogleLoginIn, db: Session = Depends(get_db)):
    """Login dengan Google ID token; akun baru default sebagai pembeli."""
    payload = verify_google_id_token(data.id_token.strip())
    email = payload["email"].strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if not user:
        nama = str(payload.get("name") or email.split("@", 1)[0] or "Pengguna Google").strip()
        if len(nama) < 2:
            nama = "Pengguna Google"
        user = User(
            nama=nama[:120],
            email=email,
            # Akun Google tidak memiliki password yang diketahui pengguna.
            password_hash=hash_password(secrets.token_urlsafe(32)),
            peran="pembeli",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return issue_tokens(user, db)

# Folder penyimpanan berkas lokal untuk foto profil (media/avatars).
AVATAR_DIR = Path(__file__).resolve().parents[2] / "media" / "avatars"
AVATAR_DIR.mkdir(parents=True, exist_ok=True)
AVATAR_TIPE = {
    "image/jpeg": (".jpg", lambda b: b[:3] == b"\xff\xd8\xff"),
    "image/png": (".png", lambda b: b[:8] == b"\x89PNG\r\n\x1a\n"),
    "image/webp": (".webp", lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP"),
}
AVATAR_MAKS_BYTE = 2 * 1024 * 1024


def profil_out(user: User) -> dict:
    """Bentuk data profil yang dipakai aplikasi dan web."""
    return {
        "id": user.id,
        "nama": user.nama,
        "email": user.email,
        "peran": user.peran,
        "foto_url": f"/media{user.foto_url}" if user.foto_url else None,
        "alamat": user.alamat,
        "latitude": user.latitude,
        "longitude": user.longitude,
    }


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return profil_out(user)


@router.put("/me", response_model=UserOut)
def ubah_profil(data: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Memperbarui nama, email, lokasi toko, dan password pemilik akun."""
    email_lain = db.scalar(select(User).where(User.email == data.email, User.id != user.id))
    if email_lain:
        raise HTTPException(409, "Email sudah dipakai akun lain")

    if data.password_baru:
        if not data.password_lama or not verify_password(data.password_lama, user.password_hash):
            raise HTTPException(400, "Password lama tidak sesuai")
        user.password_hash = hash_password(data.password_baru)

    user.nama = data.nama.strip()
    user.email = data.email
    if "alamat" in data.model_fields_set:
        user.alamat = (data.alamat.strip() or None) if data.alamat is not None else None
    if "latitude" in data.model_fields_set:
        user.latitude = data.latitude
    if "longitude" in data.model_fields_set:
        user.longitude = data.longitude
    db.commit()
    db.refresh(user)
    return profil_out(user)


@router.post("/me/foto", response_model=UserOut)
async def unggah_foto(file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Menyimpan foto profil ke berkas lokal di media/avatars lalu mengembalikan URL-nya."""
    aturan = AVATAR_TIPE.get(file.content_type or "")
    if not aturan:
        raise HTTPException(415, "Format foto harus JPG, PNG, atau WEBP")
    suffix, cek_tanda = aturan

    isi = await file.read()
    if not isi:
        raise HTTPException(400, "Berkas kosong")
    if len(isi) > AVATAR_MAKS_BYTE:
        raise HTTPException(413, "Ukuran foto maksimal 2 MB")
    if not cek_tanda(isi):
        raise HTTPException(415, "Isi berkas bukan gambar yang sah")

    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    nama_berkas = f"user-{user.id}-{uuid4().hex}{suffix}"
    (AVATAR_DIR / nama_berkas).write_bytes(isi)

    # Hapus berkas foto lama agar tidak menumpuk di penyimpanan.
    if user.foto_url:
        lama = AVATAR_DIR / Path(user.foto_url).name
        if lama.exists() and lama.name != nama_berkas:
            lama.unlink(missing_ok=True)

    user.foto_url = f"/avatars/{nama_berkas}"
    db.commit()
    db.refresh(user)
    return profil_out(user)


@router.delete("/me/foto", response_model=UserOut)
def hapus_foto(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Menghapus foto profil dari penyimpanan lokal."""
    if user.foto_url:
        berkas = AVATAR_DIR / Path(user.foto_url).name
        berkas.unlink(missing_ok=True)
        user.foto_url = None
        db.commit()
        db.refresh(user)
    return profil_out(user)

@router.post("/refresh", response_model=TokenOut)
def refresh_access(token: str, db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[ALGORITHM])
        if payload.get("type") != "refresh":
            raise ValueError
        user_id = int(payload["sub"])
    except (JWTError, KeyError, TypeError, ValueError):
        raise HTTPException(401, "Refresh token tidak valid")
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token == token))
    if not stored or stored.kedaluwarsa_pada <= datetime.now(timezone.utc).replace(tzinfo=None):
        raise HTTPException(401, "Refresh token kedaluwarsa")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(401, "Pengguna tidak ditemukan")
    db.execute(delete(RefreshToken).where(RefreshToken.token == token))
    db.commit()
    return issue_tokens(user, db)

def issue_tokens(user: User, db: Session):
    refresh = refresh_token(user.id)
    db.add(RefreshToken(user_id=user.id, token=refresh, kedaluwarsa_pada=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=REFRESH_TOKEN_DAYS)))
    db.commit()
    return {"access_token": access_token(user.id), "refresh_token": refresh, "peran": user.peran}
