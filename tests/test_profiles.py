def _register_and_login(client, email: str, handle: str, role: str) -> str:
    password = "StrongPassword123!"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": "Sample User",
            "handle": handle,
            "role": role,
        },
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def test_public_writer_profile_lookup(client, unique_email, unique_handle):
    _register_and_login(client, unique_email, unique_handle, role="writer")

    response = client.get(f"/api/v1/writers/{unique_handle}")
    assert response.status_code == 200
    data = response.json()
    assert data["handle"] == unique_handle
    assert data["display_name"] == "Sample User"
    assert "email" not in data


def test_update_own_profile(client, unique_email, unique_handle):
    token = _register_and_login(client, unique_email, unique_handle, role="writer")

    response = client.patch(
        "/api/v1/profiles/me",
        json={"display_name": "Updated Name", "bio": "Writing sci-fi thrillers."},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["display_name"] == "Updated Name"
    assert data["bio"] == "Writing sci-fi thrillers."


def test_writer_only_route_blocks_follower(client, unique_email, unique_handle):
    follower_token = _register_and_login(client, unique_email, unique_handle, role="follower")
    resp = client.get(
        "/api/v1/writer-studio/ping",
        headers={"Authorization": f"Bearer {follower_token}"},
    )
    assert resp.status_code == 403


def test_writer_only_route_allows_writer(client, unique_email, unique_handle):
    writer_token = _register_and_login(client, unique_email, unique_handle, role="writer")
    resp = client.get(
        "/api/v1/writer-studio/ping",
        headers={"Authorization": f"Bearer {writer_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
