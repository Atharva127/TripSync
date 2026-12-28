import re

import pytest

from app.api.pages import FRONTEND, STATIC_FILES


@pytest.mark.parametrize("path", ["/", "/invite"])
def test_page(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("name", STATIC_FILES)
def test_static_files(client, name):
    response = client.get(f"/static/{name}")
    assert response.status_code == 200
    # Browsers refuse to run a module that has another type
    kind = "text/javascript" if name.endswith(".js") else "text/css"
    assert response.headers["content-type"].startswith(kind)


def test_every_file_the_pages_load_is_served(client):
    code = "".join(file.read_text("utf-8") for file in FRONTEND.iterdir())
    linked = set(re.findall(r'"/static/([^"]+)"', code))
    imported = set(re.findall(r'from "\./([^"]+)"', code))
    assert linked | imported == set(STATIC_FILES)


@pytest.mark.parametrize("name", ["index.html", "missing.js", "..%2Fapp%2Fmain.py"])
def test_other_files_are_not_served(client, name):
    response = client.get(f"/static/{name}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_unknown_api_paths_still_get_an_api_error(client):
    response = client.get("/api/v1/missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
