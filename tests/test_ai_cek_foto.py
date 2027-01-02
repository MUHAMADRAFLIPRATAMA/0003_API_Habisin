import importlib.util
import io
import os
import unittest
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["JWT_SECRET"] = "test-secret-for-ai-cek-foto"

from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.ml import classifier
from app.models import User
from app.security import access_token

HAS_LITERT = importlib.util.find_spec("ai_edge_litert") is not None


def _make_png_bytes(width: int = 16, height: int = 16) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(46, 125, 50)).save(buf, format="PNG")
    return buf.getvalue()


def _minimal_png_bytes() -> bytes:
    # 1x1 PNG valid untuk test HTTP tanpa bergantung pada Pillow bila tidak terpasang.
    return (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf"
        b"\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )


class AiCekFotoEndpointTests(unittest.TestCase):
    def setUp(self):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        self.db = SessionLocal()

        self.seller = User(nama="Penjual Test", email="seller@example.com", password_hash="x", peran="penjual")
        self.buyer = User(nama="Pembeli Test", email="buyer@example.com", password_hash="x", peran="pembeli")
        self.db.add_all([self.seller, self.buyer])
        self.db.commit()

        self.seller_headers = {"Authorization": f"Bearer {access_token(self.seller.id)}"}
        self.buyer_headers = {"Authorization": f"Bearer {access_token(self.buyer.id)}"}
        self.client = TestClient(app)

    def tearDown(self):
        self.db.close()

    def test_cek_foto_sukses_buah_dan_makanan(self):
        # Buah segar >= 70%
        mock_segar = {
            "jenis": "buah",
            "label": "segar",
            "keyakinan": 92.4,
            "yakin": True,
            "pesan": classifier.build_message("buah", "segar", True),
        }
        with patch("app.routers.ai.classify_photo", return_value=mock_segar):
            res = self.client.post(
                "/ai/cek-foto",
                headers=self.seller_headers,
                data={"jenis": "buah"},
                files={"foto": ("apel.png", _minimal_png_bytes(), "image/png")},
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["label"], "segar")
        self.assertTrue(body["yakin"])
        self.assertIn("Tampak segar", body["pesan"])
        self.assertNotIn("aman dimakan", body["pesan"].lower())

        # Buah busuk >= 70%
        mock_busuk = {
            "jenis": "buah",
            "label": "busuk",
            "keyakinan": 81.2,
            "yakin": True,
            "pesan": classifier.build_message("buah", "busuk", True),
        }
        with patch("app.routers.ai.classify_photo", return_value=mock_busuk):
            res = self.client.post(
                "/ai/cek-foto",
                headers=self.seller_headers,
                data={"jenis": "buah"},
                files={"foto": ("apel.png", _minimal_png_bytes(), "image/png")},
            )
        self.assertEqual(res.status_code, 200)
        self.assertIn("Tampak kurang segar", res.json()["pesan"])
        self.assertNotIn("aman dimakan", res.json()["pesan"].lower())

        # Keyakinan rendah < 70%
        mock_ragu = {
            "jenis": "buah",
            "label": "segar",
            "keyakinan": 55.0,
            "yakin": False,
            "pesan": classifier.build_message("buah", "segar", False),
        }
        with patch("app.routers.ai.classify_photo", return_value=mock_ragu):
            res = self.client.post(
                "/ai/cek-foto",
                headers=self.seller_headers,
                data={"jenis": "buah"},
                files={"foto": ("apel.png", _minimal_png_bytes(), "image/png")},
            )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["yakin"])
        self.assertIn("foto ulang", res.json()["pesan"].lower())
        self.assertIn("isi manual", res.json()["pesan"].lower())
        self.assertNotIn("aman dimakan", res.json()["pesan"].lower())

        # Makanan + nutrisi
        mock_makanan = {
            "jenis": "makanan",
            "label": "Nasi Goreng",
            "keyakinan": 88.5,
            "yakin": True,
            "pesan": classifier.build_message("makanan", "Nasi Goreng", True),
            "nutrisi": {
                "calories": 250.0,
                "protein": 8.0,
                "fat": 9.0,
                "carbs": 35.0,
                "satuan": "per 100g",
                "sumber": "tabel_kalori",
            },
        }
        with patch("app.routers.ai.classify_photo", return_value=mock_makanan):
            res = self.client.post(
                "/ai/cek-foto",
                headers=self.seller_headers,
                data={"jenis": "makanan"},
                files={"foto": ("nasi.png", _minimal_png_bytes(), "image/png")},
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["label"], "Nasi Goreng")
        self.assertTrue(res.json()["yakin"])
        self.assertEqual(res.json()["nutrisi"]["calories"], 250.0)

        # Makanan Indo + nutrisi
        mock_indo = {
            "jenis": "makanan_indo",
            "label": "Gudeg",
            "keyakinan": 91.2,
            "yakin": True,
            "pesan": classifier.build_message("makanan_indo", "Gudeg", True),
            "nutrisi": {
                "calories": 180.0,
                "protein": 5.5,
                "fat": 7.0,
                "carbs": 24.0,
                "satuan": "per 100g",
                "sumber": "model_foto",
            },
        }
        with patch("app.routers.ai.classify_photo", return_value=mock_indo):
            res = self.client.post(
                "/ai/cek-foto",
                data={"jenis": "makanan_indo"},
                files={"foto": ("gudeg.png", _minimal_png_bytes(), "image/png")},
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["label"], "Gudeg")
        self.assertEqual(res.json()["nutrisi"]["calories"], 180.0)

        # Kalori
        nutrisi_kalori = {
            "calories": 310.5,
            "protein": 12.2,
            "fat": 11.4,
            "carbs": 38.0,
            "satuan": "per 100g",
            "sumber": "model_foto",
        }
        mock_kalori = {
            "jenis": "kalori",
            "label": "Estimasi nutrisi",
            "keyakinan": 0.0,
            "yakin": True,
            "pesan": classifier.build_message("kalori", "Estimasi nutrisi", True, nutrisi_kalori),
            "nutrisi": nutrisi_kalori,
        }
        with patch("app.routers.ai.classify_photo", return_value=mock_kalori):
            res = self.client.post(
                "/ai/cek-foto",
                headers=self.buyer_headers,
                data={"jenis": "kalori"},
                files={"foto": ("nasi.png", _minimal_png_bytes(), "image/png")},
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["jenis"], "kalori")
        self.assertEqual(res.json()["nutrisi"]["protein"], 12.2)

    def test_cek_foto_tanpa_login_diizinkan(self):
        mock_segar = {
            "jenis": "buah",
            "label": "segar",
            "keyakinan": 85.0,
            "yakin": True,
            "pesan": classifier.build_message("buah", "segar", True),
        }
        with patch("app.routers.ai.classify_photo", return_value=mock_segar):
            res = self.client.post(
                "/ai/cek-foto",
                data={"jenis": "buah"},
                files={"foto": ("apel.png", _minimal_png_bytes(), "image/png")},
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["label"], "segar")

    def test_cek_foto_pembeli_diizinkan(self):
        mock_segar = {
            "jenis": "buah",
            "label": "segar",
            "keyakinan": 85.0,
            "yakin": True,
            "pesan": classifier.build_message("buah", "segar", True),
        }
        with patch("app.routers.ai.classify_photo", return_value=mock_segar):
            res = self.client.post(
                "/ai/cek-foto",
                headers=self.buyer_headers,
                data={"jenis": "buah"},
                files={"foto": ("apel.png", _minimal_png_bytes(), "image/png")},
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["label"], "segar")

    def test_cek_foto_jenis_salah(self):
        res = self.client.post(
            "/ai/cek-foto",
            headers=self.seller_headers,
            data={"jenis": "minuman"},
            files={"foto": ("apel.png", _minimal_png_bytes(), "image/png")},
        )
        self.assertEqual(res.status_code, 400)

    def test_cek_foto_bukan_gambar_dan_rusak(self):
        # Content-type salah
        res_txt = self.client.post(
            "/ai/cek-foto",
            headers=self.seller_headers,
            data={"jenis": "buah"},
            files={"foto": ("catatan.txt", b"bukan gambar", "text/plain")},
        )
        self.assertEqual(res_txt.status_code, 415)

        # Header MIME gambar tetapi isi bukan JPG/PNG
        res_fake = self.client.post(
            "/ai/cek-foto",
            headers=self.seller_headers,
            data={"jenis": "buah"},
            files={"foto": ("palsu.jpg", b"not-a-real-jpeg", "image/jpeg")},
        )
        self.assertEqual(res_fake.status_code, 415)

        # Magic bytes PNG benar tetapi isi korup
        with patch("app.routers.ai.classify_photo", side_effect=classifier.InvalidImageError("File gambar rusak")):
            res_corrupt = self.client.post(
                "/ai/cek-foto",
                headers=self.seller_headers,
                data={"jenis": "buah"},
                files={"foto": ("rusak.png", b"\x89PNG\r\n\x1a\nrusak", "image/png")},
            )
        self.assertEqual(res_corrupt.status_code, 400)

    def test_cek_foto_terlalu_besar(self):
        too_big = b"\x89PNG\r\n\x1a\n" + (b"0" * (10 * 1024 * 1024))
        res = self.client.post(
            "/ai/cek-foto",
            headers=self.seller_headers,
            data={"jenis": "buah"},
            files={"foto": ("besar.png", too_big, "image/png")},
        )
        self.assertEqual(res.status_code, 413)


