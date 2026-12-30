def _register_and_login_writer(client, email: str, handle: str) -> str:
    password = "StrongPassword123!"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": "Hardening Writer",
            "handle": handle,
            "role": "writer",
        },
    )
    assert reg.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return login.json()["access_token"]


def test_reader_includes_revised_marks_on_updated_draft(client, unique_email, unique_handle):
    token = _register_and_login_writer(client, unique_email, unique_handle)
    headers = {"Authorization": f"Bearer {token}"}

    proj = client.post(
        "/api/v1/projects",
        json={
            "title": "Revision Test",
            "logline": "Testing revision marks.",
            "genre": "Drama",
            "teaser_scene_count": 1,
        },
        headers=headers,
    ).json()
    pid = proj["id"]

    client.post(
        f"/api/v1/projects/{pid}/drafts",
        data={"version_label": "v1"},
        files={"file": ("s1.fountain", b"INT. LAB - DAY\n\nLine one.\n", "text/plain")},
        headers=headers,
    )
    client.post(
        f"/api/v1/projects/{pid}/drafts",
        data={"version_label": "v2"},
        files={"file": ("s2.fountain", b"INT. LAB - DAY\n\nLine two revised.\n", "text/plain")},
        headers=headers,
    )

    invite = client.post(
        f"/api/v1/projects/{pid}/invites",
        json={
            "recipient_email": "prod@studio.com",
            "recipient_name": "Producer",
            "require_nda": False,
        },
        headers=headers,
    ).json()

    read_resp = client.get(f"/api/v1/reader/invite/{invite['token']}")
    assert read_resp.status_code == 200
    elements = read_resp.json()["scenes"][0]["elements"]
    assert any(el.get("revised") is True for el in elements)


def test_fdx_upload_through_api(client, unique_email, unique_handle):
    token = _register_and_login_writer(client, unique_email, unique_handle)
    headers = {"Authorization": f"Bearer {token}"}

    proj = client.post(
        "/api/v1/projects",
        json={
            "title": "FDX Upload",
            "logline": "Testing FDX.",
            "genre": "Thriller",
            "teaser_scene_count": 1,
        },
        headers=headers,
    ).json()

    fdx_bytes = b"""<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<FinalDraft DocumentType="Script" Template="No" Version="5">
  <Content>
    <Paragraph Type="Scene Heading"><Text>INT. OFFICE - DAY</Text></Paragraph>
    <Paragraph Type="Action"><Text>Phone rings.</Text></Paragraph>
    <Paragraph Type="Scene Heading"><Text>EXT. ALLEY - NIGHT</Text></Paragraph>
    <Paragraph Type="Action"><Text>Footsteps echo.</Text></Paragraph>
  </Content>
</FinalDraft>"""

    resp = client.post(
        f"/api/v1/projects/{proj['id']}/drafts",
        data={"version_label": "v1-fdx"},
        files={"file": ("script.fdx", fdx_bytes, "application/xml")},
        headers=headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["source_format"] == "fdx"
    assert data["scene_count"] == 2


def test_ui_exposes_studio_invites_tiers_devlogs_and_community(client):
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.text
    assert "tab-community" in html
    assert "invite-form" in html
    assert "tier-form" in html
    assert "devlog-form" in html
    assert "notifications-list" in html
