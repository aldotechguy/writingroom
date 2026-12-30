def test_register_writer_succeeds(client, unique_email, unique_handle):
    payload = {
        "email": unique_email,
        "password": "StrongPassword123!",
        "display_name": "Nora Ephron",
        "handle": unique_handle,
        "role": "writer",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == unique_email
    assert data["role"] == "writer"
    assert data["handle"] == unique_handle
    assert "id" in data
    assert "password" not in data
    assert "hashed_password" not in data


def test_register_duplicate_email_returns_409(client, unique_email, unique_handle):
    payload = {
        "email": unique_email,
        "password": "StrongPassword123!",
        "display_name": "Writer One",
        "handle": unique_handle,
        "role": "writer",
    }
    first = client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201

    second = client.post(
        "/api/v1/auth/register",
        json={**payload, "handle": f"{unique_handle}-2"},
    )
    assert second.status_code == 409


def test_register_invalid_role_returns_422(client, unique_email, unique_handle):
    payload = {
        "email": unique_email,
        "password": "StrongPassword123!",
        "display_name": "Bad Role",
        "handle": unique_handle,
        "role": "admin",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422


def test_login_and_me_flow(client, unique_email, unique_handle):
    password = "StrongPassword123!"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": unique_email,
            "password": password,
            "display_name": "Charlie Kaufman",
            "handle": unique_handle,
            "role": "follower",
        },
    )
    assert reg.status_code == 201

    login = client.post(
        "/api/v1/auth/login",
        json={"email": unique_email, "password": password},
    )
    assert login.status_code == 200
    token_data = login.json()
    assert "access_token" in token_data
    assert token_data["token_type"] == "bearer"

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert me.status_code == 200
    me_data = me.json()
    assert me_data["email"] == unique_email
    assert me_data["role"] == "follower"


def test_login_wrong_password_returns_401(client, unique_email, unique_handle):
    client.post(
        "/api/v1/auth/register",
        json={
            "email": unique_email,
            "password": "CorrectPassword123!",
            "display_name": "Test User",
            "handle": unique_handle,
            "role": "producer",
        },
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"email": unique_email, "password": "WrongPassword!"},
    )
    assert response.status_code == 401


def test_me_without_token_returns_401(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
