from typing import Literal
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

class RegisterIn(BaseModel):
    nama: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8)
    peran: Literal["pembeli", "penjual"] = "pembeli"
    alamat: str | None = Field(default=None, max_length=255)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class GoogleLoginIn(BaseModel):
    id_token: str = Field(min_length=1, max_length=10000)

class ProfileUpdate(BaseModel):
    """Perubahan data profil oleh pemilik akun."""
    nama: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password_lama: str | None = None
    password_baru: str | None = Field(default=None, min_length=8)
    alamat: str | None = Field(default=None, max_length=255)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class UserOut(BaseModel):
    id: int
    nama: str
    email: EmailStr
    peran: Literal["pembeli", "penjual"]
    foto_url: str | None = None
    alamat: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    model_config = {"from_attributes": True}


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    peran: Literal["pembeli", "penjual"]
    token_type: str = "bearer"

class ProductIn(BaseModel):
    nama: str = Field(min_length=2, max_length=150)
    deskripsi: str = Field(default="", max_length=2000)
    harga_normal: int = Field(gt=0)
    harga_diskon: int = Field(gt=0)
    stok: int = Field(ge=0, le=1_000_000)
    jenis_makanan: str = Field(default="lainnya", max_length=40)
    cara_penyimpanan: str = Field(default="suhu_ruang", pattern=r"^(suhu_ruang|dingin)$")
    batas_konsumsi: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2} ([01]\d|2[0-3]):[0-5]\d$")
    gambar_url: str | None = Field(default=None, max_length=500)

    @field_validator("nama", "jenis_makanan")
    @classmethod
    def non_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Nilai tidak boleh kosong")
        return value

    @field_validator("deskripsi")
    @classmethod
    def clean_description(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def valid_discount(self):
        if self.harga_diskon >= self.harga_normal:
            raise ValueError("Harga diskon harus lebih kecil dari harga normal")
        return self

class ProductOut(ProductIn):
    id: int
    penjual_nama: str | None = None
    penjual_alamat: str | None = None
    penjual_lat: float | None = None
    penjual_lng: float | None = None
    model_config = {"from_attributes": True}

class OrderCreate(BaseModel):
    product_id: int
    jumlah: int = Field(gt=0)

class OrderOut(BaseModel):
    id: int
    product_id: int
    product_nama: str | None = None
    jumlah: int
    total_harga: int
    status: str
    status_bayar: str = "belum_dibayar"
    payment_code: str | None = None
    payment_expires_at: datetime | None = None
    model_config = {"from_attributes": True}
