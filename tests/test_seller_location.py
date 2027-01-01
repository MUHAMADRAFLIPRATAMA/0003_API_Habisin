import os
import unittest

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["JWT_SECRET"] = "test-secret-for-location"

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Product, User
from app.routers import auth, products, reports
from app.schemas import ProductOut, ProfileUpdate, RegisterIn


class SellerLocationTests(unittest.TestCase):
    def setUp(self):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        self.db = SessionLocal()

    def tearDown(self):
        self.db.close()

    def test_register_saves_location_only_for_seller(self):
        auth.register(
            RegisterIn(
                nama="Toko Maju",
                email="toko@example.com",
                password="password123",
                peran="penjual",
                alamat="  Jl. Malioboro No. 1, Yogyakarta  ",
                latitude=-7.7926,
                longitude=110.3658,
            ),
            self.db,
        )
        auth.register(
            RegisterIn(
                nama="Pembeli Satu",
                email="pembeli@example.com",
                password="password123",
                peran="pembeli",
                alamat="Jl. Seharusnya Diabaikan",
                latitude=-7.8,
                longitude=110.4,
            ),
            self.db,
        )

        seller = self.db.scalar(select(User).where(User.email == "toko@example.com"))
        buyer = self.db.scalar(select(User).where(User.email == "pembeli@example.com"))
        self.assertEqual(seller.alamat, "Jl. Malioboro No. 1, Yogyakarta")
        self.assertAlmostEqual(seller.latitude, -7.7926)
        self.assertAlmostEqual(seller.longitude, 110.3658)
        self.assertIsNone(buyer.alamat)
        self.assertIsNone(buyer.latitude)
        self.assertIsNone(buyer.longitude)

        me_data = auth.me(seller)
        self.assertEqual(me_data["alamat"], "Jl. Malioboro No. 1, Yogyakarta")
        self.assertAlmostEqual(me_data["latitude"], -7.7926)
        self.assertAlmostEqual(me_data["longitude"], 110.3658)

    def test_update_profile_preserves_and_updates_location(self):
        seller = User(
            nama="Toko Lama",
            email="lama@example.com",
            password_hash="x",
            peran="penjual",
            alamat="Alamat Lama",
            latitude=-7.7,
            longitude=110.3,
        )
        self.db.add(seller)
        self.db.commit()

        # Omit location fields -> preserved
        kept = auth.ubah_profil(
            ProfileUpdate(nama="Toko Baru", email="lama@example.com"),
            user=seller,
            db=self.db,
        )
        self.assertEqual(kept["alamat"], "Alamat Lama")
        self.assertAlmostEqual(kept["latitude"], -7.7)
        self.assertAlmostEqual(kept["longitude"], 110.3)

        # Explicitly update location fields
        updated = auth.ubah_profil(
            ProfileUpdate(
                nama="Toko Baru",
                email="lama@example.com",
                alamat="Alamat Baru",
                latitude=-7.81,
                longitude=110.32,
            ),
            user=seller,
            db=self.db,
        )
        self.assertEqual(updated["alamat"], "Alamat Baru")
        self.assertAlmostEqual(updated["latitude"], -7.81)
        self.assertAlmostEqual(updated["longitude"], 110.32)

    def test_product_and_shop_expose_seller_location(self):
        seller = User(
            nama="Bakery UMY",
            email="bakery@example.com",
            password_hash="x",
            peran="penjual",
            alamat="Jl. Brawijaya, Bantul",
            latitude=-7.8111,
            longitude=110.3219,
        )
        self.db.add(seller)
        self.db.commit()

        product = Product(
            nama="Croissant",
            deskripsi="Fresh",
            harga_normal=25000,
            harga_diskon=12000,
            stok=3,
            penjual_id=seller.id,
        )
        self.db.add(product)
        self.db.commit()
        self.db.refresh(product)

        out = ProductOut.model_validate(product)
        self.assertEqual(out.penjual_alamat, "Jl. Brawijaya, Bantul")
        self.assertAlmostEqual(out.penjual_lat, -7.8111)
        self.assertAlmostEqual(out.penjual_lng, 110.3219)

        shops = reports.shops(self.db)
        self.assertEqual(len(shops), 1)
        self.assertEqual(shops[0]["alamat"], "Jl. Brawijaya, Bantul")
        self.assertAlmostEqual(shops[0]["latitude"], -7.8111)
        self.assertAlmostEqual(shops[0]["longitude"], 110.3219)

        shop_detail = reports.shop(seller.id, self.db)
        self.assertEqual(shop_detail["alamat"], "Jl. Brawijaya, Bantul")
        self.assertAlmostEqual(shop_detail["latitude"], -7.8111)
        self.assertAlmostEqual(shop_detail["longitude"], 110.3219)

        # Missing seller
        missing = reports.shop(99999, self.db)
        self.assertIsNone(missing["alamat"])
        self.assertIsNone(missing["latitude"])
        self.assertIsNone(missing["longitude"])

        # Product list and detail endpoints work
        self.assertEqual(len(products.list_products(db=self.db)), 1)
        self.assertEqual(products.get_product(product.id, db=self.db).penjual_alamat, "Jl. Brawijaya, Bantul")

    def test_openapi_schemas_include_location_fields(self):
        schemas = app.openapi()["components"]["schemas"]
        for field in ("alamat", "latitude", "longitude"):
            self.assertIn(field, schemas["RegisterIn"]["properties"])
            self.assertIn(field, schemas["ProfileUpdate"]["properties"])
            self.assertIn(field, schemas["UserOut"]["properties"])
        for field in ("penjual_alamat", "penjual_lat", "penjual_lng"):
            self.assertIn(field, schemas["ProductOut"]["properties"])


if __name__ == "__main__":
    unittest.main()
