def _setup_writer_project_and_draft(client, email: str, handle: str) -> tuple[str, str]:
    password = "StrongPassword123!"
    client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": "Writer Pro",
            "handle": handle,
            "role": "writer",
        },
    )
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    proj = client.post(
        "/api/v1/projects",
        json={
            "title": "Neon Horizon",
            "logline": "A detective hunts a rogue AI.",
            "genre": "Sci-Fi",
            "teaser_scene_count": 1,
        },
        headers=headers,
    )
    assert proj.status_code == 201
    project_id = proj.json()["id"]

    script = (
        b"INT. LAB - NIGHT\n\n"
        b"SPARKS fly.\n\n"
        b"EXT. ROOFTOP - NIGHT\n\n"
        b"Rain falls on the city.\n\n"
        b"INT. SAFEHOUSE - DAWN\n\n"
        b"The truth is revealed.\n"
    )
    draft = client.post(
        f"/api/v1/projects/{project_id}/drafts",
        data={"version_label": "v0.1", "notes": "Producer read"},
        files={"file": ("neon.fountain", script, "text/plain")},
        headers=headers,
    )
    assert draft.status_code == 201
    return token, project_id


def test_public_teaser_slices_scenes_to_teaser_limit(client, unique_email, unique_handle):
    _, project_id = _setup_writer_project_and_draft(client, unique_email, unique_handle)

    resp = client.get(f"/api/v1/reader/public/{project_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_title"] == "Neon Horizon"
    assert data["is_teaser"] is True
    assert data["total_scenes"] == 3
    assert len(data["scenes"]) == 1
    assert data["scenes"][0]["heading"] == "INT. LAB - NIGHT"


def test_producer_invite_nda_watermark_telemetry_and_revocation(
    client, unique_email, unique_handle
):
    writer_token, project_id = _setup_writer_project_and_draft(client, unique_email, unique_handle)
    headers = {"Authorization": f"Bearer {writer_token}"}

    # 1. Create producer invite with NDA required
    invite_resp = client.post(
        f"/api/v1/projects/{project_id}/invites",
        json={
            "recipient_email": "exec@studio.com",
            "recipient_name": "Jordan Vance",
            "expires_in_hours": 48,
            "require_nda": True,
        },
        headers=headers,
    )
    assert invite_resp.status_code == 201
    invite = invite_resp.json()
    invite_id = invite["id"]
    invite_token = invite["token"]
    assert invite["require_nda"] is True
    assert invite["is_revoked"] is False

    # 2. Reading before NDA acceptance is blocked (403)
    blocked = client.get(f"/api/v1/reader/invite/{invite_token}")
    assert blocked.status_code == 403
    assert "NDA" in blocked.json()["detail"]

    # 3. Accept NDA
    nda_resp = client.post(
        f"/api/v1/reader/invite/{invite_token}/accept-nda",
        json={"accepted": True, "signer_name": "Jordan Vance"},
    )
    assert nda_resp.status_code == 200
    assert nda_resp.json()["nda_accepted"] is True

    # 4. Read full script with forensic watermark
    read_resp = client.get(f"/api/v1/reader/invite/{invite_token}")
    assert read_resp.status_code == 200
    read_data = read_resp.json()
    assert read_data["is_teaser"] is False
    assert len(read_data["scenes"]) == 3
    assert "exec@studio.com" in read_data["watermark"]["watermark_text"]
    assert "Jordan Vance" in read_data["watermark"]["watermark_text"]
    assert "fingerprint_id" in read_data["watermark"]

    # 5. Log explicit read telemetry (scene progress + duration)
    tel_post = client.post(
        f"/api/v1/reader/invite/{invite_token}/telemetry",
        json={"max_scene_reached": 3, "duration_seconds": 185},
    )
    assert tel_post.status_code == 200

    # 6. Writer checks telemetry
    tel_list = client.get(f"/api/v1/projects/{project_id}/telemetry", headers=headers)
    assert tel_list.status_code == 200
    events = tel_list.json()
    assert len(events) >= 1
    assert any(
        e["recipient_email"] == "exec@studio.com"
        and e["max_scene_reached"] == 3
        and e["duration_seconds"] >= 185
        for e in events
    )

    # 7. Writer revokes invite -> next read is immediately blocked (403)
    revoke_resp = client.post(
        f"/api/v1/projects/{project_id}/invites/{invite_id}/revoke",
        headers=headers,
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["is_revoked"] is True

    after_revoke = client.get(f"/api/v1/reader/invite/{invite_token}")
    assert after_revoke.status_code == 403