@unittest.skipUnless(HAS_LITERT, "ai-edge-litert tidak terpasang di lingkungan ini")
class RealModelTests(unittest.TestCase):
    def test_model_asli_output_cocok_dengan_label_dan_inferensi(self):
        png_bytes = _make_png_bytes(64, 64)

        for jenis, expected_count in (("buah", 2), ("makanan", 692), ("makanan_indo", 109)):
            model = classifier.get_model(jenis)
            self.assertEqual(model.output_size, len(model.labels))
            self.assertEqual(len(model.labels), expected_count)

            # Pastikan model yang dimuat kedua kali adalah instance cache yang sama
            self.assertIs(classifier.get_model(jenis), model)

            result = classifier.classify_photo(jenis, png_bytes)
            self.assertEqual(result["jenis"], jenis)
            self.assertIn(result["label"], model.labels)
            self.assertGreaterEqual(result["keyakinan"], 0.0)
            self.assertLessEqual(result["keyakinan"], 100.0)
            self.assertEqual(result["yakin"], result["keyakinan"] >= classifier.CONFIDENCE_THRESHOLD)
            self.assertNotIn("aman dimakan", result["pesan"].lower())

        kalori_model = classifier.get_kalori_model()
        self.assertEqual(len(kalori_model.outputs), 4)
        self.assertIs(classifier.get_kalori_model(), kalori_model)
        kalori_res = classifier.classify_photo("kalori", png_bytes)
        self.assertEqual(kalori_res["jenis"], "kalori")
        for field in ("calories", "protein", "fat", "carbs"):
            self.assertGreaterEqual(kalori_res["nutrisi"][field], 0.0)


if __name__ == "__main__":
    unittest.main()
