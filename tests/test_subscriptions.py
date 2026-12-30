import hashlib
import hmac
import json
import time


def _sign_stripe_payload(payload_bytes: bytes, secret: str) -> str:
    timestamp = str(int(time.time()))
    signed_payload = f"{timestamp}.".encode() + payload_bytes
    sig = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={sig}"


def _register_and_login(client, email: str, handle: str, role: str) -> str:
    password = "StrongPassword123!"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": f"{role.title()} User",
            "handle": handle,
            "role": role,
        },
    )
    assert reg.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return login.json()["access_token"]


def test_subscription_tier_stripe_webhook_and_follower_reader(
    client, unique_email, unique_handle
):
    writer_token = _register_and_login(client, unique_email, unique_handle, role="writer")
    writer_headers = {"Authorization": f"Bearer {writer_token}"}

    # Writer creates a project and uploads a 3-scene draft
    proj_resp = client.post(
        "/api/v1/projects",
        json={
            "title": "Echoes of Mars",
            "logline": "First colony faces a silent sabotage.",
            "genre": "Sci-Fi",
            "teaser_scene_count": 1,
        },
        headers=writer_headers,
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    script = (
        b"INT. AIRLOCK - DAY\n\nOxygen gauge drops.\n\n"
        b"INT. COMMAND - NIGHT\n\nAlarms blare.\n\n"
        b"EXT. CRATER - DAWN\n\nRescue arrives.\n"
    )
    draft_resp = client.post(
        f"/api/v1/projects/{project_id}/drafts",
        data={"version_label": "v0.1"},
        files={"file": ("mars.fountain", script, "text/plain")},
        headers=writer_headers,
    )
    assert draft_resp.status_code == 201

    # Writer creates a paid tier (e.g., $9/mo for first 2 scenes)
    tier_resp = client.post(
        "/api/v1/subscriptions/tiers",
        json={
            "name": "Table Read Tier",
            "price_cents": 900,
            "scene_limit": 2,
            "description": "Read active WIP scenes as they are written.",
        },
        headers=writer_headers,
    )
    assert tier_resp.status_code == 201
    tier_id = tier_resp.json()["id"]

    # Public can view writer's tiers
    public_tiers = client.get(f"/api/v1/writers/{unique_handle}/tiers")
    assert public_tiers.status_code == 200
    assert len(public_tiers.json()) == 1

    # Follower registers
    follower_email = f"fan-{unique_email}"
    follower_token = _register_and_login(
        client, follower_email, f"fan-{unique_handle}", role="follower"
    )
    follower_headers = {"Authorization": f"Bearer {follower_token}"}

    # Unsubscribed follower is blocked from full/tier WIP reader (403)
    blocked = client.get(
        f"/api/v1/reader/subscribed/{project_id}",
        headers=follower_headers,
    )
    assert blocked.status_code == 403

    # Follower initiates checkout
    checkout = client.post(
        "/api/v1/subscriptions/checkout",
        json={"tier_id": tier_id},
        headers=follower_headers,
    )
    assert checkout.status_code == 201
    sub_id = checkout.json()["subscription_id"]
    assert checkout.json()["status"] == "pending"

    # Invalid Stripe webhook signature is rejected (400)
    bad_webhook = client.post(
        "/api/v1/webhooks/stripe",
        content=b"{}",
        headers={"Stripe-Signature": "t=123,v1=invalid"},
    )
    assert bad_webhook.status_code == 400

    # Valid Stripe webhook activates subscription
    from writingroom.config import settings

    event_payload = json.dumps(
        {
            "type": "checkout.session.completed",
            "data": {"object": {"metadata": {"subscription_id": sub_id}}},
        }
    ).encode("utf-8")
    sig_header = _sign_stripe_payload(event_payload, settings.stripe_webhook_secret)
    ok_webhook = client.post(
        "/api/v1/webhooks/stripe",
        content=event_payload,
        headers={"Stripe-Signature": sig_header, "Content-Type": "application/json"},
    )
    assert ok_webhook.status_code == 200

    # Active subscriber can now read up to tier.scene_limit (2 scenes) with watermark
    read_resp = client.get(
        f"/api/v1/reader/subscribed/{project_id}",
        headers=follower_headers,
    )
    assert read_resp.status_code == 200
    read_data = read_resp.json()
    assert len(read_data["scenes"]) == 2
    assert follower_email in read_data["watermark"]["watermark_text"]

    # Writer posts a Dev Log -> active subscriber receives a notification
    devlog_resp = client.post(
        f"/api/v1/projects/{project_id}/devlogs",
        json={"title": "Scene 2 Rewrite", "body": "Tightened the airlock tension."},
        headers=writer_headers,
    )
    assert devlog_resp.status_code == 201

    notif_resp = client.get("/api/v1/notifications/mine", headers=follower_headers)
    assert notif_resp.status_code == 200
    notifications = notif_resp.json()
    assert any("Scene 2 Rewrite" in n["message"] for n in notifications)

    # Stripe cancellation webhook revokes access
    cancel_payload = json.dumps(
        {
            "type": "customer.subscription.deleted",
            "data": {"object": {"metadata": {"subscription_id": sub_id}}},
        }
    ).encode("utf-8")
    cancel_sig = _sign_stripe_payload(cancel_payload, settings.stripe_webhook_secret)
    cancel_webhook = client.post(
        "/api/v1/webhooks/stripe",
        content=cancel_payload,
        headers={"Stripe-Signature": cancel_sig, "Content-Type": "application/json"},
    )
    assert cancel_webhook.status_code == 200

    after_cancel = client.get(
        f"/api/v1/reader/subscribed/{project_id}",
        headers=follower_headers,
    )
    assert after_cancel.status_code == 403
