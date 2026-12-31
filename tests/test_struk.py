import os
import unittest

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["JWT_SECRET"] = "test-secret-for-struk"

from fastapi import HTTPException
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Order, Product, Struk, User
from app.routers import struk as struk_router
from app.routers.struk import StrukIn, StrukUpdate


class StrukCrudsTests(unittest.TestCase):
    def setUp(self):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        self.db = SessionLocal()

        self.owner = User(nama="Pembeli A", email="a@example.com", password_hash="x", peran="pembeli")
        self.other = User(nama="Pembeli B", email="b@example.com", password_hash="x", peran="pembeli")
        self.product = Product(
            nama="Roti Bakar",
            deskripsi="Segar",
            harga_normal=20000,
            harga_diskon=10000,
            stok=5,
        )
        self.db.add_all([self.owner, self.other, self.product])
        self.db.commit()

        self.order = Order(
            user_id=self.owner.id,
            product_id=self.product.id,
            jumlah=1,
            total_harga=10000,
            status="selesai",
            status_bayar="sudah_dibayar",
        )
        self.db.add(self.order)
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_struk_cruds_and_search(self):
        created = struk_router.simpan_struk(StrukIn(order_id=self.order.id), user=self.owner, db=self.db)
        struk_id = created["id"]
        self.assertEqual(created["catatan"], "")

        updated = struk_router.ubah_struk(
            struk_id,
            StrukUpdate(catatan="  Ambil jam 5 sore  "),
            user=self.owner,
            db=self.db,
        )
        self.assertEqual(updated["catatan"], "Ambil jam 5 sore")

        # Search by catatan
        found_catatan = struk_router.daftar_struk(q="jam 5", user=self.owner, db=self.db)
        self.assertEqual(len(found_catatan), 1)
        self.assertEqual(found_catatan[0]["id"], struk_id)

        # Search by nama_berkas
        found_file = struk_router.daftar_struk(q=f"struk-{self.order.id}", user=self.owner, db=self.db)
        self.assertEqual(len(found_file), 1)

        # Search miss
        self.assertEqual(len(struk_router.daftar_struk(q="tidakada", user=self.owner, db=self.db)), 0)

        # Ownership check -> 403
        with self.assertRaises(HTTPException) as ctx_403:
            struk_router.ubah_struk(struk_id, StrukUpdate(catatan="hack"), user=self.other, db=self.db)
        self.assertEqual(ctx_403.exception.status_code, 403)

        # Not found check -> 404
        with self.assertRaises(HTTPException) as ctx_404:
            struk_router.ubah_struk(99999, StrukUpdate(catatan="x"), user=self.owner, db=self.db)
        self.assertEqual(ctx_404.exception.status_code, 404)

        # Hard delete
        deleted = struk_router.hapus_struk(struk_id, user=self.owner, db=self.db)
        self.assertEqual(deleted, {"ok": True})
        self.assertIsNone(self.db.scalar(select(Struk).where(Struk.id == struk_id)))

    def test_openapi_includes_put_struk_and_catatan(self):
        schema = app.openapi()
        struk_path = schema["paths"].get("/struk/{struk_id}", {})
        self.assertIn("put", struk_path)
        self.assertIn("get", struk_path)
        self.assertIn("delete", struk_path)
        struk_out = schema["components"]["schemas"]["StrukOut"]
        self.assertIn("catatan", struk_out["properties"])


if __name__ == "__main__":
    unittest.main()
