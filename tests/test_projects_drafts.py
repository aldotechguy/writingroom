def _register_and_login(client, email: str, handle: str, role: str) -> str:
    password = "StrongPassword123!"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": "Screenwriter",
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


def test_create_project_requires_writer_role(client, unique_email, unique_handle):
    follower_token = _register_and_login(client, unique_email, unique_handle, role="follower")
    resp = client.post(
        "/api/v1/projects",
        json={"title": "Midnight Run", "logline": "A courier races time.", "genre": "Thriller"},
        headers={"Authorization": f"Bearer {follower_token}"},
    )
    assert resp.status_code == 403


def test_writer_creates_project_and_uploads_draft_snapshots(client, unique_email, unique_handle):
    writer_token = _register_and_login(client, unique_email, unique_handle, role="writer")
    headers = {"Authorization": f"Bearer {writer_token}"}

    project_resp = client.post(
        "/api/v1/projects",
        json={
            "title": "The Last Draft",
            "logline": "A screenwriter races a deadline.",
            "genre": "Drama",
            "teaser_scene_count": 1,
        },
        headers=headers,
    )
    assert project_resp.status_code == 201
    project = project_resp.json()
    project_id = project["id"]
    assert project["title"] == "The Last Draft"
    assert project["teaser_scene_count"] == 1

    # List my projects
    list_resp = client.get("/api/v1/projects/mine", headers=headers)
    assert list_resp.status_code == 200
    assert any(p["id"] == project_id for p in list_resp.json())

    # Upload v1 (.fountain)
    v1_fountain = b"INT. ROOM - DAY\n\nAlex types.\n\nEXT. PARK - DAY\n\nAlex walks.\n"
    draft1_resp = client.post(
        f"/api/v1/projects/{project_id}/drafts",
        data={"version_label": "v0.1", "notes": "First scene pass"},
        files={"file": ("script_v1.fountain", v1_fountain, "text/plain")},
        headers=headers,
    )
    assert draft1_resp.status_code == 201
    draft1 = draft1_resp.json()
    assert draft1["version_number"] == 1
    assert draft1["version_label"] == "v0.1"
    assert draft1["scene_count"] == 2

    # Upload v2 (.fountain) with a modified scene and a new scene
    v2_fountain = (
        b"INT. ROOM - DAY\n\nAlex types furiously.\n\n"
        b"EXT. PARK - DAY\n\nAlex walks.\n\n"
        b"INT. CAFE - NIGHT\n\nAlex orders espresso.\n"
    )
    draft2_resp = client.post(
        f"/api/v1/projects/{project_id}/drafts",
        data={"version_label": "v0.2", "notes": "Act I polish"},
        files={"file": ("script_v2.fountain", v2_fountain, "text/plain")},
        headers=headers,
    )
    assert draft2_resp.status_code == 201
    draft2 = draft2_resp.json()
    assert draft2["version_number"] == 2
    assert draft2["scene_count"] == 3
    assert draft2["diff_summary"]["modified"] == 1
    assert draft2["diff_summary"]["unchanged"] == 1
    assert draft2["diff_summary"]["added"] == 1

    # Fetch drafts list
    drafts_resp = client.get(f"/api/v1/projects/{project_id}/drafts", headers=headers)
    assert drafts_resp.status_code == 200
    assert len(drafts_resp.json()) == 2

    # Fetch diff for draft 2
    diff_resp = client.get(
        f"/api/v1/projects/{project_id}/drafts/{draft2['id']}/diff",
        headers=headers,
    )
    assert diff_resp.status_code == 200
    diff_data = diff_resp.json()
    assert diff_data["summary"]["added"] == 1
    assert diff_data["scenes"][0]["status"] == "modified"
    assert diff_data["scenes"][2]["status"] == "added"
