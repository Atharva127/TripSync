from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from sqlalchemy import delete, select

from app.core.config import settings
from app.models import User
from tests.factories import error_of

ACCOUNT = {"email": "asha@example.com", "name": "Asha", "password": "correct horse"}
LOGIN = {"email": ACCOUNT["email"], "password": ACCOUNT["password"]}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def get_me(client, token: str):
    return client.get("/api/v1/users/me", headers=bearer(token))


@pytest.fixture
def user_id(client) -> str:
    response = client.post("/api/v1/auth/register", json=ACCOUNT)
    assert response.status_code == 201
    return response.json()["id"]


@pytest.fixture
def access_token(client, user_id) -> str:
    """Signs in, which also leaves the refresh cookie in the client."""
    response = client.post("/api/v1/auth/login", json=LOGIN)
    assert response.status_code == 200
    return response.json()["access_token"]


def test_register_returns_the_user_without_password_data(client):
    response = client.post("/api/v1/auth/register", json=ACCOUNT)
    assert response.status_code == 201
    assert response.json().keys() == {"id", "email", "name", "created_at"}


def test_password_is_stored_as_an_argon2_hash(db, client, user_id):
    stored = db.scalar(select(User.password_hash))
    assert stored.startswith("$argon2id$")


def test_register_with_a_taken_email_ignores_case(client, user_id):
    response = client.post(
        "/api/v1/auth/register", json=ACCOUNT | {"email": "ASHA@example.com"}
    )
    assert response.status_code == 409


@pytest.mark.parametrize(
    "change",
    [
        {"email": "not-an-email"},
        {"password": "short"},
        {"name": ""},
        {"name": "null\x00byte"},  # PostgreSQL cannot store it
    ],
)
def test_register_rejects_invalid_input(client, change):
    response = client.post("/api/v1/auth/register", json=ACCOUNT | change)
    assert response.status_code == 422


def test_login_ignores_email_case(client, user_id):
    response = client.post(
        "/api/v1/auth/login", json=LOGIN | {"email": "Asha@Example.com"}
    )
    assert response.status_code == 200


def test_failed_logins_look_the_same(client, user_id):
    wrong_password = client.post(
        "/api/v1/auth/login", json=LOGIN | {"password": "wrong"}
    )
    unknown_email = client.post(
        "/api/v1/auth/login", json=LOGIN | {"email": "nobody@example.com"}
    )
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert error_of(wrong_password) == error_of(unknown_email)
    assert "set-cookie" not in wrong_password.headers


def test_refresh_cookie_is_protected(client, user_id):
    cookie = client.post("/api/v1/auth/login", json=LOGIN).headers["set-cookie"]
    for attribute in (
        "HttpOnly",
        "Secure",
        "SameSite=strict",
        "Path=/api/v1/auth",
        "Max-Age=604800",
    ):
        assert attribute in cookie


def test_me_returns_the_signed_in_user(client, user_id, access_token):
    response = get_me(client, access_token)
    assert response.status_code == 200
    assert response.json()["id"] == user_id


def test_me_without_a_token(client):
    assert client.get("/api/v1/users/me").status_code == 401


def make_token(user_id: str, secret: str = settings.jwt_secret, **changes) -> str:
    claims = {
        "sub": user_id,
        "type": "access",
        "jti": str(uuid4()),
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    return jwt.encode(claims | changes, secret, algorithm="HS256")


def test_handmade_token_works_when_nothing_is_wrong(client, user_id):
    # Proves the rejections below come from the flaw, not from make_token itself
    assert get_me(client, make_token(user_id)).status_code == 200


def test_expired_token_is_rejected(client, user_id):
    token = make_token(user_id, exp=datetime.now(UTC) - timedelta(seconds=1))
    assert get_me(client, token).status_code == 401


def test_token_signed_with_another_key_is_rejected(client, user_id):
    token = make_token(user_id, secret="someone-elses-secret-that-is-long-enough")
    assert get_me(client, token).status_code == 401


def test_unsigned_token_is_rejected(client, user_id):
    claims = jwt.decode(make_token(user_id), options={"verify_signature": False})
    token = jwt.encode(claims, None, algorithm="none")
    assert get_me(client, token).status_code == 401


def test_token_of_a_deleted_user_is_rejected(db, client, access_token):
    db.execute(delete(User))
    assert get_me(client, access_token).status_code == 401


def test_refresh_returns_a_working_access_token(client, access_token):
    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 200
    new_token = response.json()["access_token"]
    assert new_token != access_token
    assert get_me(client, new_token).status_code == 200


def test_refresh_without_a_cookie(client):
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_token_types_are_not_interchangeable(client, access_token):
    refresh_token = client.cookies["refresh_token"]
    assert get_me(client, refresh_token).status_code == 401

    client.cookies.clear()
    response = client.post(
        "/api/v1/auth/refresh", headers={"Cookie": f"refresh_token={access_token}"}
    )
    assert response.status_code == 401


def test_logout_clears_the_refresh_cookie(client, access_token):
    response = client.post("/api/v1/auth/logout", headers=bearer(access_token))
    assert response.status_code == 204
    assert "refresh_token" not in client.cookies
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_logout_requires_sign_in(client):
    assert client.post("/api/v1/auth/logout").status_code == 401
