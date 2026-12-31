import os
import unittest
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["JWT_SECRET"] = "test-secret-for-google-auth"
os.environ["GOOGLE_CLIENT_ID"] = "test-client-id"

from fastapi import HTTPException
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import RefreshToken, User
from app.routers import auth
from app.schemas import GoogleLoginIn


class GoogleAuthTests(unittest.TestCase):
    def setUp(self):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        self.db = SessionLocal()

    def tearDown(self):
        self.db.close()

    def test_google_login_creates_buyer_and_tokens(self):
        payload = {
            "sub": "google-user-1",
            "email": "New.User@Example.com",
            "email_verified": True,
            "name": "Pengguna Baru",
        }
        with patch.object(auth, "verify_google_id_token", return_value=payload):
            result = auth.login_google(GoogleLoginIn(id_token="google-token"), self.db)

        user = self.db.scalar(select(User).where(User.email == "new.user@example.com"))
        self.assertIsNotNone(user)
        self.assertEqual(user.nama, "Pengguna Baru")
        self.assertEqual(user.peran, "pembeli")
        self.assertEqual(result["peran"], "pembeli")
        self.assertTrue(result["access_token"])
        self.assertTrue(result["refresh_token"])
        self.assertEqual(len(self.db.scalars(select(RefreshToken)).all()), 1)

    def test_google_login_reuses_existing_account_and_role(self):
        existing = User(
            nama="Penjual Lama",
            email="existing@example.com",
            password_hash=auth.hash_password("password123"),
            peran="penjual",
        )
        self.db.add(existing)
        self.db.commit()
        payload = {
            "sub": "google-user-2",
            "email": "existing@example.com",
            "email_verified": True,
            "name": "Nama Google",
        }

        with patch.object(auth, "verify_google_id_token", return_value=payload):
            result = auth.login_google(GoogleLoginIn(id_token="google-token"), self.db)

        users = self.db.scalars(select(User)).all()
        self.assertEqual(len(users), 1)
        self.assertEqual(users[0].nama, "Penjual Lama")
        self.assertEqual(result["peran"], "penjual")

    def test_invalid_google_token_is_rejected(self):
        with (
            patch.object(auth, "GOOGLE_CLIENT_ID", "test-client-id"),
            patch.object(auth, "verify_oauth2_token", side_effect=ValueError("invalid")),
        ):
            with self.assertRaises(HTTPException) as context:
                auth.verify_google_id_token("invalid-token")
        self.assertEqual(context.exception.status_code, 401)

    def test_unverified_google_email_is_rejected(self):
        payload = {
            "sub": "google-user-3",
            "email": "unverified@example.com",
            "email_verified": False,
        }
        with (
            patch.object(auth, "GOOGLE_CLIENT_ID", "test-client-id"),
            patch.object(auth, "verify_oauth2_token", return_value=payload),
        ):
            with self.assertRaises(HTTPException) as context:
                auth.verify_google_id_token("google-token")
        self.assertEqual(context.exception.status_code, 401)

    def test_google_login_requires_client_configuration(self):
        with patch.object(auth, "GOOGLE_CLIENT_ID", ""):
            with self.assertRaises(HTTPException) as context:
                auth.verify_google_id_token("google-token")
        self.assertEqual(context.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
