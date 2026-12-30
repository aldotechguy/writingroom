import hashlib
import hmac
import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from writingroom.config import settings
from writingroom.db import get_db
from writingroom.deps import get_current_user, require_role
from writingroom.models import Profile, Subscription, SubscriptionTier, User, UserRole
from writingroom.schemas import (
    CheckoutRequest,
    CheckoutResponse,
    TierCreateRequest,
    TierResponse,
)

router = APIRouter(tags=["subscriptions"])

_require_writer = require_role(UserRole.WRITER)


def _verify_stripe_signature(payload: bytes, sig_header: str | None, secret: str) -> bool:
    if not sig_header:
        return False
    parts = {}
    for item in sig_header.split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            parts[k.strip()] = v.strip()

    timestamp = parts.get("t")
    signature = parts.get("v1")
    if not timestamp or not signature:
        return False

    signed_payload = f"{timestamp}.".encode() + payload
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


@router.post(
    "/api/v1/subscriptions/tiers",
    response_model=TierResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_subscription_tier(
    payload: TierCreateRequest,
    writer: Annotated[User, Depends(_require_writer)],
    db: Annotated[Session, Depends(get_db)],
) -> TierResponse:
    tier = SubscriptionTier(
        writer_id=writer.id,
        name=payload.name,
        price_cents=payload.price_cents,
        scene_limit=payload.scene_limit,
        description=payload.description,
    )
    db.add(tier)
    db.commit()
    db.refresh(tier)
    return TierResponse.model_validate(tier)


@router.get("/api/v1/writers/{handle}/tiers", response_model=list[TierResponse])
def list_writer_tiers(
    handle: str, db: Annotated[Session, Depends(get_db)]
) -> list[TierResponse]:
    profile = (
        db.query(Profile)
        .options(joinedload(Profile.user))
        .filter(Profile.handle == handle.lower())
        .first()
    )
    if profile is None or profile.user.role != UserRole.WRITER:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Writer not found")

    tiers = (
        db.query(SubscriptionTier)
        .filter(SubscriptionTier.writer_id == profile.user_id)
        .order_by(SubscriptionTier.price_cents.asc())
        .all()
    )
    return [TierResponse.model_validate(t) for t in tiers]


@router.post(
    "/api/v1/subscriptions/checkout",
    response_model=CheckoutResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_checkout(
    payload: CheckoutRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CheckoutResponse:
    tier = db.query(SubscriptionTier).filter(SubscriptionTier.id == payload.tier_id).first()
    if tier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tier not found")

    sub = Subscription(
        follower_id=current_user.id,
        writer_id=tier.writer_id,
        tier_id=tier.id,
        status="pending",
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)

    return CheckoutResponse(
        subscription_id=sub.id,
        status=sub.status,
        checkout_url=f"https://checkout.stripe.com/pay/{sub.id}",
    )


@router.post("/api/v1/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    stripe_signature: Annotated[str | None, Header(alias="Stripe-Signature")] = None,
) -> dict[str, str]:
    raw_body = await request.body()
    if not _verify_stripe_signature(raw_body, stripe_signature, settings.stripe_webhook_secret):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Stripe signature",
        )

    event = json.loads(raw_body.decode("utf-8"))
    event_type = event.get("type")
    metadata = event.get("data", {}).get("object", {}).get("metadata", {})
    sub_id_str = metadata.get("subscription_id")

    if sub_id_str:
        sub = db.query(Subscription).filter(Subscription.id == uuid.UUID(sub_id_str)).first()
        if sub is not None:
            if event_type == "checkout.session.completed":
                sub.status = "active"
            elif event_type == "customer.subscription.deleted":
                sub.status = "canceled"
            db.add(sub)
            db.commit()

    return {"status": "processed"}
