"""Every kind of error has the same shape."""

import pytest

from app.api.deps import get_db
from app.main import app

REGISTER = "/api/v1/auth/register"


def check_shape(response, status: int, code: str) -> dict:
    assert response.status_code == status
    assert response.headers["content-type"] == "application/json"
    assert response.json().keys() == {"error"}
    error = response.json()["error"]
    assert error.keys() == {"code", "message", "details", "request_id"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and isinstance(error["details"], dict)
    assert error["request_id"] == response.headers["x-request-id"]
    return error


def test_our_own_errors(world):
    check_shape(world.as_member.delete(world.url), 403, "FORBIDDEN")
    check_shape(world.as_outsider.get(world.url), 404, "NOT_FOUND")
    stale = world.as_owner.patch(world.url, json={"version": 9})
    check_shape(stale, 409, "VERSION_CONFLICT")


def test_errors_from_the_framework(client):
    check_shape(client.get("/nope"), 404, "NOT_FOUND")
    wrong_method = client.delete("/health")
    check_shape(wrong_method, 405, "METHOD_NOT_ALLOWED")
    assert wrong_method.headers["allow"] == "GET"
    no_token = client.get("/api/v1/users/me")
    check_shape(no_token, 401, "UNAUTHORIZED")
    assert no_token.headers["www-authenticate"] == "Bearer"
    check_shape(client.post(REGISTER, content="{not json"), 422, "VALIDATION_ERROR")


def test_validation_errors_name_the_field_but_not_the_value(client):
    body = {"email": "a@example.com", "name": "A", "password": "hunter2"}
    response = client.post(REGISTER, json=body)
    error = check_shape(response, 422, "VALIDATION_ERROR")
    assert [field["field"] for field in error["details"]["fields"]] == ["body.password"]
    assert "hunter2" not in response.text


@pytest.mark.parametrize("body", [r'{"name": "\ud800"}', r'{"\ud800": 1}'])
def test_broken_unicode_is_a_422(world, body):
    response = world.as_owner.patch(
        world.url, content=body, headers={"Content-Type": "application/json"}
    )
    check_shape(response, 422, "VALIDATION_ERROR")


def test_crash_hides_the_cause_but_logs_it(world, logs):
    def broken():
        raise RuntimeError("private detail")

    app.dependency_overrides[get_db] = broken
    response = world.as_owner.get(world.url)

    error = check_shape(response, 500, "INTERNAL_ERROR")
    assert "private detail" not in response.text
    [crash, request] = logs()
    assert "private detail" in crash["exception"]
    assert request["status"] == 500
    assert crash["request_id"] == request["request_id"] == error["request_id"]


def test_api_docs_describe_the_real_error_shape(client):
    schema = client.get("/openapi.json").json()
    assert "ErrorResponse" in schema["components"]["schemas"]
    assert "HTTPValidationError" not in schema["components"]["schemas"]
