import os
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

os.environ.setdefault("JWT_SECRET_KEY", "test-only-signing-secret-with-32-chars")

import jwt
from fastapi.testclient import TestClient
from fastapi import HTTPException
from starlette.requests import Request

from backend.api import main
from backend.api.password import hash_password
from backend.database.database import get_db


class AuthRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        main.app.dependency_overrides.clear()

    def tearDown(self):
        main.app.dependency_overrides.clear()

    def test_public_pages_and_static_assets_remain_accessible(self):
        for path in ("/", "/login", "/register", "/static/app.js"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)

    def test_chat_redirects_without_a_valid_token(self):
        response = self.client.get("/chat", follow_redirects=False)

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/login")

    def test_chat_auth_dependency_rejects_a_missing_user(self):
        request = Request({
            "type": "http",
            "method": "GET",
            "path": "/chat",
            "headers": [],
            "query_string": b"",
        })

        with self.assertRaises(HTTPException) as error:
            main.authenticated_user_id(request)

        self.assertEqual(error.exception.status_code, 401)

    def test_logout_clears_the_authentication_cookie(self):
        response = self.client.post("/logout", follow_redirects=False)

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/login")
        self.assertIn("Max-Age=0", response.headers["set-cookie"])

    def test_valid_jwt_can_access_chat(self):
        token = jwt.encode(
            {
                "sub": str(uuid4()),
                "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            },
            main.JWT_SECRET_KEY,
            algorithm=main.JWT_ALGORITHM,
        )
        self.client.cookies.set(main.JWT_COOKIE_NAME, token)

        response = self.client.get("/chat")

        self.assertEqual(response.status_code, 200)
        self.assertIn("data-repo-chat", response.text)

    def test_repository_api_routes_require_authentication(self):
        repository_response = self.client.get(
            "/repositories",
            follow_redirects=False,
        )
        ingestion_response = self.client.post(
            "/repo_ingest",
            json={"repo_url": "https://github.com/owner/repository"},
        )

        self.assertEqual(repository_response.status_code, 303)
        self.assertEqual(repository_response.headers["location"], "/login")
        self.assertEqual(ingestion_response.status_code, 401)

    def test_invalid_jwt_is_rejected_and_cleared(self):
        self.client.cookies.set(main.JWT_COOKIE_NAME, "invalid-token")

        response = self.client.get("/chat", follow_redirects=False)

        self.assertEqual(response.status_code, 303)
        self.assertIn("Max-Age=0", response.headers["set-cookie"])

    def test_other_routes_require_authentication(self):
        response = self.client.post("/private-api")

        self.assertEqual(response.status_code, 401)

    def test_login_sets_http_only_jwt_cookie_used_for_chat(self):
        user = SimpleNamespace(
            id=uuid4(),
            email="person@example.com",
            password_hash=hash_password("correct-horse-battery"),
        )

        class QueryResult:
            def scalar_one_or_none(self):
                return user

        class FakeDatabase:
            async def execute(self, statement):
                return QueryResult()

        async def override_get_db():
            yield FakeDatabase()

        main.app.dependency_overrides[get_db] = override_get_db

        login_response = self.client.post(
            "/login",
            json={
                "email": user.email,
                "password": "correct-horse-battery",
            },
            headers={"Origin": "http://localhost:5500"},
        )
        self.assertEqual(login_response.status_code, 200)
        cookie_header = login_response.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie_header)
        self.assertIn("max-age=3600", cookie_header)
        self.assertEqual(
            login_response.headers["access-control-allow-credentials"],
            "true",
        )

        chat_response = self.client.get("/chat")
        self.assertEqual(chat_response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
